CREATE SCHEMA IF NOT EXISTS staging;

CREATE TABLE IF NOT EXISTS staging.categories (
    categorie_id BIGINT PRIMARY KEY,
    libelle TEXT NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    date_traitement TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.clients (
    client_id BIGINT PRIMARY KEY,
    nom TEXT NOT NULL,
    prenom TEXT NOT NULL,
    email TEXT NOT NULL,
    telephone TEXT,
    adresse TEXT NOT NULL,
    ville TEXT NOT NULL,
    code_postal VARCHAR(5) NOT NULL,
    date_naissance DATE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    date_traitement TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.produits (
    produit_id BIGINT PRIMARY KEY,
    libelle TEXT NOT NULL,
    categorie_id BIGINT NOT NULL,
    prix NUMERIC(12, 2) NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    date_traitement TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.ventes (
    vente_id BIGINT PRIMARY KEY,
    date_vente DATE NOT NULL,
    client_id BIGINT NOT NULL,
    produit_id BIGINT NOT NULL,
    quantite INTEGER NOT NULL,
    montant NUMERIC(14, 2) NOT NULL,
    date_traitement TIMESTAMPTZ NOT NULL
);
