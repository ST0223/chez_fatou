from db import connecter
from donnees_depart import LIVREURS, PLATS, BOISSONS_ET_DESSERTS

# ATTENTION : ce script remet à zéro les plats, les photos, les livreurs, les commandes, les réservations ET les avis.
# Le compte de gestion (table utilisateurs) est conservé.
# La base elle-même est créée depuis le site de Neon : ce script ne fait que créer les tables.

connexion = connecter()
curseur = connexion.cursor()

# On supprime d'abord les tables qui pointent vers les autres
curseur.execute("DROP TABLE IF EXISTS reglages")
curseur.execute("DROP TABLE IF EXISTS avis")
curseur.execute("DROP TABLE IF EXISTS reservations")
curseur.execute("DROP TABLE IF EXISTS lignes_commande")
curseur.execute("DROP TABLE IF EXISTS commandes")
curseur.execute("DROP TABLE IF EXISTS livreurs")
curseur.execute("DROP TABLE IF EXISTS plats")
curseur.execute("DROP TABLE IF EXISTS photos")

# Les photos de plats envoyées depuis l'espace de gestion sont rangées DANS la base :
# en ligne (Vercel), le serveur ne garde pas les fichiers qu'on lui envoie.
curseur.execute("""
    CREATE TABLE photos (
        id SERIAL PRIMARY KEY,
        type_mime VARCHAR(20) NOT NULL,
        donnees BYTEA NOT NULL
    )
""")
# Numéros de départ au hasard : après une remise à zéro, une nouvelle photo ne reprend pas l'adresse
# d'une ancienne, que les téléphones auraient gardée en mémoire
curseur.execute("SELECT setval('photos_id_seq', 1000 + floor(random() * 1000000)::int)")

curseur.execute("""
    CREATE TABLE plats (
        id SERIAL PRIMARY KEY,
        nom VARCHAR(100) NOT NULL,
        prix INT NOT NULL,
        description VARCHAR(255) NOT NULL DEFAULT '',
        image VARCHAR(255),
        note DECIMAL(2,1) NOT NULL DEFAULT 4.0,
        remise INT NOT NULL DEFAULT 0,
        categorie VARCHAR(20) NOT NULL DEFAULT 'plat' CHECK (categorie IN ('plat', 'boisson', 'dessert')),
        disponible BOOLEAN NOT NULL DEFAULT TRUE,      -- FALSE = « épuisé aujourd'hui »
        plat_du_jour BOOLEAN NOT NULL DEFAULT FALSE    -- un seul à la fois, mis en avant sur le menu
    )
""")

curseur.execute("""
    CREATE TABLE livreurs (
        id SERIAL PRIMARY KEY,
        nom VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        vehicule VARCHAR(40) NOT NULL,
        zones VARCHAR(255) NOT NULL,
        position VARCHAR(60) NOT NULL,
        disponible BOOLEAN NOT NULL DEFAULT TRUE,
        jeton CHAR(32) NOT NULL UNIQUE DEFAULT md5(random()::text),  -- lien secret de sa page « mes courses »
        latitude DOUBLE PRECISION,            -- position en direct, envoyée par son téléphone pendant une course
        longitude DOUBLE PRECISION,
        position_maj TIMESTAMP                -- quand cette position a été reçue
    )
""")

curseur.execute("""
    CREATE TABLE commandes (
        id SERIAL PRIMARY KEY,
        nom_client VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        mode VARCHAR(20) NOT NULL CHECK (mode IN ('emporter', 'livraison')),
        zone VARCHAR(60),
        adresse VARCHAR(255),
        repere VARCHAR(255),                 -- point de repère donné par le client (« près de la station... »)
        latitude DOUBLE PRECISION,           -- position GPS partagée par le téléphone (facultative)
        longitude DOUBLE PRECISION,
        total INT NOT NULL,                  -- plats + frais de livraison : ce que le client paie
        frais_livraison INT NOT NULL DEFAULT 0,
        statut VARCHAR(20) NOT NULL DEFAULT 'nouvelle'
            CHECK (statut IN ('nouvelle', 'en_preparation', 'prete', 'livree')),
        paiement VARCHAR(20) NOT NULL DEFAULT 'a_determiner'
            CHECK (paiement IN ('a_determiner', 'especes', 'orange_money', 'wave')),
        payee BOOLEAN NOT NULL DEFAULT FALSE,
        livreur_id INT,
        jeton_facture CHAR(32) UNIQUE,
        date_commande TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (livreur_id) REFERENCES livreurs(id) ON DELETE SET NULL
    )
""")

curseur.execute("""
    CREATE TABLE lignes_commande (
        id SERIAL PRIMARY KEY,
        commande_id INT NOT NULL,
        plat_id INT,
        nom_plat VARCHAR(100) NOT NULL,
        prix_unitaire INT NOT NULL,
        quantite INT NOT NULL,
        FOREIGN KEY (commande_id) REFERENCES commandes(id) ON DELETE CASCADE,
        FOREIGN KEY (plat_id) REFERENCES plats(id) ON DELETE SET NULL
    )
""")

curseur.execute("""
    CREATE TABLE reservations (
        id SERIAL PRIMARY KEY,
        nom_client VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        date_reservation DATE NOT NULL,
        heure TIME NOT NULL,
        personnes INT NOT NULL,
        message VARCHAR(255),
        statut VARCHAR(20) NOT NULL DEFAULT 'en_attente'
            CHECK (statut IN ('en_attente', 'confirmee', 'annulee')),
        date_creation TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
""")
curseur.execute("CREATE INDEX idx_creneau ON reservations (date_reservation, heure)")

curseur.execute("""
    CREATE TABLE avis (
        id SERIAL PRIMARY KEY,
        nom_client VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        zone VARCHAR(60),
        plat_id INT,
        nom_plat VARCHAR(100) NOT NULL,
        note_plat SMALLINT NOT NULL,
        note_livraison SMALLINT,
        commentaire VARCHAR(500) NOT NULL DEFAULT '',
        publie BOOLEAN NOT NULL DEFAULT FALSE,
        a_la_une BOOLEAN NOT NULL DEFAULT FALSE,    -- affiché sur la page d'accueil (5 au maximum)
        commande_id INT,                            -- avis laissé depuis le suivi d'une commande : « commande vérifiée »
        reponse VARCHAR(500),                       -- la réponse du restaurant, affichée sous l'avis
        date_reponse TIMESTAMP,
        date_avis TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (plat_id) REFERENCES plats(id) ON DELETE SET NULL,
        FOREIGN KEY (commande_id) REFERENCES commandes(id) ON DELETE SET NULL
    )
""")

# Réglages modifiables depuis la gestion (ex. : commandes en pause jusqu'à telle heure)
curseur.execute("""
    CREATE TABLE reglages (
        cle VARCHAR(50) PRIMARY KEY,
        valeur VARCHAR(255) NOT NULL
    )
""")

curseur.execute("""
    CREATE TABLE IF NOT EXISTS utilisateurs (
        id SERIAL PRIMARY KEY,
        identifiant VARCHAR(50) NOT NULL UNIQUE,
        mot_de_passe VARCHAR(255) NOT NULL
    )
""")

curseur.executemany(
    "INSERT INTO plats (nom, prix, description, image, note, remise, categorie) VALUES (%s, %s, %s, %s, %s, %s, %s)",
    PLATS + BOISSONS_ET_DESSERTS,
)

curseur.executemany(
    "INSERT INTO livreurs (nom, telephone, vehicule, zones, position, disponible) VALUES (%s, %s, %s, %s, %s, %s)",
    LIVREURS,
)

connexion.commit()
connexion.close()
print("Garde-manger rempli.")
