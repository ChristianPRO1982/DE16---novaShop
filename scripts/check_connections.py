"""Vérifier les connexions aux deux bases PostgreSQL locales."""

import os
import sys

import psycopg


ETL_USER = "etl_novashop"


def connect_database(role: str, default_port: str, *, admin: bool = False) -> psycopg.Connection:
    password_var = f"{role}_PASSWORD" if admin else f"{role}_ETL_PASSWORD"
    password = os.getenv(password_var)
    if not password:
        raise ValueError(f"Renseigner {password_var} dans .env.")

    database = f"novashop_{role.lower()}"
    port = os.getenv(f"{role}_PORT") or default_port
    return psycopg.connect(
        host=os.getenv(f"{role}_HOST") or "127.0.0.1",
        port=port,
        dbname=database,
        user="postgres" if admin else ETL_USER,
        password=password,
        connect_timeout=5,
    )


def check_connection(role: str, default_port: str) -> None:
    database = f"novashop_{role.lower()}"
    port = os.getenv(f"{role}_PORT") or default_port
    with connect_database(role, default_port, admin=True) as connection:
        result = connection.execute("SELECT current_database()").fetchone()
        if result != (database,):
            raise ValueError(f"Base attendue {database}, résultat reçu {result!r}.")
    host = os.getenv(f"{role}_HOST") or "127.0.0.1"
    print(f"{role} OK · {database} sur {host}:{port}")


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
