"""Migration « version 2 » : ajoute aux plats une description, une photo, une note et une remise.
Le script peut être relancé sans risque : il n'ajoute que ce qui manque et n'efface rien."""
import os
from db import connecter

NOUVELLES_COLONNES = {
    "description": "VARCHAR(255) NOT NULL DEFAULT ''",
    "image": "VARCHAR(255)",
    "note": "DECIMAL(2,1) NOT NULL DEFAULT 4.0",
    "remise": "INT NOT NULL DEFAULT 0",
}

# Contenu de départ pour les plats connus (seulement s'ils n'ont pas encore de description)
PLATS_CONNUS = {
    "Thiéboudienne": ("Le plat national : riz rouge parfumé, poisson farci au persil, légumes fondants et sauce tomate.",
                      "images/plats/thieboudienne.jpg", 4.9, 0),
    "Yassa poulet": ("Poulet mariné au citron et à la moutarde, confit d'oignons, olives et piment doux.",
                     "images/plats/yassa-poulet.jpg", 4.7, 10),
    "Mafé": ("Viande mijotée dans une sauce onctueuse à la pâte d'arachide, servie avec du riz blanc.",
             "images/plats/mafe.jpg", 4.6, 0),
    "Thiou boulettes": ("Boulettes de poisson dans une sauce tomate aux légumes, servies avec du riz.",
                        "images/plats/thiou-boulettes.jpg", 4.4, 20),
}

connexion = connecter()
curseur = connexion.cursor()

curseur.execute(
    "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'plats'",
    (os.getenv("DB_NAME"),),
)
existantes = {ligne[0] for ligne in curseur.fetchall()}

for colonne, definition in NOUVELLES_COLONNES.items():
    if colonne in existantes:
        print(f"Colonne « {colonne} » : déjà présente")
    else:
        curseur.execute(f"ALTER TABLE plats ADD COLUMN {colonne} {definition}")
        print(f"Colonne « {colonne} » : ajoutée")

for nom, (description, image, note, remise) in PLATS_CONNUS.items():
    curseur.execute(
        """
        UPDATE plats SET description = %s, image = %s, note = %s, remise = %s
        WHERE nom = %s AND description = ''
        """,
        (description, image, note, remise, nom),
    )
    if curseur.rowcount:
        print(f"Plat « {nom} » : description, photo, note et remise ajoutées")

connexion.commit()
connexion.close()
print("Migration terminée.")
