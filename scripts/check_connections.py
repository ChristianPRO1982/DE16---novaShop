"""Vérifier les connexions aux deux bases PostgreSQL locales."""

import os
import sys

import psycopg


def connect_database(role: str, default_port: str) -> psycopg.Connection:
    password_var = f"{role}_PASSWORD"
    password = os.getenv(password_var)
    if not password:
        raise ValueError(f"Renseigner {password_var} dans .env.")

    database = f"novashop_{role.lower()}"
    port = os.getenv(f"{role}_PORT") or default_port
    return psycopg.connect(
        host="127.0.0.1",
        port=port,
        dbname=database,
        user="postgres",
        password=password,
        connect_timeout=5,
    )


def check_connection(role: str, default_port: str) -> None:
    database = f"novashop_{role.lower()}"
    port = os.getenv(f"{role}_PORT") or default_port
    with connect_database(role, default_port) as connection:
        result = connection.execute("SELECT current_database()").fetchone()
        if result != (database,):
            raise ValueError(f"Base attendue {database}, résultat reçu {result!r}.")
    print(f"{role} OK · {database} sur 127.0.0.1:{port}")


def main() -> int:
    exit_code = 0
    for role, default_port in (("OLTP", "5433"), ("OLAP", "5434")):
        try:
            check_connection(role, default_port)
        except (ValueError, psycopg.Error) as error:
            print(f"{role} ÉCHEC · {error}", file=sys.stderr)
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
