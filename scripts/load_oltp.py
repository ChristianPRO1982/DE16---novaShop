"""Charger un lot CSV dans la base OLTP."""

import argparse
import csv
import fcntl
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from time import monotonic
from uuid import uuid4

import psycopg
from psycopg import sql

from check_connections import connect_database


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "var/etl"
COLUMNS = {
    "categories": "categorie_id libelle updated_at",
    "clients": "client_id nom prenom email telephone adresse ville code_postal date_naissance updated_at",
    "produits": "produit_id libelle categorie_id prix updated_at",
    "ventes": "vente_id date_vente client_id produit_id quantite montant",
}
LOG_COLUMNS = (
    "date_traitement", "pipeline", "etape", "fichier_entree", "cible",
    "heure_debut", "heure_fin", "duree_s", "lignes_traitees",
    "lignes_rejetees", "statut", "message",
)
CENT = Decimal("0.01")
EMAIL_ATOM = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
DOMAIN_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
EMAIL = re.compile(rf"{EMAIL_ATOM}(?:\.{EMAIL_ATOM})*@{DOMAIN_LABEL}(?:\.{DOMAIN_LABEL})+")


@dataclass
class FileReport:
    table: str
    path: Path | str
    started: datetime = field(default_factory=lambda: datetime.now(UTC))
    clock: float = field(default_factory=monotonic)
    finished: datetime | None = None
    duration: float = 0
    read: int = 0
    written: int = 0
    duplicates: int = 0
    status: str = "ok"
    message: str = ""
    rejects: list = field(default_factory=list)
    target: str = ""

    def finish(self):
        self.finished = datetime.now(UTC)
        self.duration = monotonic() - self.clock


def clean(value):
    return " ".join(value.split())


def integer(value, column, maximum=2**63 - 1, minimum=-(2**63)):
    if not re.fullmatch(r"[+-]?[0-9]{1,19}", value):
        raise ValueError(f"{column} doit être un entier")
    number = int(value)
    if not minimum <= number <= maximum:
        raise ValueError(f"{column} hors limites")
    return number


def decimal(value, column, precision):
    try:
        number = Decimal(value)
        if number.is_finite() and number.copy_abs() < 10 ** (precision - 2):
            rounded = number.quantize(CENT)
            if rounded == number:
                return rounded
    except InvalidOperation:
        pass
    raise ValueError(f"{column} invalide (deux décimales au plus)")


def iso_date(value, column):
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{column} invalide") from None


def source_timestamp(value):
    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is None:
            return timestamp
    except ValueError:
        pass
    raise ValueError("updated_at invalide (horodatage sans fuseau attendu)")


def transform(table, row, category_ids, client_ids, prices, today):
    for name, value in row.items():
        if "\0" in value:
            raise ValueError(f"{name} contient un caractère nul")
        if name != "telephone" and not value:
            raise ValueError(f"{name} manquant")

    if table == "clients":
        email = row["email"].lower()
        if len(email) > 254 or len(email.split("@", 1)[0]) > 64 or not EMAIL.fullmatch(email):
            raise ValueError("email invalide")
        if not re.fullmatch(r"[0-9]{5}", row["code_postal"]):
            raise ValueError("code_postal invalide (cinq chiffres attendus)")
        return {
            **row, "nom": clean(row["nom"]).upper(), "prenom": clean(row["prenom"]).title(),
            "email": email, "telephone": row["telephone"] or None,
            "date_naissance": iso_date(row["date_naissance"], "date_naissance"),
        }
    if table == "categories":
        return {**row, "libelle": clean(row["libelle"])}
    if table == "produits":
        price = decimal(row["prix"], "prix", 12)
        category = integer(row["categorie_id"], "categorie_id")
        if price <= 0:
            raise ValueError("prix doit être strictement positif")
        if category not in category_ids:
            raise ValueError("categorie_id absent de l’OLTP")
        return {**row, "libelle": clean(row["libelle"]), "categorie_id": category, "prix": price}

    client = integer(row["client_id"], "client_id")
    product = integer(row["produit_id"], "produit_id")
    quantity = integer(row["quantite"], "quantite", minimum=1, maximum=2**31 - 1)
    amount = decimal(row["montant"], "montant", 14)
    sale_date = iso_date(row["date_vente"], "date_vente")
    if sale_date > today:
        raise ValueError("date_vente dans le futur")
    if client not in client_ids:
        raise ValueError("client_id absent de l’OLTP")
    if product not in prices:
        raise ValueError("produit_id absent de l’OLTP")
    if abs(amount - quantity * prices[product]) > CENT:
        raise ValueError("montant incohérent avec la quantité et le prix")
    return {
        **row, "client_id": client, "produit_id": product, "quantite": quantity,
        "montant": amount, "date_vente": sale_date,
    }


def read_candidates(report, columns, existing_sales):
    key = columns[0]
    candidates = {}
    with report.path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        header = next(reader, [])
        if sorted(header) != sorted(columns):
            raise ValueError(f"En-tête invalide dans {report.path.name}")
        while True:
            line = reader.line_num + 1
            raw = next(reader, None)
            if raw is None:
                break
            report.read += 1
            try:
                if len(raw) != len(header):
                    raise ValueError("nombre de colonnes invalide")
                row = {name: value.strip() for name, value in zip(header, raw)}
                identifier = integer(row[key], key)
                if identifier in existing_sales:
                    report.duplicates += 1
                    continue
                if report.table == "ventes":
                    candidates[line] = identifier, None, line, raw, row
                    continue
                timestamp = source_timestamp(row["updated_at"])
                if identifier in candidates:
                    report.duplicates += 1
                    if timestamp <= candidates[identifier][1]:
                        continue
                candidates[identifier] = identifier, timestamp, line, raw, row
            except ValueError as error:
                report.rejects.append((line, str(error), raw))
    return header, candidates.values()


def insert_rows(connection, table, columns, values):
    names = [sql.Identifier(name) for name in columns]
    query = sql.SQL("INSERT INTO public.{} AS cible ({}) VALUES ({}) ON CONFLICT ({}) ").format(
        sql.Identifier(table), sql.SQL(", ").join(names),
        sql.SQL(", ").join(sql.Placeholder() for _ in names), names[0],
    )
    if table == "ventes":
        query += sql.SQL("DO NOTHING")
    else:
        query += sql.SQL(
            "DO UPDATE SET ({}) = ({}) WHERE EXCLUDED.updated_at >= cible.updated_at "
            "AND ({}) IS DISTINCT FROM ({})"
        ).format(
            sql.SQL(", ").join(names[1:]),
            sql.SQL(", ").join(sql.Identifier("excluded", name) for name in columns[1:]),
            sql.SQL(", ").join(sql.Identifier("cible", name) for name in columns[1:-1]),
            sql.SQL(", ").join(sql.Identifier("excluded", name) for name in columns[1:-1]),
        )
    with connection.cursor() as cursor:
        cursor.executemany(query, values)
        return cursor.rowcount


def load_file(connection, report, lot, processed_at, today, reject_dir):
    if report.table == "ventes" and lot == "lot1" and not report.path.exists():
        report.status = "skip"
        report.message = "Fichier de ventes absent au lot 1"
        return

    table = report.table
    columns = COLUMNS[table].split()
    existing_sales = set()
    categories = set()
    clients = set()
    prices = {}
    if table == "produits":
        categories = {row[0] for row in connection.execute("SELECT categorie_id FROM public.categories")}
    if table == "ventes":
        clients = {row[0] for row in connection.execute("SELECT client_id FROM public.clients")}
        prices = dict(connection.execute("SELECT produit_id, prix FROM public.produits"))
        existing_sales = {row[0] for row in connection.execute("SELECT vente_id FROM public.ventes")}

    header, candidates = read_candidates(report, columns, existing_sales)
    values = []
    for identifier, timestamp, line, raw, row in candidates:
        if identifier in existing_sales:
            report.duplicates += 1
            continue
        try:
            cleaned = transform(table, row, categories, clients, prices, today)
        except ValueError as error:
            report.rejects.append((line, str(error), raw))
            continue
        cleaned[columns[0]] = identifier
        if timestamp is not None:
            cleaned["updated_at"] = timestamp
        values.append((*[cleaned[name] for name in columns], processed_at))
        if table == "ventes":
            existing_sales.add(identifier)

    if report.rejects:
        reject_dir.mkdir(parents=True, exist_ok=True)
        with (reject_dir / report.path.name).open("w", encoding="utf-8", newline="") as target:
            writer = csv.writer(target)
            writer.writerow(["numero_ligne", "motif", *header, "champs_supplementaires"])
            for line, reason, raw in sorted(report.rejects):
                fields = raw[:len(header)] + [""] * max(0, len(header) - len(raw))
                extras = json.dumps(raw[len(header):], ensure_ascii=False) if len(raw) > len(header) else ""
                writer.writerow([line, reason, *fields, extras])
    if values:
        report.written = insert_rows(connection, table, [*columns, "date_traitement"], values)
    report.message = f"{report.written} lignes écrites, {report.duplicates} doublons ignorés"


def append_log(target, reports, processed_at, *, pipeline="novashop_csv_to_oltp", step=None):
    fcntl.flock(target, fcntl.LOCK_EX)
    try:
        target.seek(0, 2)
        writer = csv.writer(target)
        if target.tell() == 0:
            writer.writerow(LOG_COLUMNS)
        for report in reports:
            writer.writerow((
                processed_at.isoformat(), os.getenv("NOVASHOP_PIPELINE", pipeline),
                os.getenv("NOVASHOP_STEP") or step or f"charger_{report.table}",
                str(report.path), report.target or f"oltp.{report.table}", report.started.isoformat(),
                report.finished.isoformat(), f"{report.duration:.3f}", report.read,
                len(report.rejects), report.status, report.message,
            ))
        target.flush()
    finally:
        fcntl.flock(target, fcntl.LOCK_UN)


def load_lot(lot, source, journal):
    processed_at = datetime.now(UTC)
    reject_dir = OUTPUT / "rejets" / f"{lot}-{processed_at:%Y%m%dT%H%M%S}-{uuid4().hex[:8]}"
    reports = []
    committed = False
    table = next(iter(COLUMNS))
    try:
        with connect_database("OLTP", "5433") as connection:
            connection.execute("SELECT pg_advisory_xact_lock(73103)")
            today = date.today()
            for table in COLUMNS:
                report = FileReport(table, source / f"{table}.csv")
                reports.append(report)
                try:
                    load_file(connection, report, lot, processed_at, today, reject_dir)
                finally:
                    report.finish()
        committed = True
    except (OSError, ValueError, csv.Error, psycopg.Error) as error:
        if not reports:
            reports.append(FileReport(table, source / f"{table}.csv"))
            reports[-1].finish()
        detail = f"Erreur PostgreSQL ({type(error).__name__})" if isinstance(error, psycopg.Error) else str(error)
        for report in reports:
            if report.status != "skip":
                report.status = "error"
                report.message = f"Lot annulé (rollback) · {detail}"

    try:
        append_log(journal, reports, processed_at)
    except OSError as error:
        state = "Lot validé en base" if committed else "Lot annulé"
        print(f"{state}, journal non écrit · {error}", file=sys.stderr)
        return 1
    for report in reports:
        print(f"{report.table} {report.status} · {report.message} · {len(report.rejects)} rejets")
    return 0 if committed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lot", metavar="lotN")
    parser.add_argument("--source-dir", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"lot[1-9][0-9]*", args.lot):
        parser.error("le lot doit être nommé lotN, avec N entier positif")
    source = args.source_dir or ROOT / "brief/lots_1_et_2" / args.lot
    try:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        with (OUTPUT / "etl_log.csv").open("a", encoding="utf-8", newline="") as journal:
            return load_lot(args.lot, source, journal)
    except OSError as error:
        print(f"Échec du journal OLTP · {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
