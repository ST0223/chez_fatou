# Chez Fatou

Site web du restaurant **Chez Fatou** : affichage du menu à partir d'une base de données.

Réalisé avec **Python**, **Flask** et **MySQL**.

## Installation

1. Créer et activer l'environnement virtuel :

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. Installer les dépendances :

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Créer un fichier `.env` à la racine du projet avec vos identifiants MySQL :

   ```
   DB_HOST=localhost
   DB_PORT=3306
   DB_USER=root
   DB_PASSWORD=votre_mot_de_passe
   DB_NAME=restaurant
   SECRET_KEY=une_longue_chaine_aleatoire
   FLASK_DEBUG=1
   ```

   Pour générer une clé secrète : `python -c "import secrets; print(secrets.token_hex(32))"`

   ⚠️ En ligne : **ne pas** mettre `FLASK_DEBUG=1`, et ajouter `COOKIE_SECURE=1` (site en HTTPS).

4. Créer la base de données et la remplir avec les plats :

   ```powershell
   python init_db.py
   ```

5. Créer le compte de gestion (identifiant + mot de passe) :

   ```powershell
   python creer_admin.py
   ```

## Lancement

```powershell
python app.py
```

Puis ouvrir http://127.0.0.1:5000/menu dans le navigateur.

## Organisation

| Fichier | Rôle |
|---|---|
| `app.py` | les pages du site (routes Flask) |
| `db.py` | la connexion à MySQL |
| `init_db.py` | création de la base et des plats de départ |
| `templates/` | les pages HTML |
