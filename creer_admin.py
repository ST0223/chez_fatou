import getpass
from werkzeug.security import generate_password_hash
from db import connecter

print("=== Création d'un compte de gestion ===")
identifiant = input("Identifiant : ").strip()
mot_de_passe = getpass.getpass("Mot de passe (rien ne s'affiche quand vous tapez, c'est normal) : ")
confirmation = getpass.getpass("Confirmez le mot de passe : ")

if not identifiant:
    print("Erreur : l'identifiant est obligatoire.")
elif len(mot_de_passe) < 8:
    print(f"Erreur : le mot de passe doit faire au moins 8 caractères (reçus : {len(mot_de_passe)}).")
elif mot_de_passe != confirmation:
    print("Erreur : les deux mots de passe ne correspondent pas.")
else:
    connexion = connecter()
    curseur = connexion.cursor()

    curseur.execute("""
        CREATE TABLE IF NOT EXISTS utilisateurs (
            id SERIAL PRIMARY KEY,
            identifiant VARCHAR(50) NOT NULL UNIQUE,
            mot_de_passe VARCHAR(255) NOT NULL
        )
    """)

    curseur.execute(
        """
        INSERT INTO utilisateurs (identifiant, mot_de_passe) VALUES (%s, %s)
        ON CONFLICT (identifiant) DO UPDATE SET mot_de_passe = EXCLUDED.mot_de_passe
        """,
        (identifiant, generate_password_hash(mot_de_passe)),
    )

    connexion.commit()
    connexion.close()
    print(f"Compte « {identifiant} » enregistré.")
