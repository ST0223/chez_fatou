"""Migration « version 4 » : un jeton secret par commande, pour l'adresse de sa facture.
Le script peut être relancé sans risque : il n'ajoute que ce qui manque et n'efface rien."""
import os
import secrets
from db import connecter

connexion = connecter()
curseur = connexion.cursor()

curseur.execute(
    "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'commandes'",
    (os.getenv("DB_NAME"),),
)
if "jeton_facture" not in {ligne[0] for ligne in curseur.fetchall()}:
    curseur.execute("ALTER TABLE commandes ADD COLUMN jeton_facture CHAR(32) UNIQUE")
    print("Colonne commandes.jeton_facture : ajoutée")

# Les commandes déjà passées reçoivent aussi leur jeton
curseur.execute("SELECT id FROM commandes WHERE jeton_facture IS NULL")
anciennes = [ligne[0] for ligne in curseur.fetchall()]
for id_commande in anciennes:
    curseur.execute("UPDATE commandes SET jeton_facture = %s WHERE id = %s", (secrets.token_hex(16), id_commande))
print(f"{len(anciennes)} commande(s) existante(s) ont reçu leur jeton de facture")

connexion.commit()
connexion.close()
print("Migration terminée.")
