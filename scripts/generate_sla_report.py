"""Générer le tableau de bord local des engagements de service."""

import csv
import fcntl
import math
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

import psycopg

from check_connections import connect_database
from load_oltp import LOG_COLUMNS, OUTPUT


REPORT = OUTPUT.parent / "sla/index.html"
PARIS = ZoneInfo("Europe/Paris")
WINDOW = "30 jours glissants"
OK = "Dans la cible"
OUTSIDE = "Hors cible"
UNMEASURED = "Non mesuré"
UNAVAILABLE = "Source indisponible"


@dataclass(frozen=True)
class Indicator:
    title: str
    target: str
    window: str
    source: str
    value: str
    status: str
    detail: str


@dataclass(frozen=True)
class LogEntry:
    pipeline: str
    batch: datetime
    started: datetime
    finished: datetime
    target: str
    status: str
    read: int
    rejected: int


JOURNAL_INDICATORS = (
    ("Réussite des traitements par fichier", "≥ 99 %", WINDOW, "Journal ETL · fichiers"),
    ("Taux de rejet CSV", "≤ 1 %", WINDOW, "Journal ETL · OLTP"),
    ("Durée des lots OLTP · P95", "≤ 30 s", WINDOW, "Journal ETL · OLTP"),
)
SALES_INDICATOR = (
    "Couverture des ventes OLAP", "100 % et 0 vente inattendue",
    "État courant", "PostgreSQL · OLTP et OLAP",
)


def timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Horodatage sans fuseau")
    return parsed


def parse_log_row(row: dict) -> LogEntry:
    if set(row) != set(LOG_COLUMNS) or any(value is None for value in row.values()):
        raise ValueError("Ligne du journal incomplète")
    batch, start, end = (
        timestamp(row[name]) for name in ("date_traitement", "heure_debut", "heure_fin")
    )
    read, rejected = int(row["lignes_traitees"]), int(row["lignes_rejetees"])
    if start > end or not 0 <= rejected <= read or row["statut"] not in {"ok", "error", "skip"}:
        raise ValueError("Valeurs du journal incohérentes")
    return LogEntry(row["pipeline"], batch, start, end, row["cible"], row["statut"], read, rejected)


def journal_entries(path: Path) -> list[LogEntry]:
    with path.open(encoding="utf-8", newline="") as source:
        fcntl.flock(source, fcntl.LOCK_SH)
        reader = csv.DictReader(source, strict=True)
        if reader.fieldnames is not None and tuple(reader.fieldnames) != LOG_COLUMNS:
            raise ValueError("En-tête du journal invalide")
        return [parse_log_row(row) for row in reader]


def number(value: int) -> str:
    return f"{value:,}".replace(",", "\u202f")


def percentage(rate: float) -> str:
    return f"{rate:.2%}".replace(".", ",").replace("%", " %")


def journal_indicators(path: Path, now: datetime) -> list[Indicator]:
    try:
        entries = journal_entries(path)
    except FileNotFoundError:
        entries = []
    except (OSError, ValueError, csv.Error):
        return [
            Indicator(*spec, "—", UNAVAILABLE, "Lecture du journal impossible.")
            for spec in JOURNAL_INDICATORS
        ]

    cutoff = now - timedelta(days=30)
    recent = [entry for entry in entries if cutoff <= entry.finished <= now]
    success = sum(entry.status == "ok" for entry in recent)
    errors = sum(entry.status == "error" for entry in recent)
    skipped = sum(entry.status == "skip" for entry in recent)
    ratio = success / (success + errors) if success + errors else None
    success_indicator = Indicator(
        *JOURNAL_INDICATORS[0],
        percentage(ratio) if ratio is not None else "—",
        UNMEASURED if ratio is None else OK if ratio >= 0.99 else OUTSIDE,
        f"{number(success)} réussites · {number(errors)} erreurs · {number(skipped)} skip exclus",
    )

    valid_oltp = [entry for entry in recent if entry.target.startswith("oltp.") and entry.status == "ok"]
    read = sum(entry.read for entry in valid_oltp)
    rejected = sum(entry.rejected for entry in valid_oltp)
    ratio = rejected / read if read else None
    rejection_indicator = Indicator(
        *JOURNAL_INDICATORS[1],
        percentage(ratio) if ratio is not None else "—",
        UNMEASURED if ratio is None else OK if ratio <= 0.01 else OUTSIDE,
        f"{number(rejected)} rejets / {number(read)} lignes lues dans les fichiers OLTP validés",
    )

    batches = defaultdict(list)
    for entry in entries:
        if entry.target.startswith("oltp."):
            batches[entry.pipeline, entry.batch].append(entry)
    durations = []
    for batch in batches.values():
        statuses = {entry.status for entry in batch}
        end = max(entry.finished for entry in batch)
        if "ok" in statuses and "error" not in statuses and cutoff <= end <= now:
            durations.append((end - min(entry.started for entry in batch)).total_seconds())
    durations.sort()
    p95 = durations[math.ceil(0.95 * len(durations)) - 1] if durations else None
    duration_indicator = Indicator(
        *JOURNAL_INDICATORS[2],
        f"{p95:.3f}".rstrip("0").rstrip(".").replace(".", ",") + " s" if p95 is not None else "—",
        UNMEASURED if p95 is None else OK if p95 <= 30 else OUTSIDE,
        f"{number(len(durations))} lots OLTP validés",
    )
    return [success_indicator, rejection_indicator, duration_indicator]


def sales_indicator() -> Indicator:
    sources = (
        ("OLTP", "5433", "SELECT vente_id FROM public.ventes"),
        ("OLAP", "5434", "SELECT vente_id FROM mart.fct_ventes"),
    )
    ids = []
    for role, port, query in sources:
        try:
            with connect_database(role, port) as connection:
                connection.execute("SET TRANSACTION READ ONLY")
                ids.append({row[0] for row in connection.execute(query)})
        except (OSError, ValueError, psycopg.Error):
            return Indicator(*SALES_INDICATOR, "—", UNAVAILABLE, f"Lecture {role} impossible.")

    expected, actual = ids
    missing = len(expected - actual)
    unexpected = len(actual - expected)
    matched = len(expected) - missing
    if missing or unexpected:
        status = OUTSIDE
    else:
        status = OK if expected else UNMEASURED
    return Indicator(
        *SALES_INDICATOR, percentage(matched / len(expected)) if expected else "—", status,
        f"{number(matched)} ventes sur {number(len(expected))} · "
        f"{number(missing)} manquantes · {number(unexpected)} inattendues",
    )


def render(indicators: list[Indicator], generated: datetime) -> str:
    styles = {OK: "ok", OUTSIDE: "outside", UNMEASURED: "neutral", UNAVAILABLE: "unavailable"}
    cards = "\n".join(
        f"""<article class="card">
        <h2>{escape(item.title)}</h2>
        <p class="value">{escape(item.value)}</p>
        <p class="status {styles[item.status]}">{escape(item.status)}</p>
        <p>{escape(item.detail)}</p>
        <dl><dt>Cible</dt><dd>{escape(item.target)}</dd>
        <dt>Fenêtre</dt><dd>{escape(item.window)}</dd>
        <dt>Source</dt><dd>{escape(item.source)}</dd></dl>
        </article>"""
        for item in indicators
    )
    local_time = generated.astimezone(PARIS).strftime("%d/%m/%Y à %H:%M:%S %Z")
    return f"""<!doctype html>
<html lang="fr">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NovaShop · Suivi du service</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #f2f5f7; color: #142737; font: 16px/1.5 system-ui, sans-serif; }}
  main {{ max-width: 72rem; margin: auto; padding: clamp(1rem, 4vw, 3rem); }}
  header {{ margin-bottom: 2rem; border-bottom: 2px solid #1d5075; }}
  h1 {{ margin: 0; font-size: clamp(1.8rem, 4vw, 2.7rem); }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr)); gap: 1rem; }}
  .card {{ background: white; border: 1px solid #c3d0d9; border-radius: 0.75rem; padding: 1.4rem; }}
  h2 {{ font-size: 1.15rem; margin: 0; }}
  .value {{ font-size: 2.4rem; font-weight: 700; margin: .15em 0; font-variant-numeric: tabular-nums; }}
  .status {{ display: inline-block; border-radius: .35rem; padding: .15rem .5rem; margin: 0; font-weight: 650; }}
  .ok {{ background: #dcf2e4; color: #135234; }}
  .outside {{ background: #fbe1dd; color: #8b2227; }}
  .neutral {{ background: #e8edf2; color: #354b5c; }}
  .unavailable {{ background: #faeccd; color: #714510; }}
  dl {{ display: grid; grid-template-columns: max-content 1fr; gap: .25rem .75rem; margin-bottom: 0; }}
  dt {{ font-weight: 650; }}
  dd {{ margin: 0; }}
</style>
<main>
  <header>
    <h1>NovaShop · Suivi du service</h1>
    <p>Généré le <time datetime="{generated.isoformat()}">{escape(local_time)}</time></p>
  </header>
  <section class="grid" aria-label="Indicateurs de service">
    {cards}
  </section>
</main>
</html>
"""


def write_report(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(html)
            file.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def main() -> int:
    generated = datetime.now(UTC)
    indicators = [*journal_indicators(OUTPUT / "etl_log.csv", generated), sales_indicator()]
    try:
        write_report(REPORT, render(indicators, generated))
    except OSError as error:
        print(f"Échec de la génération du rapport · {error}", file=sys.stderr)
        return 1
    print(f"Rapport généré · {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
