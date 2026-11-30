# Documentation de développement

## Connexions PostgreSQL

Les ETL lancés depuis la machine hôte utilisent les paramètres ci-dessous. Le script `scripts/check_connections.py` vérifie que chaque connexion arrive sur la base attendue.

| Paramètre | OLTP | OLAP |
| --- | --- | --- |
| Base | `novashop_oltp` | `novashop_olap` |
| Hôte depuis la machine | `127.0.0.1` | `127.0.0.1` |
| Port depuis la machine | `OLTP_PORT` (défaut `5433`) | `OLAP_PORT` (défaut `5434`) |
| Hôte et port depuis le réseau Compose | `oltp:5432` | `olap:5432` |
| Compte d’initialisation local | `postgres` | `postgres` |
| Variable du mot de passe dans `.env` | `OLTP_PASSWORD` | `OLAP_PASSWORD` |

Chaque conteneur initialise sa base et son mot de passe lorsque son volume est vide. Pour changer le mot de passe après l’initialisation, le modifier dans PostgreSQL puis mettre sa valeur à jour dans `.env`.

## Intégration de dbt et d’Airflow

- Configurer la cible dbt sur `novashop_olap`. L’ETL 2 rendra les données OLTP accessibles dans l’OLAP avant l’exécution des modèles et snapshots.
- Prévoir deux connexions PostgreSQL dans Airflow, `novashop_oltp` et `novashop_olap`. Dans chaque connexion, renseigner l’hôte et le port selon l’emplacement d’Airflow, puis indiquer la base, le compte et le mot de passe correspondants.
- Créer les rôles `engineer` et `analyst` à l’étape de configuration des accès.

## Fichiers d’entrée

Les CSV se trouvent sous [`brief/lots_1_et_2/`](../brief/lots_1_et_2/). Chaque lot contient l’état complet de ses fichiers. Le lot 1 fournit les clients, les catégories et les produits. Le fichier des ventes arrive au lot 2.
