"""Créer le compte de sauvegarde OLAP et son fichier .pgpass local."""

import os
import re
import secrets
import stat
import sys
from pathlib import Path

import psycopg

from check_connections import connect_database
from configure_access import ensure_role, set_password


PASSFILE = Path(__file__).resolve().parents[1] / "var/backup/.pgpass"
ENTRY = "olap:5432:novashop_olap:backup_novashop:"


def backup_password() -> str:
    PASSFILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(PASSFILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        mode = PASSFILE.lstat().st_mode
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600:
            raise ValueError("var/backup/.pgpass doit être un fichier régulier en mode 0600.")
        line = PASSFILE.read_text(encoding="utf-8")
        match = re.fullmatch(re.escape(ENTRY) + r"([A-Za-z0-9_-]{43})\n?", line)
        if not match:
            raise ValueError("Format inattendu dans var/backup/.pgpass.")
        return match[1]

    password = secrets.token_urlsafe(32)
    with os.fdopen(fd, "w", encoding="utf-8") as target:
        target.write(f"{ENTRY}{password}\n")
    return password


def main() -> int:
    try:
        with connect_database("OLAP", "5434", admin=True) as connection:
            ensure_role(connection, "backup_novashop", login=True, group="pg_read_all_data")
            set_password(connection, "backup_novashop", backup_password())
            connection.execute("GRANT CONNECT ON DATABASE novashop_olap TO backup_novashop")
            connection.execute("GRANT pg_read_all_data TO backup_novashop WITH INHERIT TRUE, SET FALSE, ADMIN FALSE")
    except (OSError, ValueError, psycopg.Error) as error:
        detail = type(error).__name__ if isinstance(error, psycopg.Error) else str(error)
        print(f"Configuration des sauvegardes interrompue · {detail}", file=sys.stderr)
        return 1
    print("Compte backup_novashop configuré. Fichier local : var/backup/.pgpass.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
