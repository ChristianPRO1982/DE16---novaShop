# NovaShop

Le dépôt contient l’environnement local de la chaîne de données NovaShop et les fichiers CSV fournis pour le projet.

## Choix techniques

- **PostgreSQL 17 avec Docker Compose.** Le brief prévoit deux bases distinctes, `novashop_oltp` et `novashop_olap`. Chacune tourne dans son propre conteneur, avec un volume persistant et la possibilité de redémarrer séparément.
- **Python 3.12 avec uv et psycopg.** Python convient au volume des CSV fournis. uv verrouille les dépendances pour reproduire l’environnement, et psycopg sert à vérifier les connexions aux deux bases.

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

## Charger les CSV dans l’OLTP

Une fois PostgreSQL démarré et le schéma installé, charger le lot souhaité depuis la racine.

```sh
uv run --locked --env-file .env python scripts/load_oltp.py lot1
uv run --locked --env-file .env python scripts/load_oltp.py lot2
```

Pour la recette de l’historisation, terminer le traitement OLAP du lot 1 avant de charger le lot 2. Le journal et les fichiers de rejet se trouvent dans `var/etl/`. [Détails du chargement](docs/README.md#chargement-des-csv-vers-loltp)

## Organisation du dépôt

| Emplacement | Rôle |
| --- | --- |
| [`brief/`](brief/) | Sujet de l’école et CSV d’entrée des deux lots. |
| [`docs/`](docs/README.md) | Documentation de développement et paramètres de connexion. |
| [`rendu/`](rendu/README.md) | Réponses et livrables à remettre à l’école. |
| [`scripts/`](scripts/) | Installation locale, contrôle des connexions et chargement des CSV. |
| [`sql/`](sql/) | Schéma SQL de la base OLTP. |
| [`compose.yaml`](compose.yaml) et [`.env.example`](.env.example) | Services Docker et modèle de configuration locale. Les mots de passe sont renseignés dans `.env`, ignoré par Git. |
| [`pyproject.toml`](pyproject.toml) et [`uv.lock`](uv.lock) | Version de Python et dépendances du projet. |
| [`roadmap.md`](roadmap.md) | Suivi des étapes et de leur validation. |
