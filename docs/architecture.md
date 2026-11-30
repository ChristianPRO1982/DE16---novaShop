# Architecture NovaShop

```mermaid
flowchart LR
    csv["CSV d'un lot"] --> oltp["ETL 1 · PostgreSQL OLTP"]
    subgraph olap["PostgreSQL OLAP"]
        staging["staging"] --> dbt["dbt · snapshots et modèles"]
        dbt --> mart["mart · dimensions et faits"]
    end
    oltp -->|ETL 2| staging
    airflow["Airflow · novashop_pipeline"] -.-> oltp
    airflow -.-> staging
    airflow -.-> dbt
    airflow --> slack["Alerte Slack sur échec"]
    oltp --> journal["etl_log.csv et rejets"]
    staging --> journal
    dbt --> journal
    journal --> sla["Tableau de bord SLA"]
    oltp --> sla
    mart --> sla
    cron["cron · pg_dump"] --> archives["Archives complète et snapshots"]
    olap -.-> cron
```

Les bases OLTP et OLAP tournent dans deux conteneurs PostgreSQL distincts. L’ETL 1 valide les CSV et applique le lot dans une transaction. L’ETL 2 copie les quatre tables dans `staging` à partir d’un même état de l’OLTP. dbt construit les snapshots puis les modèles utilisés pour l’analyse.

## Entrepôt en flocon

```mermaid
erDiagram
    DIM_CLIENT ||--o{ FCT_VENTES : client_sk
    DIM_PRODUIT ||--o{ FCT_VENTES : produit_sk
    DIM_DATE ||--o{ FCT_VENTES : date_id
    DIM_CATEGORIE ||--o{ DIM_PRODUIT : categorie_id
```

- `dim_client` et `dim_produit` conservent une ligne par version, avec les dates de validité et la clé de substitution issue de dbt. Les snapshots comparent les champs métier.
- `dim_categorie` expose le libellé courant de chaque catégorie. `dim_date` contient une ligne par jour entre la première et la dernière vente.
- `fct_ventes` conserve une ligne par vente. Une nouvelle vente prend les clés du client et du produit en vigueur lors de son chargement. Une relance conserve les clés déjà enregistrées.

Les liens du diagramme représentent les jointures du mart. Les tests dbt contrôlent l’unicité, les relations et la présence des ventes attendues. [Modèles et tests dbt](../dbt/)
