"""Orchestration quotidienne des lots NovaShop."""

import json
import logging
import os
import re
import subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pendulum
from airflow.exceptions import AirflowSkipException
from airflow.sdk import dag, get_current_context, task


ROOT = Path(__file__).resolve().parents[2]
INBOX = ROOT / "var/inbox"
DAG_ID = "novashop_pipeline"
ETL_PYTHON = ROOT / ".venv/bin/python"


def alert_slack(context):
    instance = context["ti"]
    webhook = os.getenv("SLACK_WEBHOOK_URL")
    if not webhook:
        logging.warning("SLACK_WEBHOOK_URL absent. Alerte non envoyée.")
        return
    message = {
        "text": f"Échec NovaShop · DAG {instance.dag_id} · tâche {instance.task_id} · run {instance.run_id}",
    }
    try:
        request = Request(
            webhook, data=json.dumps(message, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urlopen(request, timeout=10) as response:
            logging.info("Alerte Slack envoyée (HTTP %s).", response.status)
    except HTTPError as error:
        logging.error("Échec de l’envoi Slack (HTTP %s).", error.code)
    except (OSError, ValueError) as error:
        logging.error("Échec de l’envoi Slack (%s).", type(error).__name__)


def run_etl(script, *arguments):
    instance = get_current_context()["ti"]
    env = os.environ.copy()
    env["NOVASHOP_PIPELINE"] = instance.dag_id
    env["NOVASHOP_STEP"] = instance.task_id
    subprocess.run(
        [ETL_PYTHON, ROOT / "scripts" / script, *arguments],
        env=env, cwd=ROOT, check=True,
    )


@dag(
    dag_id=DAG_ID, schedule="0 8 * * *",
    start_date=pendulum.datetime(2026, 1, 1, tz="Europe/Paris"),
    catchup=False, max_active_runs=1,
    default_args={"on_failure_callback": alert_slack, "retries": 0},
)
def novashop_pipeline():
    @task
    def selectionner_lot():
        ready = [
            path for path in INBOX.glob("lot*")
            if re.fullmatch(r"lot[1-9][0-9]*", path.name)
            and not path.is_symlink() and (path / ".ready").is_file()
        ]
        if not ready:
            raise AirflowSkipException("Aucun lot prêt dans var/inbox/.")
        return min(ready, key=lambda path: int(path.name[3:])).name

    @task
    def charger_oltp(lot):
        run_etl("load_oltp.py", lot, "--source-dir", INBOX / lot)

    @task
    def traiter_olap(lot):
        run_etl("load_olap.py", "--stage", get_current_context()["ti"].task_id,
                "--source-dir", INBOX / lot)

    @task
    def marquer_lot_traite(lot):
        folder = INBOX / lot
        (folder / ".ready").replace(folder / ".done")

    lot = selectionner_lot()
    (
        charger_oltp(lot)
        >> traiter_olap.override(task_id="copier_olap")(lot)
        >> traiter_olap.override(task_id="historiser")(lot)
        >> traiter_olap.override(task_id="construire_dimensions")(lot)
        >> traiter_olap.override(task_id="charger_ventes")(lot)
        >> marquer_lot_traite(lot)
    )


dag = novashop_pipeline()
