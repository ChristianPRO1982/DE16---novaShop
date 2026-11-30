# NovaShop

## Démarrage local

Prérequis · Docker avec Compose v2 et [uv](https://docs.astral.sh/uv/). uv gère l’environnement Python 3.12 du projet.

Depuis la racine du dépôt, créer le fichier de configuration local une seule fois.

```sh
cp .env.example .env
```

Renseigner deux mots de passe de développement dans `.env`. Les ports par défaut sont `5433` pour l’OLTP et `5434` pour l’OLAP. Adapter ces valeurs dans `.env` si les ports sont déjà utilisés.

```sh
docker compose up -d --wait
uv run --locked --env-file .env python scripts/check_connections.py
```

Le script affiche une ligne `OK` par base. Pour arrêter les conteneurs en conservant les données, utiliser `docker compose down`.

## Dossiers

- [Brief et fichiers CSV](brief/)
- [Documentation de développement](docs/)
- [Livrables scolaires](rendu/)
