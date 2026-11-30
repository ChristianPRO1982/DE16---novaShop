# NovaShop

Le dépôt contient l’environnement local de la chaîne de données NovaShop, les chargeurs PostgreSQL et les modèles dbt de l’entrepôt.

[Dossier de rendu et résultats de recette](rendu/README.md)

## Choix techniques

- **PostgreSQL 17 avec Docker Compose.** Le brief prévoit deux bases distinctes, `novashop_oltp` et `novashop_olap`. Chacune tourne dans son propre conteneur, avec un volume persistant et la possibilité de redémarrer séparément.
- **Python 3.12 avec uv et psycopg.** Les chargeurs utilisent psycopg pour écrire dans PostgreSQL. uv verrouille les dépendances Python et dbt.
- **dbt Core 1.12 avec l’adaptateur PostgreSQL.** dbt historise les clients et les produits et construit l’entrepôt en flocon.

## Démarrage local

Installer Docker avec Compose v2, Bash et [uv](https://docs.astral.sh/uv/).

Depuis la racine du dépôt, créer le fichier de configuration local une seule fois.

```sh
cp .env.example .env
```

Renseigner deux mots de passe de développement dans `.env`. Les ports par défaut sont `5433` pour l’OLTP et `5434` pour l’OLAP. Adapter ces valeurs dans `.env` si les ports sont déjà utilisés.

Depuis la racine du dépôt, rendre le lanceur exécutable si nécessaire, puis lancer l’installation.

```sh
chmod +x scripts/install.sh
./scripts/install.sh
```

Le script démarre PostgreSQL, vérifie les deux connexions et installe le schéma OLTP. Il peut être rejoué et s’arrête à la première erreur. Les étapes numérotées de `scripts/` peuvent aussi être lancées individuellement avec Bash depuis la racine.

Pour arrêter les conteneurs en conservant les données, utiliser `docker compose down`.

## Configurer les accès PostgreSQL

Renseigner `OLTP_ETL_PASSWORD` et `OLAP_ETL_PASSWORD` dans `.env` avec deux mots de passe distincts. Après l’installation, depuis la racine, remplacer les deux identifiants d’exemple par les comptes nominatifs de l’équipe et lancer la configuration.

```sh
uv run --locked --env-file .env python scripts/configure_access.py \
  --engineer-login prenom_ingenieur --analyst-login prenom_analyste
```

La commande demande les deux mots de passe nominatifs. Sur une installation existante, arrêter Airflow après la fin du DAG, appliquer les droits, puis recréer le service avec la commande de démarrage indiquée plus bas. [Droits PostgreSQL](docs/README.md#droits-postgresql) · [Documentation RGPD](docs/RGPD.md)

## Charger les CSV dans l’OLTP

Une fois PostgreSQL démarré, le schéma installé et les accès configurés, charger le lot 1 depuis la racine si ce chargement reste à faire.

```sh
uv run --locked --env-file .env python scripts/load_oltp.py lot1
```

Le journal et les fichiers de rejet se trouvent dans `var/etl/`. [Détails du chargement](docs/README.md#chargement-des-csv-vers-loltp)

## Construire l’entrepôt OLAP

Une fois le lot 1 chargé dans l’OLTP, copier les données dans l’OLAP et exécuter dbt.

```sh
uv run --locked --env-file .env python scripts/load_olap.py --source-dir brief/lots_1_et_2/lot1
```

Attendre la réussite de ce premier passage pour que dbt enregistre les versions du lot 1, puis charger le lot 2 et reconstruire les modèles.

```sh
uv run --locked --env-file .env python scripts/load_oltp.py lot2
uv run --locked --env-file .env python scripts/load_olap.py --source-dir brief/lots_1_et_2/lot2
```

Les dimensions et les ventes sont consultables dans le schéma `mart` de `novashop_olap`. [Architecture de l’entrepôt](docs/README.md#entrepôt-olap)

## Orchestrer avec Airflow

Une fois le schéma OLTP installé et les accès configurés, démarrer le service local Airflow depuis la racine.

```sh
mkdir -p var/inbox var/etl
AIRFLOW_UID="$(id -u)" docker compose -f compose.yaml -f compose.airflow.yaml up -d --build airflow
```

Ouvrir l’interface sur `http://127.0.0.1:8080` et activer le DAG `novashop_pipeline`. Il vérifie les lots disponibles chaque jour à 8 h, heure de Paris. On peut aussi le déclencher depuis l’interface.

Déposer les CSV dans `var/inbox/lotN/` par ordre d’arrivée, puis créer le fichier `.ready` une fois la copie terminée. Airflow le remplace par `.done` après réussite. Pour activer les alertes, renseigner `SLACK_WEBHOOK_URL` dans `.env` et recréer le service Airflow. [Accès à l’interface et suivi du DAG](docs/README.md#orchestration-airflow)

## Sauvegarder l’OLAP

Après la configuration des accès et le premier passage OLAP, provisionner le compte de sauvegarde et démarrer le service cron.

```sh
uv run --locked --env-file .env python scripts/configure_backup.py
docker compose -f compose.yaml -f compose.backup.yaml up -d --build backup
```

Le service sauvegarde les snapshots chaque jour à 21 h et l’OLAP complet le dimanche à 21 h 30, heure de Paris. Pour lancer une sauvegarde à la demande, utiliser `bash scripts/backup_olap.sh snapshots` ou `bash scripts/backup_olap.sh full`. [Archives, journal et restauration de recette](docs/sauvegardes.md)

## Suivre les engagements de service

Générer le tableau de bord depuis la racine du dépôt, puis ouvrir `var/sla/index.html` dans le navigateur.

```sh
uv run --locked --env-file .env python scripts/generate_sla_report.py
```

Relancer cette commande pour actualiser les mesures. [Indicateurs, formules et cibles](docs/SLA.md)

## Organisation du dépôt

| Emplacement | Rôle |
| --- | --- |
| [`brief/`](brief/) | Sujet de l’école et CSV d’entrée des deux lots. |
| [`docs/`](docs/README.md) | Documentation de développement, architecture et exploitation. |
| [`rendu/`](rendu/README.md) | Réponses et livrables à remettre à l’école. |
| [`scripts/`](scripts/) | Installation locale, contrôle des connexions et chargement des CSV. |
| [`sql/`](sql/) | Schéma de l’OLTP et tables de préparation OLAP. |
| [`dbt/`](dbt/) | Sources, snapshots, modèles et tests de l’entrepôt. |
| [`airflow/`](airflow/) et [`compose.airflow.yaml`](compose.airflow.yaml) | Image et DAG de l’orchestration locale. |
| [`backup/`](backup/) et [`compose.backup.yaml`](compose.backup.yaml) | Service cron et commandes de sauvegarde OLAP. |
| [`compose.yaml`](compose.yaml) et [`.env.example`](.env.example) | Services Docker et modèle de configuration locale. Les mots de passe sont renseignés dans `.env`, ignoré par Git. |
| [`pyproject.toml`](pyproject.toml) et [`uv.lock`](uv.lock) | Version de Python et dépendances du projet. |
| [`roadmap.md`](roadmap.md) | Suivi des étapes et de leur validation. |
