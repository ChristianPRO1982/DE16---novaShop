BEGIN;

CREATE TABLE IF NOT EXISTS public.categories (
    categorie_id BIGINT PRIMARY KEY,
    libelle TEXT NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    date_traitement TIMESTAMPTZ NOT NULL,
    CONSTRAINT categories_libelle_non_vide CHECK (btrim(libelle) <> '')
);

CREATE TABLE IF NOT EXISTS public.clients (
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
    date_traitement TIMESTAMPTZ NOT NULL,
    CONSTRAINT clients_code_postal_format CHECK (code_postal ~ '^[0-9]{5}$')
);

CREATE TABLE IF NOT EXISTS public.produits (
    produit_id BIGINT PRIMARY KEY,
    libelle TEXT NOT NULL,
    categorie_id BIGINT NOT NULL REFERENCES public.categories (categorie_id),
    prix NUMERIC(12, 2) NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    date_traitement TIMESTAMPTZ NOT NULL,
    CONSTRAINT produits_prix_positif CHECK (prix > 0 AND prix <> 'NaN'::numeric)
);

CREATE TABLE IF NOT EXISTS public.ventes (
    vente_id BIGINT PRIMARY KEY,
    date_vente DATE NOT NULL,
    client_id BIGINT NOT NULL REFERENCES public.clients (client_id),
    produit_id BIGINT NOT NULL REFERENCES public.produits (produit_id),
    quantite INTEGER NOT NULL,
    montant NUMERIC(14, 2) NOT NULL,
    date_traitement TIMESTAMPTZ NOT NULL,
    CONSTRAINT ventes_quantite_positive CHECK (quantite > 0)
);

COMMIT;
