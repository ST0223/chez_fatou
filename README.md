# Chez Fatou

*La teranga dans chaque assiette.*

Site web du restaurant (fictif) **Chez Fatou**, cuisine sénégalaise :

- **côté clients** : accueil, menu avec photos, étoiles, promotions et recherche, histoire du restaurant et de la cheffe, commande en ligne, réservation de table, contacts WhatsApp / Facebook / TikTok ;
- **côté gestion** (`/admin`, protégé par mot de passe) : tableau de bord, suivi des commandes et des réservations,
  livraisons (carte de Dakar, 5 livreurs avec zones d'intervention et position connue, attribution des courses),
  avis des clients (notes des plats et des livraisons, modération), gestion des plats (photo, note, promotion).

Réalisé avec **Python**, **Flask**, **MySQL**, HTML / CSS et un peu de JavaScript.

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

6. Photos des plats : placer les images dans `static/images/plats/`
   (`thieboudienne.jpg`, `yassa-poulet.jpg`, `mafe.jpg`, `thiou-boulettes.jpg`),
   ou les envoyer depuis l'espace de gestion. Elles ne sont pas fournies dans le dépôt.

**Mise à jour d'une base existante**, sans rien effacer (depuis le dossier du projet, dans l'ordre, une seule fois chacun) :

```powershell
python -m migrations.migrer_v2  # plats : description, photo, note, promotion
python -m migrations.migrer_v3  # livreurs, zone et livreur des commandes, avis
python -m migrations.migrer_v4  # jeton secret des factures
python -m migrations.migrer_v5  # mode de paiement (espèces, Orange Money, Wave) et paiement reçu
python -m migrations.migrer_v6  # en livraison, le mode de paiement est noté par le livreur (« à déterminer »)
```

## Lancement

```powershell
python app.py
```

- Site client : http://127.0.0.1:5000/
- Espace de gestion : http://127.0.0.1:5000/admin

## Organisation

| Fichier | Rôle |
|---|---|
| `app.py` | les pages du site (routes Flask) et les réglages du restaurant (`RESTAURANT`, horaires, créneaux) |
| `db.py` | la connexion à MySQL |
| `init_db.py` | création de la base et des plats de départ (⚠️ remet tout à zéro) |
| `migrations/` (`migrer_v2.py` à `migrer_v6.py`) | mises à jour d'une base existante, sans perte |
| `donnees_depart.py` | les 5 livreurs de départ |
| `creer_admin.py` | création du compte de gestion |
| `templates/` | les pages clients ; `templates/admin/` les pages de gestion ; `_macros.html` les morceaux réutilisables |
| `static/style.css`, `static/admin.css` | l'apparence (couleurs dans `:root`) |
| `static/site.js` | animations, recherche instantanée, total de commande en direct |
| `static/images/logo.svg` | le logo |
| `docs/` | le guide Word du projet |
| `inspiration/` | images d'inspiration (non publiées sur GitHub) |
