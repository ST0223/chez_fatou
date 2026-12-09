# Chez Fatou

*La teranga dans chaque assiette.*

Site web du restaurant (fictif) **Chez Fatou**, cuisine sénégalaise. **Version de démonstration** :
adresse, numéros, NINEA et livreurs sont inventés.

En ligne : **https://restaurantflex.vercel.app** (espace de gestion : `/admin`).

- **côté clients** : accueil (histoire, plats signatures, offres, avis choisis, infos pratiques), menu avec photos,
  étoiles, promotions et recherche, commande en ligne avec facture, réservation de table, contacts
  WhatsApp / Facebook / TikTok ;
- **livraison facile à trouver** : le client peut donner un **point de repère** (« près de la station Total,
  portail bleu ») et **partager sa position GPS** ; la zone est alors choisie toute seule ;
- **avis libres** : publiés tout de suite, sans relecture (la gestion peut seulement masquer un avis abusif) ;
- **sur téléphone** : une vraie allure d'application (barre d'onglets en bas, total de commande toujours visible),
  **installable** sur l'écran d'accueil d'Android et d'iPhone (voir plus bas) ;
- **côté gestion** (`/admin`, protégé par mot de passe) : tableau de bord, suivi des commandes et des réservations
  avec **alertes** (son, bandeau, notifications), livraisons (carte de Dakar, 5 livreurs avec zones d'intervention
  et position connue, attribution des courses), avis des clients (statistiques, masquage d'un avis abusif, **jusqu'à 5 avis mis à l'accueil**),
  gestion des plats (photo, note, promotion).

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

7. Photos des plats : les envoyer depuis l'espace de gestion (**Plats → Modifier**). Elles sont rangées dans la base
   Neon, pas dans le dépôt. Sans photo, le plat affiche le logo.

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

## Livraison : repère et position GPS

Dans le formulaire de commande (mode livraison) :
- **Point de repère** (facultatif) : texte libre ; un quartier connu écrit dedans sert aussi à trouver la zone ;
- **Partager ma position** : le téléphone demande l'accord du client, puis envoie sa position.
  La zone la plus proche (à moins de 4 km du centre d'une zone) est choisie toute seule.
  Seules les positions dans la région de Dakar sont gardées (réglage `REGION_LIVRAISON` dans `app.py`).
  Le partage de position ne marche qu'en HTTPS (en ligne) ou sur `127.0.0.1`.

Dans la gestion : le repère s'affiche sur chaque livraison, avec un lien **Itinéraire GPS** (Google Maps).
Sur la carte des livraisons, le point du client est à sa position exacte. Le bouton WhatsApp à côté du livreur
lui envoie un message prêt : client, adresse, repère, itinéraire et montant à encaisser.

## Version téléphone et application

Sur téléphone (écran de moins de 860 px), le site prend l'allure d'une application :
- **barre d'onglets en bas** : Accueil · Menu · **Réserver** (au centre) · Avis · WhatsApp, au-dessus de la barre de geste
  de l'iPhone ; en haut, un bouton pour appeler ;
- **Commander** : le total et le bouton « Valider » restent fixés en bas de l'écran ;
- **menu en liste** (photo à gauche), plats signatures et avis qui défilent au doigt ;
- champs en 16 px (l'iPhone ne zoome plus dans la page pendant la saisie).

**Installer l'application** (gratuit, sans App Store ni Play Store) :
- **Android** (Chrome) : un bandeau « Installer » apparaît après quelques secondes, ou menu ⋮ → *Installer l'application* ;
- **iPhone** (Safari) : bouton *Partager* → *Sur l'écran d'accueil* (le site le rappelle dans un petit bandeau).

L'application s'ouvre en plein écran avec l'icône Chez Fatou, et se met à jour toute seule à chaque mise en ligne.
Sans réseau, elle montre les dernières pages vues, ou une page « Pas de connexion » avec un bouton pour appeler.
Les fichiers : `public/manifest.webmanifest` (nom, couleurs, icônes), `public/sw.js` (le *service worker* :
cache et mode hors ligne ; changer `VERSION` force la mise à jour du cache), `public/static/icons/`.

## Alertes de l'espace de gestion

Quand une page de gestion est ouverte, elle vérifie toutes les 30 secondes s'il y a de nouvelles commandes
ou réservations. Si oui : un son, un bandeau en bas à droite et un compteur dans l'onglet du navigateur, par exemple « (2) Tableau de bord ».
- Le bouton **« Activer les notifications »** (en bas de la barre latérale) affiche aussi une notification
  quand l'onglet est en arrière-plan.
- Le navigateur ne joue un son qu'après un premier clic sur la page : cliquez une fois sur l'admin en arrivant.
- **« OK, vu »** fait disparaître le bandeau. Ouvrir la page Commandes ou Réservations compte aussi comme « vu ».

## Tests

Les tests vérifient tout le site (pages, commande, livraison GPS, facture, réservation, avis, gestion, photos, alertes, application)
sur une base PostgreSQL **de test**, jamais sur Neon.

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

Sur votre ordinateur, un PostgreSQL intégré (`pgserver`) est lancé tout seul.
Sur GitHub, ils tournent à chaque envoi (onglet **Actions** du dépôt), avec une vraie base PostgreSQL.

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
| `public/static/mobile.css` | la version téléphone (barre d'onglets, liste du menu, barre de commande…) |
| `public/manifest.webmanifest`, `public/sw.js`, `public/static/icons/` | l'application installable |
| `public/static/site.js` | animations, recherche instantanée, total de commande en direct, installation de l'app |
| `public/static/images/logo.svg` | le logo |
| `public/static/alertes.js` | les alertes de nouvelles commandes et réservations (admin) |
| `tests/` | les tests automatiques (`conftest.py` prépare la base de test) |
| `.github/workflows/tests.yml` | lance les tests sur GitHub à chaque envoi |
| `vercel.json` | réglage Vercel : le site tourne à Francfort, près de la base Neon |
| `docs/` | le guide Word du projet |
| `inspiration/` | images d'inspiration (non publiées sur GitHub) |
