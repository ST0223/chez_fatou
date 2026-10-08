"""Migration « version 3 » : livreurs, zone et livreur des commandes, avis des clients.
Le script peut être relancé sans risque : il n'ajoute que ce qui manque et n'efface rien."""
import os
from db import connecter
from donnees_depart import LIVREURS

connexion = connecter()
curseur = connexion.cursor()

# ----- 1. La table des livreurs -----
curseur.execute("""
    CREATE TABLE IF NOT EXISTS livreurs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(100) NOT NULL,
        telephone VARCHAR(20) NOT NULL,
        vehicule VARCHAR(40) NOT NULL,
        zones VARCHAR(255) NOT NULL,
        position VARCHAR(60) NOT NULL,
        disponible BOOLEAN NOT NULL DEFAULT TRUE
    )
""")
curseur.execute("SELECT COUNT(*) FROM livreurs")
if curseur.fetchone()[0] == 0:
    curseur.executemany(
        "INSERT INTO livreurs (nom, telephone, vehicule, zones, position, disponible) VALUES (%s, %s, %s, %s, %s, %s)",
        LIVREURS,
    )
    print("Table « livreurs » : créée avec 5 livreurs")
else:
    print("Table « livreurs » : déjà remplie")

# ----- 2. La zone et le livreur de chaque commande -----
curseur.execute(
    "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'commandes'",
    (os.getenv("DB_NAME"),),
)
existantes = {ligne[0] for ligne in curseur.fetchall()}
if "zone" not in existantes:
    curseur.execute("ALTER TABLE commandes ADD COLUMN zone VARCHAR(60)")
    print("Colonne commandes.zone : ajoutée")
if "livreur_id" not in existantes:
    curseur.execute("ALTER TABLE commandes ADD COLUMN livreur_id INT")
    curseur.execute(
        "ALTER TABLE commandes ADD FOREIGN KEY (livreur_id) REFERENCES livreurs(id) ON DELETE SET NULL"
    )
    print("Colonne commandes.livreur_id : ajoutée")

# ----- 3. Les avis des clients -----
curseur.execute("""
    CREATE TABLE IF NOT EXISTS avis (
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
print("Table « avis » : prête")

connexion.commit()
connexion.close()
print("Migration terminée.")
