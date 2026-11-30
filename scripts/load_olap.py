"""Copier les tables OLTP dans l’OLAP et construire l’entrepôt avec dbt."""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from check_connections import connect_database
from load_oltp import COLUMNS, OUTPUT, FileReport, append_log


ROOT = Path(__file__).resolve().parents[1]
DBT_PROJECT = ROOT / "dbt"
STAGES = {
    "copier_olap": {table: f"staging.{table}" for table in COLUMNS},
    "historiser": {
        "clients": "snapshots.snap_clients", "produits": "snapshots.snap_produits",
    },
    "construire_dimensions": {
        "categories": "mart.dim_categorie", "clients": "mart.dim_client",
        "produits": "mart.dim_produit", "ventes": "mart.dim_date",
    },
    "charger_ventes": {"ventes": "mart.fct_ventes"},
}
DBT_COMMANDS = {
    "historiser": ["snapshot"],
    "construire_dimensions": [
        "build", "--indirect-selection", "buildable",
        "--select", "dim_client", "dim_produit", "dim_categorie", "dim_date",
    ],
    "charger_ventes": ["build", "--select", "fct_ventes"],
}


def copy_oltp_to_olap(destination: psycopg.Connection, reports=None) -> None:
    ddl = (ROOT / "sql/olap/staging.sql").read_text(encoding="utf-8")
    tables = [sql.Identifier("staging", table) for table in COLUMNS]
    with connect_database("OLTP", "5433") as source, destination.transaction():
        source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        destination.execute(ddl)
        destination.execute(sql.SQL("TRUNCATE {}").format(sql.SQL(", ").join(tables)))
        with source.cursor() as reader, destination.cursor() as writer:
            for table, fields in COLUMNS.items():
                columns = sql.SQL(", ").join(
                    sql.Identifier(name) for name in fields.split() + ["date_traitement"]
                )
                export = sql.SQL("COPY {} ({}) TO STDOUT WITH (FORMAT CSV)").format(
                    sql.Identifier("public", table), columns
                )
                import_ = sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT CSV)").format(
                    sql.Identifier("staging", table), columns
                )
                with reader.copy(export) as rows, writer.copy(import_) as target:
                    for block in rows:
                        target.write(block)
                if reports is not None:
                    reports[table].read = writer.rowcount


def run_dbt(arguments) -> int:
    env = os.environ.copy()
    env["DBT_ENV_SECRET_OLAP_PASSWORD"] = env["OLAP_ETL_PASSWORD"]
    return subprocess.run(
        [
            str(Path(sys.executable).with_name("dbt")), *arguments,
            "--project-dir", str(DBT_PROJECT), "--profiles-dir", str(DBT_PROJECT),
        ],
        env=env, cwd=DBT_PROJECT, check=False,
    ).returncode


def run_stage(destination, stage, reports):
    if stage == "copier_olap":
        copy_oltp_to_olap(destination, reports)
        return 0
    for table, report in reports.items():
        report.read = destination.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("staging", table))
        ).fetchone()[0]
    return run_dbt(DBT_COMMANDS[stage])


def run_logged_stage(stage, source):
    started = datetime.now(UTC)
    reports = {
        table: FileReport(table, source / f"{table}.csv", target=target)
        for table, target in STAGES[stage].items()
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / "etl_log.csv").open("a", encoding="utf-8", newline="") as journal:
        try:
            with connect_database("OLAP", "5434") as destination:
                destination.autocommit = True
                destination.execute("SELECT pg_advisory_lock(73104)")
                result = run_stage(destination, stage, reports)
            message = f"{stage} terminé" if result == 0 else f"dbt a échoué (code {result})"
        except (OSError, ValueError, psycopg.Error) as error:
            print(f"Échec du chargement OLAP · {error}", file=sys.stderr)
            message = f"{stage} a échoué ({type(error).__name__})"
            result = 1
        for report in reports.values():
            report.status = "error" if result else "ok"
            report.message = message
            report.finish()
        append_log(journal, reports.values(), started)
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--source-dir", type=Path)
    args = parser.parse_args()
    if bool(args.stage) != bool(args.source_dir):
        parser.error("--stage et --source-dir sont requis ensemble")
    try:
        if args.stage:
            return run_logged_stage(args.stage, args.source_dir)
        with connect_database("OLAP", "5434") as destination:
            destination.autocommit = True
            # Garder le verrou de session pendant le commit du staging et le build.
            destination.execute("SELECT pg_advisory_lock(73104)")
            copy_oltp_to_olap(destination)
            print("Copie OLTP → OLAP validée dans staging.", flush=True)

            return run_dbt(["build"])
    except (OSError, ValueError, psycopg.Error) as error:
        print(f"Échec du chargement OLAP · {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
