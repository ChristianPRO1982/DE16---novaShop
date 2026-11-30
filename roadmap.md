# Roadmap NovaShop

[Consulter le brief NovaShop](brief/Brief_NovaShop.pdf)

Cochez une tâche une fois sa réalisation vérifiée. Les cases sous **Validation** servent à clôturer l’étape. Pour la recette, traitez le lot 1 jusqu’à l’OLAP avant de charger le lot 2, afin que dbt puisse observer les deux états successifs.

## 1. Préparer l’environnement de travail

- [x] Retenir Python 3.12 avec uv pour les ETL et PostgreSQL 17 dans Docker Compose.
- [x] Préparer deux instances PostgreSQL, chacune avec sa base et son volume. Vérifier les connexions avec Python et documenter les paramètres pour les ETL, dbt et Airflow.
- [x] Repérer les CSV sous `brief/lots_1_et_2/`. Chaque lot fournit un état complet de ses fichiers. Les ventes arrivent à partir du lot 2.
- [x] Documenter l’installation, les paramètres de connexion et les commandes de lancement. Garder les secrets hors du dépôt.

**Validation**

- [x] Le démarrage à partir de la documentation a été testé dans un environnement vierge. Les deux connexions PostgreSQL fonctionnent et un mot de passe erroné est refusé.

## 2. Modéliser et créer la base OLTP

- [x] Écrire le schéma SQL des tables `clients`, `categories`, `produits` et `ventes`, avec une clé primaire sur l’identifiant métier de chaque table.
- [x] Définir les clés étrangères de `produits` vers `categories` et de `ventes` vers `clients` et `produits`.
- [x] Définir les types adaptés aux dates, horodatages, quantités et montants. Stocker le code postal en texte sur cinq caractères et les prix avec deux décimales.
- [x] Prévoir `updated_at` pour les fichiers qui le fournissent et `date_traitement` dans chaque table pour tracer l’heure réelle du traitement.

**Validation**

- [x] Le schéma s’installe sur une base vide, conserve les données à la relance et rejette les clés en double et les références orphelines.

## 3. Construire l’ETL 1, des CSV vers l’OLTP

- [ ] Lire les CSV en UTF-8 avec virgules et en-têtes, dans l’ordre catégories, clients, produits, puis ventes. Gérer l’absence de `ventes.csv` au lot 1 avec le statut `skip`.
- [ ] Dédupliquer les clients par `client_id` en conservant la ligne au `updated_at` le plus récent. Normaliser les espaces, mettre le nom en majuscules et donner au prénom une initiale majuscule.
- [ ] Remplacer le téléphone vide par `NULL`, mettre l’e-mail en minuscules puis rejeter les formats invalides. Vérifier que le code postal contient cinq chiffres et conserve les zéros initiaux.
- [ ] Convertir `date_naissance` en date et `updated_at` en timestamp. Conserver l’horodatage source et renseigner `date_traitement` avec la date et l’heure réelles du traitement.
- [ ] Nettoyer les libellés de catégorie et rejeter les libellés vides. Valider le prix des produits, strictement positif et stocké à deux décimales, ainsi que l’existence de leur catégorie.
- [ ] Insérer ou mettre à jour les clients, les catégories et les produits par leur identifiant métier pour intégrer les changements du lot 2.
- [ ] Valider les ventes avec les clients et produits chargés, une quantité entière strictement positive et une date valide non future. Comparer le montant au produit de la quantité et du prix avec une tolérance de 0,01.
- [ ] Insérer les ventes en ignorant les identifiants de vente déjà présents avec `ON CONFLICT DO NOTHING`.
- [ ] Écrire les lignes rejetées à part avec leur motif et reporter leur nombre dans `lignes_rejetees`. Traiter les doublons et les valeurs manquantes selon les règles de chaque champ pour que le reste du fichier puisse être chargé.

**Validation**

- [ ] Sur une base de test, contrôler les volumes OLTP après chaque lot. Le lot 1 donne 500 clients, 8 catégories, 80 produits et 0 vente. Le lot 2 donne 550 clients, 9 catégories, 85 produits et 5 000 ventes.
- [ ] Vérifier un code postal commençant par zéro, un téléphone vide et les mises à jour du lot 2. Tester aussi des entrées invalides sur des fichiers de test séparés et vérifier leurs motifs de rejet.
- [ ] Rejouer le lot 2 sur la base de test et confirmer qu’aucune vente n’est ajoutée en double.

## 4. Construire l’ETL 2 et l’entrepôt OLAP

- [ ] Rendre les données nettoyées de l’OLTP accessibles à dbt depuis l’OLAP et déclarer les sources correspondantes.
- [ ] Configurer `snap_clients` et `snap_produits` avec la stratégie dbt `check`, respectivement sur `client_id` et `produit_id`. Comparer les colonnes métier et exclure les horodatages techniques et l’horodatage source de la comparaison.
- [ ] Construire `dim_client` et `dim_produit` en SCD type 2 avec une ligne par version, ses dates de validité, un indicateur de version courante et des clés de substitution stables `client_sk` et `produit_sk`.
- [ ] Construire `dim_categorie` en SCD type 1 et y rattacher `dim_produit` pour former le flocon.
- [ ] Construire `dim_date` avec une ligne par jour entre la première et la dernière vente, année, trimestre, mois et jour de la semaine. Gérer le lot 1 sans vente.
- [ ] Construire `fct_ventes` en incrémental au grain d’une ligne par vente. Calculer `date_id` depuis `date_vente` et rattacher chaque nouvelle vente aux versions courantes du client et du produit lors du chargement.

**Validation**

- [ ] Sur un environnement de recette vide, traiter le lot 1 de bout en bout puis le lot 2. Comparer les volumes aux cibles ci-dessous.
- [ ] Retrouver l’ancienne et la nouvelle adresse d’un client et l’ancienne et la nouvelle catégorie d’un produit recatégorisé. Vérifier qu’une seule version est courante par identifiant métier et que le renommage d’une catégorie écrase son ancien libellé.
- [ ] Vérifier que les ventes référencent des clés de dimensions existantes et que rejouer le lot 2 ne crée ni vente en double ni version dbt supplémentaire.
- [ ] Vérifier que les ventes référencent des clés de dimensions existantes et que rejouer le lot 2 ne crée ni vente en double ni version dbt supplémentaire.

| Table OLAP | Après le lot 1 | Après le lot 2 |
| --- | ---: | ---: |
| `dim_client` | 500 | 595 |
| `dim_produit` | 80 | 95 |
| `dim_categorie` | 8 | 9 |
| `fct_ventes` | 0 | 5 000 |

## 5. Orchestrer, journaliser et alerter

- [ ] Définir la fréquence du DAG Airflow et enchaîner le chargement OLTP, le transfert vers l’OLAP, les snapshots dbt, les dimensions et les faits.
- [ ] Alimenter `etl_log.csv` avec une ligne par fichier pour chaque étape qui le traite. Reporter le `dag_id` dans `pipeline` et le `task_id` dans `etape`.
- [ ] Renseigner toutes les colonnes du journal dans l’ordre demandé.  
  `date_traitement,pipeline,etape,fichier_entree,cible,heure_debut,heure_fin,duree_s,lignes_traitees,lignes_rejetees,statut,message`
- [ ] Consigner les statuts `ok`, `skip` et `error`, avec les volumes et un message exploitable. Configurer une alerte Slack en cas d’échec, avec le nom du pipeline et l’étape en cause.

**Validation**

- [ ] Exécuter le DAG sur les deux lots en recette et retrouver les écritures `ok` et le `skip` du fichier de ventes au lot 1.
- [ ] Provoquer un échec contrôlé en recette et vérifier l’entrée `error`, le message Slack et l’arrêt des tâches qui dépendent de l’étape en échec.

## 6. Configurer les accès et documenter le RGPD

- [ ] Créer les rôles PostgreSQL `engineer` et `analyst` et les attribuer à des utilisateurs nominatifs.
- [ ] Donner à `engineer` les droits de lecture, de création, de modification et de suppression sur les deux bases sans statut de superutilisateur.
- [ ] Donner à `analyst` uniquement le droit de lire l’OLAP et lui retirer tout droit de connexion à l’OLTP. Prévoir les droits de lecture sur les futures tables OLAP.
- [ ] Recenser les données personnelles et leurs copies dans les sources, les bases, les snapshots, les rejets et les sauvegardes. Documenter les accès, la durée de conservation et le traitement d’une demande d’effacement.

**Validation**

- [ ] Tester avec les comptes nominatifs. Un `engineer` peut réaliser les opérations prévues sur les deux bases. Un `analyst` peut lire l’OLAP, ses écritures sont refusées et sa connexion à l’OLTP échoue.

## 7. Automatiser et vérifier les sauvegardes

- [ ] Utiliser `pg_dump` pour une sauvegarde complète de l’OLAP et pour une sauvegarde partielle du schéma choisi, par exemple celui des snapshots.
- [ ] Configurer `.pgpass` pour l’utilisateur qui lance les sauvegardes, avec des permissions restreintes et des mots de passe absents des scripts et commandes.
- [ ] Planifier les deux sauvegardes à des fréquences différentes avec cron. Écrire les fichiers horodatés dans un dossier dédié.

**Validation**

- [ ] Vérifier que les tâches cron produisent les deux types de sauvegardes.
- [ ] Restaurer les deux types de sauvegardes dans des environnements de test adaptés et contrôler les objets et les données restaurés, notamment l’historique.

## 8. Définir et suivre les engagements de service

- [ ] Rédiger avec les mots de l’équipe la différence entre un SLA (engagement de service), un SLO (objectif mesurable) et un SLI (indicateur mesuré).
- [ ] Choisir quelques indicateurs calculables depuis `etl_log.csv` et les bases, par exemple la fraîcheur des données, le taux de réussite, la durée des traitements ou le taux de rejet.
- [ ] Documenter pour chaque indicateur sa source, sa formule, sa fenêtre de mesure et sa cible. Afficher les valeurs mesurées et leurs cibles dans un tableau de bord.

**Validation**

- [ ] Comparer des valeurs affichées avec les données sources et vérifier qu’un écart à une cible est visible.

## 9. Finaliser la documentation et la recette

- [ ] Documenter l’architecture, le schéma en flocon, les commandes de lancement et la procédure de traitement d’un nouveau lot.
- [ ] Documenter les opérations de maintenance, notamment le diagnostic d’un échec, la relance d’un lot et la restauration de l’OLAP.
- [ ] Consigner les résultats de recette des deux lots, de la relance, des contrôles d’accès, de l’alerte Slack et des restaurations.

**Validation**

- [ ] Une autre personne de l’équipe peut suivre la documentation, reproduire la recette et retrouver les traces de chaque contrôle.
