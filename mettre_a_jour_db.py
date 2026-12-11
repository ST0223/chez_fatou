"""Met à jour une base EXISTANTE (Neon) sans rien effacer : nouvelles colonnes, nouvelles tables,
boissons et desserts de départ. On peut le relancer sans risque : ce qui existe déjà est laissé tel quel.

    python mettre_a_jour_db.py
"""
from db import connecter
from donnees_depart import BOISSONS_ET_DESSERTS

ETAPES = [
    # La carte : catégories, « épuisé aujourd'hui », plat du jour
    "ALTER TABLE plats ADD COLUMN IF NOT EXISTS categorie VARCHAR(20) NOT NULL DEFAULT 'plat'",
    "ALTER TABLE plats ADD COLUMN IF NOT EXISTS disponible BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE plats ADD COLUMN IF NOT EXISTS plat_du_jour BOOLEAN NOT NULL DEFAULT FALSE",
    # Les commandes : frais de livraison (le total les comprend)
    "ALTER TABLE commandes ADD COLUMN IF NOT EXISTS frais_livraison INT NOT NULL DEFAULT 0",
    # Les livreurs : lien secret de leur page « mes courses » (un jeton différent par livreur)
    "ALTER TABLE livreurs ADD COLUMN IF NOT EXISTS jeton CHAR(32) NOT NULL DEFAULT md5(random()::text)",
    "CREATE UNIQUE INDEX IF NOT EXISTS livreurs_jeton_unique ON livreurs (jeton)",
    # Les livreurs : position en direct pendant une course (envoyée par leur téléphone)
    "ALTER TABLE livreurs ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION",
    "ALTER TABLE livreurs ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION",
    "ALTER TABLE livreurs ADD COLUMN IF NOT EXISTS position_maj TIMESTAMP",
    # Les avis : commande vérifiée et réponse du restaurant
    "ALTER TABLE avis ADD COLUMN IF NOT EXISTS commande_id INT REFERENCES commandes(id) ON DELETE SET NULL",
    "ALTER TABLE avis ADD COLUMN IF NOT EXISTS reponse VARCHAR(500)",
    "ALTER TABLE avis ADD COLUMN IF NOT EXISTS date_reponse TIMESTAMP",
    # Les réglages (pause des commandes...)
    "CREATE TABLE IF NOT EXISTS reglages (cle VARCHAR(50) PRIMARY KEY, valeur VARCHAR(255) NOT NULL)",
]

connexion = connecter()
curseur = connexion.cursor()
for etape in ETAPES:
    curseur.execute(etape)

# La contrainte sur les catégories (ajoutée une seule fois)
curseur.execute("SELECT 1 FROM pg_constraint WHERE conname = 'plats_categorie_check'")
if curseur.fetchone() is None:
    curseur.execute("ALTER TABLE plats ADD CONSTRAINT plats_categorie_check "
                    "CHECK (categorie IN ('plat', 'boisson', 'dessert'))")

# Boissons et desserts : ajoutés seulement s'ils ne sont pas déjà sur la carte
ajoutes = 0
for nom, prix, description, image, note, remise, categorie in BOISSONS_ET_DESSERTS:
    curseur.execute("SELECT 1 FROM plats WHERE nom = %s", (nom,))
    if curseur.fetchone() is None:
        curseur.execute(
            "INSERT INTO plats (nom, prix, description, image, note, remise, categorie) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (nom, prix, description, image, note, remise, categorie),
        )
        ajoutes += 1

connexion.commit()
connexion.close()
print(f"Base à jour ({ajoutes} boisson(s)/dessert(s) ajouté(s)).")
