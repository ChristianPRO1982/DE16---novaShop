"""Configurer les comptes et les droits PostgreSQL de NovaShop."""

import argparse
import getpass
import os
import re
import sys
import warnings

import psycopg
from psycopg import sql

from check_connections import ETL_USER, connect_database
from load_oltp import COLUMNS


OLAP_TABLES = {
    "staging": tuple(COLUMNS),
    "snapshots": ("snap_clients", "snap_produits"),
    "mart": ("dim_client", "dim_produit", "dim_categorie", "dim_date", "fct_ventes"),
}


def login_name(value: str) -> str:
    if (
        not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", value)
        or value.startswith("pg_")
        or value in ("postgres", "engineer", "analyst", "public", ETL_USER)
    ):
        raise argparse.ArgumentTypeError("Identifiant PostgreSQL nominatif invalide ou réservé.")
    return value


def ensure_role(connection, name, *, login, group=None):
    role = connection.execute(
        """
        SELECT rolcanlogin, rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
        FROM pg_roles WHERE rolname = %s
        """,
        (name,),
    ).fetchone()
    if role is None:
        mode = sql.SQL("LOGIN") if login else sql.SQL("NOLOGIN")
        connection.execute(sql.SQL("CREATE ROLE {} {}").format(sql.Identifier(name), mode))
        return

    memberships = {
        row[0] for row in connection.execute(
            """
            SELECT parent.rolname
            FROM pg_auth_members membership
            JOIN pg_roles parent ON parent.oid = membership.roleid
            JOIN pg_roles child ON child.oid = membership.member
            WHERE child.rolname = %s
            """,
            (name,),
        )
    }
    expected = {group} if group else set()
    if role != (login, False) or memberships != expected:
        raise ValueError(f"Le rôle existant {name} a une configuration incompatible.")


def set_password(connection, name, password):
    verifier = connection.pgconn.encrypt_password(
        password.encode(), name.encode(), b"scram-sha-256"
    ).decode()
    connection.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(name), sql.Literal(verifier)))


def configure_login(connection, name, password, group, database):
    ensure_role(connection, name, login=True, group=group)
    set_password(connection, name, password)
    identifier = sql.Identifier(name)
    connection.execute(sql.SQL("GRANT {} TO {} WITH INHERIT TRUE, SET TRUE, ADMIN FALSE").format(
        sql.Identifier(group), identifier
    ))
    connection.execute(sql.SQL("ALTER ROLE {} IN DATABASE {} SET role TO {}").format(
        identifier, database, sql.Identifier(group)
    ))


def configure_database(connection, role, engineer_login, engineer_password,
                       analyst_login, analyst_password, etl_password):
    is_olap = role == "OLAP"
    database = sql.Identifier(f"novashop_{role.lower()}")
    ensure_role(connection, "engineer", login=False)
    ensure_role(connection, "analyst", login=False)
    configure_login(connection, engineer_login, engineer_password, "engineer", database)
    configure_login(connection, ETL_USER, etl_password, "engineer", database)

    connection.execute(sql.SQL("ALTER DATABASE {} OWNER TO engineer").format(database))
    connection.execute(sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC").format(database))
    connection.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
    tables = OLAP_TABLES if is_olap else {"public": tuple(COLUMNS)}
    for schema, relations in tables.items():
        if schema != "public":
            identifier = sql.Identifier(schema)
            connection.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {} AUTHORIZATION engineer").format(identifier))
            connection.execute(sql.SQL("ALTER SCHEMA {} OWNER TO engineer").format(identifier))
            connection.execute(sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(identifier))
        for table in relations:
            connection.execute(sql.SQL("ALTER TABLE IF EXISTS {} OWNER TO engineer").format(
                sql.Identifier(schema, table)
            ))

    if is_olap:
        configure_login(connection, analyst_login, analyst_password, "analyst", database)
        connection.execute("REVOKE CONNECT ON DATABASE postgres, template1 FROM PUBLIC")
        connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO analyst").format(database))
        connection.execute("GRANT USAGE ON SCHEMA mart TO analyst")
        connection.execute("GRANT SELECT ON ALL TABLES IN SCHEMA mart TO analyst")
        connection.execute("ALTER DEFAULT PRIVILEGES FOR ROLE engineer IN SCHEMA mart GRANT SELECT ON TABLES TO analyst")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engineer-login", required=True, type=login_name)
    parser.add_argument("--analyst-login", required=True, type=login_name)
    args = parser.parse_args()
    if args.engineer_login == args.analyst_login:
        parser.error("Indiquer deux comptes nominatifs distincts.")
    try:
        etl_passwords = {role: os.getenv(f"{role}_ETL_PASSWORD") for role in ("OLTP", "OLAP")}
        for role, password in etl_passwords.items():
            if not password:
                raise ValueError(f"Renseigner {role}_ETL_PASSWORD dans .env.")
        if etl_passwords["OLTP"] == etl_passwords["OLAP"]:
            raise ValueError("Utiliser deux mots de passe ETL distincts.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            engineer_password = getpass.getpass(f"Mot de passe de {args.engineer_login} : ")
            analyst_password = getpass.getpass(f"Mot de passe de {args.analyst_login} : ")
        if not engineer_password or not analyst_password:
            raise ValueError("Renseigner les deux mots de passe nominatifs.")
        for role, port in (("OLTP", "5433"), ("OLAP", "5434")):
            with connect_database(role, port, admin=True) as connection:
                configure_database(
                    connection, role, args.engineer_login, engineer_password,
                    args.analyst_login, analyst_password, etl_passwords[role],
                )
            print(f"{role} · rôles et droits configurés.")
    except (ValueError, OSError, EOFError, getpass.GetPassWarning, psycopg.Error) as error:
        detail = type(error).__name__ if isinstance(error, psycopg.Error) else str(error)
        print(f"Configuration des accès interrompue · {detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
