import os
from db import connecter

connexion = connecter(avec_base=False)
curseur = connexion.cursor()

nom_base = os.getenv("DB_NAME")
curseur.execute(f"CREATE DATABASE IF NOT EXISTS {nom_base} CHARACTER SET utf8mb4")
curseur.execute(f"USE {nom_base}")

curseur.execute("DROP TABLE IF EXISTS plats")
curseur.execute("""
    CREATE TABLE plats (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(100) NOT NULL,
        prix INT NOT NULL
    )
""")

curseur.executemany(
    "INSERT INTO plats (nom, prix) VALUES (%s, %s)",
    [
        ("Thiéboudienne", 2500),
        ("Yassa poulet", 2000),
        ("Mafé", 2000),
        ("Thiou boulettes", 1500),
    ],
)

connexion.commit()
connexion.close()
print("Garde-manger rempli.")