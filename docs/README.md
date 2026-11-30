# Documentation de développement

## Connexions PostgreSQL

Le script de contrôle utilise les paramètres ci-dessous. Ils serviront aussi aux futurs ETL lancés depuis la machine hôte.

| Paramètre | OLTP | OLAP |
| --- | --- | --- |
| Base | `novashop_oltp` | `novashop_olap` |
| Hôte depuis la machine | `127.0.0.1` | `127.0.0.1` |
| Port depuis la machine | `OLTP_PORT` (défaut `5433`) | `OLAP_PORT` (défaut `5434`) |
| Hôte et port depuis le réseau Compose | `oltp:5432` | `olap:5432` |
| Compte d’initialisation local | `postgres` | `postgres` |
| Variable du mot de passe dans `.env` | `OLTP_PASSWORD` | `OLAP_PASSWORD` |

Chaque conteneur initialise sa base et son mot de passe lorsque son volume est vide. Pour changer le mot de passe après l’initialisation, le modifier dans PostgreSQL puis mettre sa valeur à jour dans `.env`.

## Validation de l’environnement

Avec `--wait`, Docker Compose attend que `pg_isready` confirme la disponibilité de PostgreSQL dans chaque conteneur. Le script Python s’authentifie ensuite depuis la machine hôte et compare le résultat de `SELECT current_database()` au nom attendu. Il renvoie le code `1` si une connexion échoue ou si le nom de la base diffère. [Script de contrôle](../scripts/check_connections.py)

Le démarrage a été testé avec deux volumes vierges. Les deux connexions ont abouti. Un mot de passe OLTP erroné a provoqué un échec explicite, et le script a tout de même validé la connexion OLAP.

## Schéma OLTP

Les quatre tables se trouvent dans `public` sur `novashop_oltp`. Les clés primaires reprennent les identifiants des CSV en `BIGINT`. Un produit référence une catégorie et une vente référence un client et un produit. PostgreSQL refuse la suppression d’une ligne encore référencée. [Script SQL](../sql/oltp/schema.sql)

- Les dates de naissance et de vente utilisent `DATE`. Le code postal reste un texte de cinq chiffres pour conserver les zéros initiaux. Le téléphone accepte `NULL`.
- Les prix et les montants utilisent `NUMERIC` à deux décimales. Le prix et la quantité doivent être strictement positifs, et le libellé d’une catégorie doit contenir autre chose que des espaces.
- `updated_at` conserve l’horodatage source sans fuseau pour les clients, les catégories et les produits. L’ETL renseignera `date_traitement` avec l’instant du chargement dans les quatre tables.

Le schéma a été installé sur une base de test vide, puis rejoué après insertion de données. Les données ont été conservées, et les tests ont confirmé le rejet des doublons de clé primaire, des références orphelines et des valeurs contraires aux contraintes.

## Intégration de dbt et d’Airflow

- Configurer la cible dbt sur `novashop_olap`. L’ETL 2 rendra les données OLTP accessibles dans l’OLAP avant l’exécution des modèles et snapshots.
- Prévoir deux connexions PostgreSQL dans Airflow, `novashop_oltp` et `novashop_olap`. Dans chaque connexion, renseigner l’hôte et le port selon l’emplacement d’Airflow, puis indiquer la base, le compte et le mot de passe correspondants.
- Créer les rôles `engineer` et `analyst` à l’étape de configuration des accès.

## Fichiers d’entrée

Les CSV se trouvent sous [`brief/lots_1_et_2/`](../brief/lots_1_et_2/). Chaque lot contient l’état complet de ses fichiers. Le lot 1 fournit les clients, les catégories et les produits. Le fichier des ventes arrive au lot 2.

## Chargement des CSV vers l’OLTP

Le chargeur traite les catégories, les clients, les produits puis les ventes dans une seule transaction PostgreSQL. Pour les trois premiers fichiers, il garde la version la plus récente d’un identifiant en double. Pour les ventes, il ignore les identifiants déjà chargés. Une relance conserve le `date_traitement` des lignes inchangées. Pour tester un jeu de fichiers distinct du brief, ajouter `--source-dir chemin/vers/le/lot` à la commande du README.

- `var/etl/etl_log.csv` cumule les résultats par fichier. `lignes_traitees` compte les lignes lues, y compris les doublons. Le message indique les écritures et les doublons ignorés. L’absence du fichier de ventes au lot 1 est enregistrée avec le statut `skip`.
- `var/etl/rejets/` contient un CSV par fichier ayant produit des rejets, dans un dossier propre à l’exécution. Chaque rejet contient le numéro de ligne, le motif et les champs CSV d’origine.
- Une ligne invalide est écartée et le lot peut être validé. Une erreur de fichier ou de base annule les écritures du lot et fait sortir la commande avec un code non nul.
