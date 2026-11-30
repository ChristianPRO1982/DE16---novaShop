# Rendu NovaShop

NovaShop charge les lots CSV dans une base PostgreSQL OLTP, puis construit un entrepôt OLAP en flocon. dbt historise les clients et les produits. Airflow orchestre la chaîne, journalise ses étapes et déclenche les alertes sur échec.

## Livrables

| Élément | Où le trouver |
| --- | --- |
| Installation, démarrage et commandes manuelles | [README du projet](../README.md) |
| Architecture, schéma en flocon et historisation | [Architecture](../docs/architecture.md) · [Modèles dbt](../dbt/) |
| Orchestration, diagnostic et relance | [DAG Airflow](../airflow/dags/novashop_pipeline.py) · [Guide d’exploitation](../docs/exploitation.md) |
| Accès et traitement des données personnelles | [Droits PostgreSQL](../docs/README.md#droits-postgresql) · [Documentation RGPD](../docs/RGPD.md) |
| Sauvegardes et remise en service | [Procédure de restauration](../docs/sauvegardes.md) |
| Engagements et tableau de bord | [Indicateurs et cibles](../docs/SLA.md) |
| Vérification des deux lots et preuves | [Guide et résultats de recette](recette.md) |

Le [brief et les deux lots](../brief/) servent de référence. La réception d’une alerte dans un canal Slack réel reste à vérifier après configuration du webhook.
