FROM apache/airflow:3.4.0-python3.12
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

USER root
WORKDIR /opt/novashop
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-python-downloads

COPY airflow/dags/ airflow/dags/
COPY scripts/ scripts/
COPY sql/ sql/
COPY dbt/ dbt/
USER airflow
