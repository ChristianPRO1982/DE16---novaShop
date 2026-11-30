# Sauvegardes et restauration OLAP

Le service `backup` utilise cron et PostgreSQL 17. Il se connecte à `olap:5432` avec `backup_novashop`, un compte de lecture dédié. La commande de configuration génère `var/backup/.pgpass` en mode `0600`, puis le réutilise à chaque relance. Au démarrage, le conteneur prépare une copie privée pour les tâches cron. [Démarrage du service](../README.md#sauvegarder-lolap)

Les archives au format custom, horodatées en UTC, et leur journal sont conservés dans le volume Docker `olap_backups`. Les archives de plus de 30 jours sont purgées après la réussite d’une sauvegarde du même type. Le volume suit le cycle de vie des autres volumes du projet.

```sh
docker compose -f compose.yaml -f compose.backup.yaml exec -T -u postgres backup \
  ls -lh /var/lib/novashop/backups
docker compose -f compose.yaml -f compose.backup.yaml exec -T -u postgres backup \
  tail /var/lib/novashop/backups/backup.log
```

## Restaurer dans un conteneur de recette isolé

Démarrer un PostgreSQL 17 temporaire sans réseau, attendre qu’il soit prêt et créer deux bases vides.

```sh
docker run --rm -d --network none --name novashop-restore-test \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:17
until docker exec novashop-restore-test pg_isready -h 127.0.0.1 -U postgres; do sleep 1; done
docker exec novashop-restore-test createdb -U postgres restore_full
docker exec novashop-restore-test createdb -U postgres restore_snapshots
```

Renseigner les deux noms d’archives relevés dans le volume. Restituer les données dans les bases de test avec `pg_restore`.

```sh
set -o pipefail
full_archive=novashop_olap_full_HORODATAGE.dump
snapshots_archive=novashop_olap_snapshots_HORODATAGE.dump

restore_archive() {
  docker compose -f compose.yaml -f compose.backup.yaml exec -T -u postgres backup \
    cat "/var/lib/novashop/backups/$1" |
    docker exec -i novashop-restore-test pg_restore -U postgres \
      --exit-on-error --single-transaction --no-owner --no-acl -d "$2"
}

restore_archive "$full_archive" restore_full
restore_archive "$snapshots_archive" restore_snapshots
```

Après le lot 2, la base complète doit contenir `staging`, `snapshots` et `mart`, avec 5 000 ventes dans `mart.fct_ventes`. La base partielle doit contenir le schéma applicatif `snapshots` avec 595 versions client et 95 versions produit. Une ligne avec `dbt_valid_to` renseigné confirme la restauration de l’historique.

```sh
docker exec novashop-restore-test psql -U postgres -d restore_full \
  -c 'SELECT count(*) FROM mart.fct_ventes'
docker exec novashop-restore-test psql -U postgres -d restore_snapshots \
  -c 'SELECT count(*), count(dbt_valid_to) FROM snapshots.snap_clients' \
  -c 'SELECT count(*), count(dbt_valid_to) FROM snapshots.snap_produits'
docker stop novashop-restore-test
```

Les options de recette attribuent les objets au compte local de restauration. Pour une remise en service, reconfigurer les accès et appliquer les décisions d’effacement avant de rouvrir la base. [Procédure RGPD](RGPD.md)
