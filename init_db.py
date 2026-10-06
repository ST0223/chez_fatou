import os
from db import connecter

# ATTENTION : ce script remet à zéro les plats ET les commandes.
# Le compte de gestion (table utilisateurs) est conservé.

connexion = connecter(avec_base=False)
curseur = connexion.cursor()

nom_base = os.getenv("DB_NAME")
curseur.execute(f"CREATE DATABASE IF NOT EXISTS {nom_base} CHARACTER SET utf8mb4")
curseur.execute(f"USE {nom_base}")

# On supprime d'abord les tables qui pointent vers les autres
curseur.execute("DROP TABLE IF EXISTS lignes_commande")
curseur.execute("DROP TABLE IF EXISTS commandes")
curseur.execute("DROP TABLE IF EXISTS plats")

curseur.execute("""
    CREATE TABLE plats (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(100) NOT NULL,
        prix INT NOT NULL
    )
""")

curseur.execute("""
    CREATE TABLE commandes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom_client VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        mode ENUM('emporter', 'livraison') NOT NULL,
        adresse VARCHAR(255),
        total INT NOT NULL,
        statut ENUM('nouvelle', 'en_preparation', 'prete', 'livree') NOT NULL DEFAULT 'nouvelle',
        date_commande DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
""")

curseur.execute("""
    CREATE TABLE lignes_commande (
        id INT AUTO_INCREMENT PRIMARY KEY,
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
    CREATE TABLE IF NOT EXISTS utilisateurs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        identifiant VARCHAR(50) NOT NULL UNIQUE,
        mot_de_passe VARCHAR(255) NOT NULL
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
