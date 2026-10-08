"""Migration « version 5 » : mode de paiement des commandes (espèces, Orange Money, Wave) et paiement reçu ou non.
Le script peut être relancé sans risque : il n'ajoute que ce qui manque et n'efface rien."""
import os
from db import connecter

connexion = connecter()
curseur = connexion.cursor()

curseur.execute(
    "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'commandes'",
    (os.getenv("DB_NAME"),),
)
existantes = {ligne[0] for ligne in curseur.fetchall()}

if "paiement" not in existantes:
    # Les anciennes commandes sont considérées comme payées en espèces
    curseur.execute(
        "ALTER TABLE commandes ADD COLUMN paiement ENUM('especes', 'orange_money', 'wave') NOT NULL DEFAULT 'especes'"
    )
    print("Colonne commandes.paiement : ajoutée")
if "payee" not in existantes:
    curseur.execute("ALTER TABLE commandes ADD COLUMN payee BOOLEAN NOT NULL DEFAULT FALSE")
    # Une commande déjà livrée ou remise a forcément été réglée
    curseur.execute("UPDATE commandes SET payee = TRUE WHERE statut = 'livree'")
    print("Colonne commandes.payee : ajoutée")

connexion.commit()
connexion.close()
print("Migration terminée.")
