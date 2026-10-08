import os
import mysql.connector
from db import connecter
from donnees_depart import LIVREURS

# ATTENTION : ce script remet à zéro les plats, les livreurs, les commandes, les réservations ET les avis.
# Le compte de gestion (table utilisateurs) est conservé.

connexion = connecter(avec_base=False)
curseur = connexion.cursor()

nom_base = os.getenv("DB_NAME")
try:
    curseur.execute(f"CREATE DATABASE IF NOT EXISTS `{nom_base}` CHARACTER SET utf8mb4")
except mysql.connector.Error:
    # Chez un hébergeur, la base est créée depuis son site : on n'a pas le droit de le faire ici
    print(f"(Base « {nom_base} » non créée par le script : on utilise celle de l'hébergeur.)")
curseur.execute(f"USE `{nom_base}`")

# On supprime d'abord les tables qui pointent vers les autres
curseur.execute("DROP TABLE IF EXISTS avis")
curseur.execute("DROP TABLE IF EXISTS reservations")
curseur.execute("DROP TABLE IF EXISTS lignes_commande")
curseur.execute("DROP TABLE IF EXISTS commandes")
curseur.execute("DROP TABLE IF EXISTS livreurs")
curseur.execute("DROP TABLE IF EXISTS plats")

curseur.execute("""
    CREATE TABLE plats (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(100) NOT NULL,
        prix INT NOT NULL,
        description VARCHAR(255) NOT NULL DEFAULT '',
        image VARCHAR(255),
        note DECIMAL(2,1) NOT NULL DEFAULT 4.0,
        remise INT NOT NULL DEFAULT 0
    )
""")

curseur.execute("""
    CREATE TABLE livreurs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        vehicule VARCHAR(40) NOT NULL,
        zones VARCHAR(255) NOT NULL,
        position VARCHAR(60) NOT NULL,
        disponible BOOLEAN NOT NULL DEFAULT TRUE
    )
""")

curseur.execute("""
    CREATE TABLE commandes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom_client VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        mode ENUM('emporter', 'livraison') NOT NULL,
        zone VARCHAR(60),
        adresse VARCHAR(255),
        total INT NOT NULL,
        statut ENUM('nouvelle', 'en_preparation', 'prete', 'livree') NOT NULL DEFAULT 'nouvelle',
        paiement ENUM('a_determiner', 'especes', 'orange_money', 'wave') NOT NULL DEFAULT 'a_determiner',
        payee BOOLEAN NOT NULL DEFAULT FALSE,
        livreur_id INT,
        jeton_facture CHAR(32) UNIQUE,
        date_commande DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (livreur_id) REFERENCES livreurs(id) ON DELETE SET NULL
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
    CREATE TABLE reservations (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom_client VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        date_reservation DATE NOT NULL,
        heure TIME NOT NULL,
        personnes INT NOT NULL,
        message VARCHAR(255),
        statut ENUM('en_attente', 'confirmee', 'annulee') NOT NULL DEFAULT 'en_attente',
        date_creation DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_creneau (date_reservation, heure)
    )
""")

curseur.execute("""
    CREATE TABLE avis (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom_client VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        zone VARCHAR(60),
        plat_id INT,
        nom_plat VARCHAR(100) NOT NULL,
        note_plat TINYINT NOT NULL,
        note_livraison TINYINT,
        commentaire VARCHAR(500) NOT NULL DEFAULT '',
        publie BOOLEAN NOT NULL DEFAULT FALSE,
        date_avis DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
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
    "INSERT INTO plats (nom, prix, description, image, note, remise) VALUES (%s, %s, %s, %s, %s, %s)",
    [
        ("Thiéboudienne", 2500,
         "Le plat national : riz rouge parfumé, poisson farci au persil, légumes fondants et sauce tomate.",
         "images/plats/thieboudienne.jpg", 4.9, 0),
        ("Yassa poulet", 2000,
         "Poulet mariné au citron et à la moutarde, confit d'oignons, olives et piment doux.",
         "images/plats/yassa-poulet.jpg", 4.7, 10),
        ("Mafé", 2000,
         "Viande mijotée dans une sauce onctueuse à la pâte d'arachide, servie avec du riz blanc.",
         "images/plats/mafe.jpg", 4.6, 0),
        ("Thiou boulettes", 1500,
         "Boulettes de poisson dans une sauce tomate aux légumes, servies avec du riz.",
         "images/plats/thiou-boulettes.jpg", 4.4, 20),
    ],
)

curseur.executemany(
    "INSERT INTO livreurs (nom, telephone, vehicule, zones, position, disponible) VALUES (%s, %s, %s, %s, %s, %s)",
    LIVREURS,
)

connexion.commit()
connexion.close()
print("Garde-manger rempli.")
