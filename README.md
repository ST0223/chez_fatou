# Chez Fatou

*La teranga dans chaque assiette.*

Site web du restaurant (fictif) **Chez Fatou**, cuisine sénégalaise. **Version de démonstration** :
adresse, numéros, NINEA et livreurs sont inventés.

En ligne : **https://restaurantflex.vercel.app** (espace de gestion : `/admin`).

- **côté clients** : accueil (histoire, plats signatures, offres, avis choisis, infos pratiques), menu avec photos,
  étoiles, promotions et recherche, commande en ligne avec facture, réservation de table, contacts
  WhatsApp / Facebook / TikTok ;
- **une commande sans mauvaise surprise** : badge **ouvert / fermé** et **délai estimé**, carte rangée en
  **plats, boissons et desserts** avec un **plat du jour** et les plats **épuisés aujourd'hui**, **frais de livraison
  par quartier** annoncés dès le menu, **suivi en direct** (reçue → en cuisine → en route → livrée),
  « **Recommander la même chose** » (le téléphone se souvient du client), avis **« Commande vérifiée »**
  et **réponses du restaurant** ;
- **livraison facile à trouver** : le client peut donner un **point de repère** (« près de la station Total,
  portail bleu ») et **partager sa position GPS** ; la zone est alors choisie toute seule ;
- **avis libres** : publiés tout de suite, sans relecture (la gestion peut seulement masquer un avis abusif) ;
- **sur téléphone** : une vraie allure d'application (barre d'onglets en bas, total de commande toujours visible),
  **installable** sur l'écran d'accueil d'Android et d'iPhone (voir plus bas) ;
- **côté gestion** (`/admin`, protégé par mot de passe) : tableau de bord, suivi des commandes et des réservations
  avec **alertes** (son, bandeau, notifications), livraisons (carte de Dakar, 5 livreurs avec zones d'intervention
  et position connue, attribution des courses), avis des clients (statistiques, masquage d'un avis abusif, **jusqu'à 5 avis mis à l'accueil**),
  gestion des plats (photo, note, promotion, rubrique, épuisé, plat du jour), **écran cuisine** pour tablette avec
  **ticket 80 mm**, bouton **Pause**, **WhatsApp au client à chaque étape**, **statistiques** de vente,
  **fiches clients** (historique, repères connus, fidélité) et une **page « mes courses »** pour chaque livreur.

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

7. **Base déjà créée** (mise à jour du site) : `python mettre_a_jour_db.py` ajoute les nouvelles colonnes
   et tables, ainsi que les boissons et desserts de départ, **sans rien effacer**. On peut le relancer sans risque.

8. Photos des plats : les envoyer depuis l'espace de gestion (**Plats → Modifier**). Elles sont rangées dans la base
   Neon, pas dans le dépôt. Sans photo, le plat affiche le logo.
   Pour en ranger plusieurs d'un coup : déposer les fichiers dans `public/static/images/plats/` (dossier non publié),
   les associer aux plats dans `importer_photos.py`, puis lancer `python importer_photos.py` (photos réduites à 900 px).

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

## Commander : ouverture, délais, frais

Les réglages sont en haut de `app.py` :
- **`SERVICES`** et **`JOURS_OUVERTS`** : les heures d'ouverture. Le badge « Ouvert · jusqu'à 15h00 » ou
  « Fermé · ouvre demain à 12h00 » s'affiche sur l'accueil, le menu et la commande. Quand c'est fermé, on peut
  quand même commander : la commande est préparée à l'ouverture (le client en est prévenu).
  L'heure utilisée est celle de Dakar (GMT).
- **`DELAI_EMPORTER`**, **`DELAI_LIVRAISON`** : le délai annoncé quand la cuisine est calme. Il grandit de 5 minutes
  par tranche de 3 commandes en cuisine.
- **`FRAIS_PAR_ZONE`**, **`FRAIS_AUTRE_ZONE`**, **`MINIMUM_LIVRAISON`** (3 000 FCFA de plats),
  **`LIVRAISON_OFFERTE_DES`** (15 000 FCFA) : les frais sont affichés sur le menu, dans la liste des zones et dans
  le récapitulatif, **avant** de valider. Ils figurent sur la confirmation, le suivi, la facture et le ticket.

**Suivi de la commande** : après la commande, le bouton *Suivre ma commande* ouvre `/suivi/<lien secret>`
(le même lien que la facture). La page se met à jour toute seule toutes les 20 secondes. En livraison, elle montre
le livreur et un bouton pour l'appeler ; à la fin, un bouton *Donner mon avis* ouvre le formulaire pré-rempli,
et l'avis porte le badge **Commande vérifiée**. Pendant 3 heures, l'accueil rappelle la commande en cours.

**Le téléphone se souvient du client** (dans le navigateur, rien n'est envoyé ailleurs) : nom, téléphone, adresse
et repère sont pré-remplis, et un bouton *Recommander la même chose* remet la dernière commande dans le panier
(sauf les plats épuisés). Le lien *Ce n'est pas moi* efface ce souvenir.

## Gestion : cuisine, pause, statistiques, clients, livreurs

- **Cuisine** (`/admin/cuisine`) : écran pour tablette, en trois colonnes (Nouvelles · En préparation · Prêtes)
  avec de gros boutons. Il se recharge toutes les 30 secondes. Une commande en attente depuis plus de 30 minutes passe en rouge.
  Chaque commande a un bouton **ticket** (impression sur papier de caisse de 80 mm) et un bouton **WhatsApp**.
  En bas, un clic suffit pour marquer un plat **épuisé** ou le remettre en vente.
- **Pause** (cuisine ou tableau de bord) : les commandes en ligne sont fermées pendant 30 minutes (`DUREE_PAUSE`).
  Les clients voient le message sur le site, et le bouton *Reprendre* rouvre les commandes plus tôt.
- **WhatsApp au client** : sur chaque commande, *Prévenir* ouvre WhatsApp avec un message prêt selon l'étape
  (reçue, en cuisine, en route avec le livreur, prête, puis merci avec lien vers l'avis).
- **Plats** : rubrique (plat, boisson, dessert), **Épuisé / Remettre**, et la flamme pour choisir le **plat du jour**
  (un seul à la fois, mis en avant en haut du menu).
- **Avis** : *Répondre publiquement*. La réponse s'affiche sous l'avis, sur le site ; il suffit de vider le texte pour la retirer.
- **Statistiques** (`/admin/statistiques`, sur 7, 30 ou 90 jours) : chiffre d'affaires par jour et par semaine,
  panier moyen, plats les plus vendus, heures de pointe, livraisons par quartier. Passez la souris sur une colonne
  pour voir son chiffre ; *Voir le tableau* donne le détail jour par jour.
- **Clients** (`/admin/clients`) : un client correspond à un numéro de téléphone. Sa fiche montre ses commandes, ses plats préférés,
  ses **adresses et repères connus** (avec l'itinéraire), ses avis, et sa **fidélité** : Nouveau, Habitué (2 commandes et plus) ou
  Fidèle (5 et plus), avec un plat offert toutes les 10 commandes (`COMMANDES_POUR_CADEAU`).
- **Page des livreurs** : dans *Livraisons*, chaque livreur a *Sa page de courses* et *Lui envoyer le lien*
  (WhatsApp). Sur son téléphone, sans mot de passe (le lien est secret), il voit ses courses avec le client,
  l'adresse, le repère, les boutons **Itinéraire** et **Appeler**, puis *J'ai la commande, je pars*
  (le client voit « En route ») et **Livrée et encaissée**, où il note le mode de paiement. Il voit aussi
  combien d'espèces il doit rendre.
- **Livreur en direct (GPS)** : dès qu'une de ses courses est « en route », sa page demande la localisation et
  envoie sa position toutes les 20 s (seulement pendant une course en route). Le client voit sur sa page de suivi
  une **carte** avec le livreur qui avance et la distance jusqu'à chez lui ; la carte des *Livraisons* le montre
  aussi, marqué *GPS en direct*. Sans nouvelle depuis 5 minutes (`POSITION_FRAICHE`), la position n'est plus
  affichée. Le téléphone doit garder la page ouverte (écran allumé) : un navigateur n'envoie rien en veille.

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

Les tests vérifient tout le site (pages, commande, frais, ouverture et pause, suivi, livraison GPS, facture, réservation,
avis vérifiés, gestion, cuisine, statistiques, clients, page des livreurs, photos, alertes, application)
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
| `mettre_a_jour_db.py` | mise à jour d'une base existante, sans rien effacer |
| `importer_photos.py` | range les photos de `images/plats/` dans la base et les attache aux plats |
| `donnees_depart.py` | les plats, boissons, desserts et les 5 livreurs de départ |
| `creer_admin.py` | création du compte de gestion |
| `templates/` | les pages clients (dont `suivi.html`, et `livreur.html` pour les livreurs) ; `templates/admin/` les pages de gestion (dont `cuisine.html`, `ticket.html`, `statistiques.html`, `clients.html`) ; `_macros.html` les morceaux réutilisables |
| `public/static/style.css`, `public/static/admin.css` | l'apparence (couleurs dans `:root`) |
| `public/static/mobile.css` | la version téléphone (barre d'onglets, liste du menu, barre de commande…) |
| `public/manifest.webmanifest`, `public/sw.js`, `public/static/icons/` | l'application installable |
| `public/static/site.js` | animations, recherche instantanée, total et frais en direct, « Recommander », suivi en direct, installation de l'app |
| `public/static/images/logo.svg` | le logo |
| `public/static/alertes.js` | les alertes de nouvelles commandes et réservations (admin) |
| `tests/` | les tests automatiques (`conftest.py` prépare la base de test) |
| `.github/workflows/tests.yml` | lance les tests sur GitHub à chaque envoi |
| `vercel.json` | réglage Vercel : le site tourne à Francfort, près de la base Neon |
| `docs/` | le guide Word du projet |
| `inspiration/` | images d'inspiration (non publiées sur GitHub) |
