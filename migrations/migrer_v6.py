"""Migration « version 6 » : le mode de paiement d'une livraison peut être « à déterminer »
(il est noté par le livreur à l'arrivée). Le script peut être relancé sans risque."""
import os
from db import connecter

connexion = connecter()
curseur = connexion.cursor()

curseur.execute(
    """
    SELECT COLUMN_TYPE FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'commandes' AND COLUMN_NAME = 'paiement'
    """,
    (os.getenv("DB_NAME"),),
)
type_actuel = curseur.fetchone()[0]
if "a_determiner" in type_actuel:
    print("Colonne commandes.paiement : déjà à jour")
else:
    curseur.execute("""
        ALTER TABLE commandes MODIFY COLUMN paiement
        ENUM('a_determiner', 'especes', 'orange_money', 'wave') NOT NULL DEFAULT 'a_determiner'
    """)
    # Les livraisons pas encore payées : c'est le livreur qui notera le mode de paiement
    curseur.execute("UPDATE commandes SET paiement = 'a_determiner' WHERE mode = 'livraison' AND payee = FALSE")
    print("Colonne commandes.paiement : « à déterminer » ajouté")

connexion.commit()
connexion.close()
print("Migration terminée.")
