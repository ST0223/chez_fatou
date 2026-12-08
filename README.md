# Chez Fatou

*La teranga dans chaque assiette.*

Site web du restaurant (fictif) **Chez Fatou**, cuisine sénégalaise :

- **côté clients** : accueil, menu avec photos, étoiles, promotions et recherche, histoire du restaurant et de la cheffe, commande en ligne, réservation de table, contacts WhatsApp / Facebook / TikTok ;
- **côté gestion** (`/admin`, protégé par mot de passe) : tableau de bord, suivi des commandes et des réservations,
  livraisons (carte de Dakar, 5 livreurs avec zones d'intervention et position connue, attribution des courses),
  avis des clients (notes des plats et des livraisons, modération), gestion des plats (photo, note, promotion).

Réalisé avec **Python**, **Flask**, **PostgreSQL** (Neon), HTML / CSS et un peu de JavaScript.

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

3. Créer la base de données gratuite sur **Neon** (https://neon.tech) : *New Project*, région *Frankfurt*,
   puis bouton **Connect** → copier la *connection string* (elle commence par `postgresql://`).

4. Créer un fichier `.env` à la racine du projet :

   ```
   DATABASE_URL=postgresql://utilisateur:mot_de_passe@ep-xxxx.eu-central-1.aws.neon.tech/neondb?sslmode=require
   SECRET_KEY=une_longue_chaine_aleatoire
   FLASK_DEBUG=1
   ```

   Pour générer une clé secrète : `python -c "import secrets; print(secrets.token_hex(32))"`

5. Créer les tables et les remplir avec les plats et les livreurs (⚠️ remet tout à zéro, sauf le compte de gestion) :

   ```powershell
   python init_db.py
   ```

6. Créer le compte de gestion (identifiant + mot de passe) :

   ```powershell
   python creer_admin.py
   ```

7. Photos des plats : les envoyer depuis l'espace de gestion (elles sont rangées dans la base Neon),
   ou, pour les plats de départ, placer les images dans `public/static/images/plats/`
   (`thieboudienne.jpg`, `yassa-poulet.jpg`, `mafe.jpg`, `thiou-boulettes.jpg`). Elles ne sont pas fournies dans le dépôt.

## Mise en ligne sur Vercel

1. Sur https://vercel.com : *Add New… → Project*, importer le dépôt GitHub `chez_fatou`.
   Vercel reconnaît Flask tout seul (fichier `app.py`) : aucun réglage de build à changer.
2. Avant de cliquer sur *Deploy*, ouvrir **Environment Variables** et ajouter :

   | Nom | Valeur |
   |---|---|
   | `DATABASE_URL` | la connection string de Neon |
   | `SECRET_KEY` | une longue chaîne aléatoire (pas celle de votre `.env` local) |
   | `COOKIE_SECURE` | `1` |

   ⚠️ **Ne pas** mettre `FLASK_DEBUG` en ligne.
3. *Deploy*. Les tables et le compte de gestion se créent depuis votre ordinateur (étapes 5 et 6 ci-dessus),
   avec le `DATABASE_URL` de Neon dans `.env`.

Bon à savoir : sur Vercel, le serveur ne garde aucun fichier envoyé. C'est pour cela que les photos de plats
sont rangées dans la base, et que les fichiers fixes (CSS, JS, logo) sont dans `public/static/`.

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
| `db.py` | la connexion à PostgreSQL (Neon), avec le pilote pg8000 |
| `init_db.py` | création des tables et des plats de départ (⚠️ remet tout à zéro) |
| `donnees_depart.py` | les 5 livreurs de départ |
| `creer_admin.py` | création du compte de gestion |
| `templates/` | les pages clients ; `templates/admin/` les pages de gestion ; `_macros.html` les morceaux réutilisables |
| `public/static/style.css`, `public/static/admin.css` | l'apparence (couleurs dans `:root`) |
| `public/static/site.js` | animations, recherche instantanée, total de commande en direct |
| `public/static/images/logo.svg` | le logo |
| `docs/` | le guide Word du projet |
| `inspiration/` | images d'inspiration (non publiées sur GitHub) |
