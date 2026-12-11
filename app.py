import os
import math
import re
import secrets
import unicodedata
from urllib.parse import quote
from datetime import date, datetime, time, timedelta, timezone
from functools import wraps
from flask import Flask, Response, jsonify, send_from_directory, render_template, request, redirect, url_for, flash, abort, session
from flask_wtf.csrf import CSRFProtect, CSRFError
from werkzeug.security import check_password_hash
from db import connecter, fermer_connexion_partagee

# Les fichiers statiques sont dans public/static : Vercel les sert directement à l'adresse /static/...
app = Flask(__name__, static_folder="public/static")
# Une seule connexion à la base par page, fermée à la fin de la page
app.teardown_appcontext(fermer_connexion_partagee)

app.secret_key = os.getenv("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("SECRET_KEY est absente du fichier .env : le site ne peut pas démarrer sans elle.")

# Cookie de session : invisible pour JavaScript, pas envoyé par les autres sites,
# et uniquement en HTTPS quand COOKIE_SECURE=1 (en ligne)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE") == "1"

# Taille maximale d'un envoi (photos de plats) : 3 Mo
app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024

# Protection CSRF : chaque formulaire POST doit contenir un jeton secret
csrf = CSRFProtect(app)

# Limite d'essais de connexion : 5 échecs max par identifiant sur 15 minutes
MAX_ECHECS_CONNEXION = 5
DUREE_BLOCAGE = timedelta(minutes=15)
echecs_connexion = {}   # identifiant → liste des dates des échecs récents

# ===== Le restaurant (textes et coordonnées : À REMPLACER par les vraies) =====

RESTAURANT = {
    "nom": "Chez Fatou",
    "slogan": "La teranga dans chaque assiette",
    "adresse": "12 rue des Baobabs, Plateau, Dakar",
    "telephone": "+221 33 000 00 00",
    "telephone_lien": "+221330000000",
    "whatsapp": "221770000000",                       # numéro au format international, sans + ni espaces
    "facebook": "https://www.facebook.com/",
    "tiktok": "https://www.tiktok.com/",
    # Une ligne par groupe de jours, avec ses services (midi, soir...) ; liste vide = fermé
    "horaires": [
        ("Mardi – Dimanche", ["12h00 – 15h00", "19h00 – 23h00"]),
        ("Lundi", []),
    ],
    # Numéros marchands où les clients envoient leur paiement (À REMPLACER par les vrais)
    "numero_orange_money": "+221 77 000 00 00",
    "numero_wave": "+221 77 000 00 00",
    # Mentions légales des factures : à demander au comptable et à remplacer
    "ninea": "000000000",
    "rccm": "SN-DKR-0000-X-00000",
}

# Position du restaurant sur la carte (latitude, longitude)
POSITION_RESTAURANT = (14.6680, -17.4370)
# Positions GPS acceptées pour une livraison : la région de Dakar (au-delà, on garde l'adresse et le repère seuls)
REGION_LIVRAISON = {"lat": (14.55, 14.95), "lng": (-17.60, -17.10)}
# Position d'un livreur en direct : son téléphone l'envoie toutes les 20 s pendant une course ;
# au-delà de 5 minutes sans nouvelle, on ne l'affiche plus (téléphone en veille, plus de réseau...)
POSITION_FRAICHE = timedelta(minutes=5)

# Les zones de livraison : nom → (latitude, longitude) approximatives, pour la carte
ZONES = {
    "Plateau": (14.6680, -17.4370),
    "Médina": (14.6830, -17.4470),
    "Fann – Point E": (14.6930, -17.4650),
    "Mermoz": (14.7080, -17.4750),
    "Ouakam": (14.7240, -17.4920),
    "Almadies": (14.7440, -17.5150),
    "Sicap Liberté": (14.7170, -17.4600),
    "HLM": (14.7090, -17.4440),
    "Grand Yoff": (14.7340, -17.4520),
    "Parcelles Assainies": (14.7620, -17.4420),
    "Yoff": (14.7570, -17.4790),
    "Pikine": (14.7560, -17.3910),
    "Guédiawaye": (14.7760, -17.3950),
}

# La zone attribuée quand l'adresse ne contient aucun quartier connu
AUTRE_ZONE = "Autre zone"

# Les mots qui permettent de reconnaître chaque zone dans une adresse (sans accents ni majuscules).
# Quelques quartiers voisins sont rattachés à la zone la plus proche (approximation à ajuster).
MOTS_DES_ZONES = {
    "Plateau": ["plateau", "sandaga", "kermel", "independance"],
    "Médina": ["medina", "gueule tapee", "fass", "colobane"],
    "Fann – Point E": ["fann", "point e", "amitie"],
    "Mermoz": ["mermoz", "sacre coeur"],
    "Ouakam": ["ouakam"],
    "Almadies": ["almadies", "ngor", "virage"],
    "Sicap Liberté": ["sicap", "liberte", "dieuppeul"],
    "HLM": ["hlm"],
    "Grand Yoff": ["grand yoff", "patte d oie"],
    "Parcelles Assainies": ["parcelles", "unite"],
    "Yoff": ["yoff"],
    "Pikine": ["pikine", "thiaroye"],
    "Guédiawaye": ["guediawaye", "golf sud"],
}

# Frais de livraison par zone (FCFA), selon la distance au restaurant.
# Affichés dès le menu et avant la validation : pas de mauvaise surprise au moment de payer.
FRAIS_PAR_ZONE = {
    "Plateau": 500, "Médina": 500,
    "Fann – Point E": 1000, "Mermoz": 1000, "Sicap Liberté": 1000, "HLM": 1000,
    "Ouakam": 1500, "Grand Yoff": 1500,
    "Almadies": 2000, "Parcelles Assainies": 2000, "Yoff": 2000, "Pikine": 2000, "Guédiawaye": 2000,
}
FRAIS_AUTRE_ZONE = 2000
MINIMUM_LIVRAISON = 3000          # montant minimum des plats pour être livré
LIVRAISON_OFFERTE_DES = 15000     # à partir de ce montant de plats, la livraison est offerte

# Les services (le restaurant est ouvert ces heures-là, les jours de JOURS_OUVERTS).
# En dehors, une commande reste possible : elle est préparée dès l'ouverture.
SERVICES = [(time(12, 0), time(15, 0)), (time(19, 0), time(23, 0))]
DELAI_EMPORTER, DELAI_LIVRAISON = 25, 45      # minutes quand la cuisine est calme
DUREE_PAUSE = timedelta(minutes=30)           # bouton « Pause » de la cuisine

# Les rubriques de la carte (valeur en base → titre affiché), dans l'ordre du menu
CATEGORIES = {"plat": "Plats", "boisson": "Boissons", "dessert": "Desserts"}

# Le suivi vu par le client : les étapes de sa commande
ETAPES_SUIVI = {
    "emporter": [("nouvelle", "Reçue"), ("en_preparation", "En cuisine"), ("prete", "Prête à retirer"), ("livree", "Remise")],
    "livraison": [("nouvelle", "Reçue"), ("en_preparation", "En cuisine"), ("prete", "En route"), ("livree", "Livrée")],
}

# Fidélité : un plat offert toutes les 10 commandes (affiché dans la fiche client)
COMMANDES_POUR_CADEAU = 10

# Les statuts possibles d'une commande, dans l'ordre (valeur en base → texte affiché)
STATUTS = {
    "nouvelle": "Nouvelle",
    "en_preparation": "En préparation",
    "prete": "Prête",
    "livree": "Livrée / remise",
}

# Les modes de paiement proposés (valeur en base → texte affiché)
MODES_PAIEMENT = {
    "especes": "Espèces",
    "orange_money": "Orange Money",
    "wave": "Wave",
}
# En livraison, c'est le livreur qui note le mode de paiement à l'arrivée : en attendant, « à déterminer »
A_DETERMINER = "a_determiner"
LIBELLES_PAIEMENT = {A_DETERMINER: "À déterminer à la livraison", **MODES_PAIEMENT}

# Le bouton « étape suivante » de chaque statut de commande
ETAPE_SUIVANTE = {
    "nouvelle": ("en_preparation", "Lancer la préparation"),
    "en_preparation": ("prete", "Marquer prête"),
    "prete": ("livree", "Marquer remise"),
}

# Les onglets de la page Commandes (nom dans l'adresse → condition SQL)
VUES = {
    "en_cours": "c.statut <> 'livree'",
    "livrees": "c.statut = 'livree'",
    "toutes": "1 = 1",
    "a_livrer": "c.mode = 'livraison' AND c.statut <> 'livree'",   # utilisée par la page Livraisons
}

# Nombre maximum d'avis affichés sur la page d'accueil
MAX_AVIS_ACCUEIL = 5

# Les onglets de la page Avis
VUES_AVIS = {
    "a_moderer": "publie = FALSE",
    "publies": "publie = TRUE",
    "a_la_une": "a_la_une = TRUE",
    "tous": "1 = 1",
}

# ===== Réglages des réservations (modifiables) =====

# Jours d'ouverture : 0 = lundi, 1 = mardi, ... 6 = dimanche
JOURS_OUVERTS = {1, 2, 3, 4, 5, 6}
# Heures d'arrivée proposées aux clients
CRENEAUX = [
    "12:00", "12:30", "13:00", "13:30", "14:00", "14:30",
    "19:00", "19:30", "20:00", "20:30", "21:00", "21:30", "22:00",
]
# Texte affiché aux clients : à mettre à jour si vous changez les réglages ci-dessus
TEXTE_HORAIRES = "du mardi au dimanche, arrivées de 12h à 14h30 et de 19h à 22h"
CAPACITE_PAR_CRENEAU = 30      # nombre de couverts par créneau
MAX_PERSONNES = 10             # au-delà, le client doit appeler
JOURS_A_L_AVANCE = 30          # on ne réserve pas plus loin que ça

STATUTS_RESERVATION = {
    "en_attente": "En attente",
    "confirmee": "Confirmée",
    "annulee": "Annulée",
}

# Onglets de la page Réservations : nom → (condition SQL, ordre de tri)
VUES_RESERVATIONS = {
    "a_venir": ("date_reservation >= CURRENT_DATE AND statut <> 'annulee'", "date_reservation, heure"),
    "passees": ("date_reservation < CURRENT_DATE AND statut <> 'annulee'", "date_reservation DESC, heure DESC"),
    "annulees": ("statut = 'annulee'", "date_reservation DESC, heure DESC"),
}

NOMS_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# ===== Réglages des plats =====

REMISE_MAX = 70                                   # promotion maximale, en %
NOTE_MIN, NOTE_MAX = 3.0, 5.0                     # les étoiles vont de 3 à 5
PREFIXE_PHOTO = "photo:"                          # image d'un plat rangée dans la base
# Les photos sont gardées « pour toujours » par les navigateurs : changer ce numéro force leur rechargement
VERSION_PHOTOS = 2
# Formats d'image acceptés : extension → premiers octets du fichier (sa « signature »)
FORMATS_IMAGE = {
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "webp": [b"RIFF"],
}

# ===== Filtres et variables communes aux modèles HTML =====

@app.template_filter("date_fr")
def date_fr(valeur):
    return f"{NOMS_JOURS[valeur.weekday()]} {valeur.strftime('%d/%m/%Y')}"

@app.template_filter("heure")
def format_heure(valeur):
    # La base renvoie les heures sous forme d'objet time, les réglages sous forme de texte "20:00"
    if isinstance(valeur, time):
        return f"{valeur.hour}h{valeur.minute:02d}"
    heures, minutes = valeur.split(":")
    return f"{int(heures)}h{minutes}"

@app.template_filter("fcfa")
def format_fcfa(valeur):
    # 12500 → « 12 500 FCFA » (espace insécable : le montant ne se coupe jamais en fin de ligne)
    return f"{int(valeur):,}".replace(",", " ") + " FCFA"

@app.template_filter("numero_facture")
def numero_facture(commande):
    # Commande n°7 passée en 2026 → « F2026-00007 »
    return f"F{commande['date_commande'].year}-{commande['id']:05d}"

@app.template_filter("numero_whatsapp")
def numero_whatsapp(telephone):
    """« 77 123 45 67 » → « 221771234567 » : le format attendu par les liens wa.me."""
    chiffres = "".join(caractere for caractere in telephone if caractere.isdigit())
    if chiffres.startswith("00"):
        chiffres = chiffres[2:]
    if len(chiffres) == 9:          # numéro sénégalais sans indicatif
        chiffres = "221" + chiffres
    return chiffres

@app.template_filter("lien_whatsapp_facture")
def lien_whatsapp_facture(commande):
    """Lien qui ouvre WhatsApp vers le client, avec un message prêt à envoyer."""
    lien_facture = url_for("facture", jeton=commande["jeton_facture"], _external=True)
    message = (
        f"Bonjour {commande['nom_client']}, merci pour votre commande ! "
        f"Voici votre facture {RESTAURANT['nom']} n°{numero_facture(commande)} d'un montant de {format_fcfa(commande['total'])} : "
        f"{lien_facture}"
    )
    return f"https://wa.me/{numero_whatsapp(commande['telephone'])}?text={quote(message)}"

@app.template_filter("lien_itineraire")
def lien_itineraire(commande):
    """Lien Google Maps : itinéraire jusqu'au client (position GPS), sinon recherche de l'adresse."""
    if commande.get("latitude") is not None:
        return f"https://www.google.com/maps/dir/?api=1&destination={commande['latitude']},{commande['longitude']}"
    lieu = " ".join(filter(None, [commande.get("adresse"), commande.get("zone"), "Dakar"]))
    return f"https://www.google.com/maps/search/?api=1&query={quote(lieu)}"

@app.template_filter("lien_whatsapp_livreur")
def lien_whatsapp_livreur(commande):
    """Message WhatsApp prêt à envoyer au livreur : client, adresse, repère et itinéraire."""
    lignes = [
        f"Course {RESTAURANT['nom']} n°{commande['id']}",
        f"Client : {commande['nom_client']} ({commande['telephone']})",
        f"Adresse : {commande['adresse']} ({commande['zone'] or 'zone ?'})",
    ]
    if commande.get("repere"):
        lignes.append(f"Repère : {commande['repere']}")
    lignes.append(f"Itinéraire : {lien_itineraire(commande)}")
    lignes.append(f"À encaisser : {format_fcfa(commande['total'])}" if not commande.get("payee") else "Déjà payée")
    return f"https://wa.me/{numero_whatsapp(commande['livreur_telephone'])}?text={quote(chr(10).join(lignes))}"

@app.template_filter("lien_whatsapp_statut")
def lien_whatsapp_statut(commande):
    """Message WhatsApp au client adapté à l'étape de sa commande, avec le lien de suivi."""
    prenom = commande["nom_client"].split()[0] if commande["nom_client"].strip() else ""
    suivi = url_for("suivi_commande", jeton=commande["jeton_facture"], _external=True)
    numero = commande["id"]
    statut = commande["statut"]
    if statut == "nouvelle":
        message = (f"Bonjour {prenom}, ici {RESTAURANT['nom']} ! Nous avons bien reçu votre commande n°{numero} "
                   f"({format_fcfa(commande['total'])}). Suivez-la en direct : {suivi}")
    elif statut == "en_preparation":
        message = (f"Bonjour {prenom}, votre commande n°{numero} est en cuisine 🍲 "
                   f"Suivez-la en direct : {suivi}")
    elif statut == "prete" and commande["mode"] == "livraison":
        livreur = commande.get("livreur_nom")
        avec = f" avec {livreur} ({commande.get('livreur_telephone')})" if livreur else ""
        message = f"Bonjour {prenom}, votre commande n°{numero} est en route{avec} 🛵 Suivi : {suivi}"
    elif statut == "prete":
        message = (f"Bonjour {prenom}, votre commande n°{numero} est prête ! Vous pouvez venir la retirer au "
                   f"{RESTAURANT['adresse']}.")
    else:
        avis = url_for("avis", commande=commande["jeton_facture"], _external=True)
        message = (f"Merci {prenom} pour votre commande n°{numero} ! Bon appétit 😊 "
                   f"Votre avis nous aide beaucoup : {avis}")
    return f"https://wa.me/{numero_whatsapp(commande['telephone'])}?text={quote(message)}"

@app.context_processor
def variables_communes():
    return {"restaurant": RESTAURANT, "annee": date.today().year, "aujourdhui": date.today(),
            "modes_paiement": MODES_PAIEMENT, "libelles_paiement": LIBELLES_PAIEMENT,
            "categories": CATEGORIES, "etat_ouverture": etat_ouverture,
            "frais_min": min(FRAIS_PAR_ZONE.values()), "frais_max": max(FRAIS_PAR_ZONE.values()),
            "minimum_livraison": MINIMUM_LIVRAISON, "livraison_offerte_des": LIVRAISON_OFFERTE_DES}

# ===== Heure, ouverture, délais, frais =====

def maintenant():
    """L'heure de Dakar (GMT toute l'année, sans heure d'été). Les tests peuvent la remplacer."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

def lire_reglage(cle):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT valeur FROM reglages WHERE cle = %s", (cle,))
    ligne = curseur.fetchone()
    connexion.close()
    return ligne[0] if ligne else None

def ecrire_reglage(cle, valeur):
    """Enregistre un réglage (valeur None = l'effacer)."""
    connexion = connecter()
    curseur = connexion.cursor()
    if valeur is None:
        curseur.execute("DELETE FROM reglages WHERE cle = %s", (cle,))
    else:
        curseur.execute(
            "INSERT INTO reglages (cle, valeur) VALUES (%s, %s) ON CONFLICT (cle) DO UPDATE SET valeur = EXCLUDED.valeur",
            (cle, valeur),
        )
    connexion.commit()
    connexion.close()

def fin_de_pause():
    """Heure de fin de la pause des commandes, ou None s'il n'y a pas de pause en cours."""
    valeur = lire_reglage("pause_jusqua")
    if valeur:
        fin = datetime.fromisoformat(valeur)
        if fin > maintenant():
            return fin
    return None

def prochaine_ouverture(moment):
    for decalage in range(8):
        jour = moment.date() + timedelta(days=decalage)
        if jour.weekday() not in JOURS_OUVERTS:
            continue
        for debut, _fin in SERVICES:
            ouverture = datetime.combine(jour, debut)
            if ouverture > moment:
                return ouverture
    return None

def quand(moment, reference):
    """« aujourd'hui à 19h00 », « demain à 12h00 » ou « mardi à 12h00 »."""
    ecart = (moment.date() - reference.date()).days
    jour = "aujourd'hui" if ecart == 0 else "demain" if ecart == 1 else NOMS_JOURS[moment.weekday()]
    return f"{jour} à {moment.hour}h{moment.minute:02d}"

def etat_ouverture():
    """Ouvert / fermé / en pause, avec le texte du badge affiché aux clients."""
    moment = maintenant()
    fermeture = None
    if moment.weekday() in JOURS_OUVERTS:
        for debut, fin in SERVICES:
            if debut <= moment.time() < fin:
                fermeture = fin
    pause = fin_de_pause()
    reouverture = None if fermeture else prochaine_ouverture(moment)
    if pause:
        classe, texte = "pause", f"Commandes en pause jusqu'à {pause.hour}h{pause.minute:02d}"
    elif fermeture:
        classe, texte = "ouvert", f"Ouvert · jusqu'à {fermeture.hour}h{fermeture.minute:02d}"
    else:
        classe, texte = "ferme", f"Fermé · ouvre {quand(reouverture, moment)}" if reouverture else "Fermé"
    return {"ouvert": fermeture is not None, "pause": pause, "classe": classe, "texte": texte,
            "reouverture": quand(reouverture, moment) if reouverture else None}

def compter_en_cuisine():
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT COUNT(*) FROM commandes WHERE statut IN ('nouvelle', 'en_preparation')")
    nombre = int(curseur.fetchone()[0])
    connexion.close()
    return nombre

def delai_estime(mode, en_cuisine):
    """Délai annoncé au client, en minutes (fourchette) : 5 minutes de plus par tranche de 3 commandes en cuisine."""
    minimum = (DELAI_LIVRAISON if mode == "livraison" else DELAI_EMPORTER) + 5 * (en_cuisine // 3)
    return minimum, minimum + 15

def frais_livraison(zone, sous_total):
    if sous_total >= LIVRAISON_OFFERTE_DES:
        return 0
    return FRAIS_PAR_ZONE.get(zone, FRAIS_AUTRE_ZONE)

# ===== Les plats : prix final et présentation =====

def prix_final(plat):
    """Prix après promotion, arrondi au franc. C'est TOUJOURS ce prix qui est facturé."""
    return round(plat["prix"] * (100 - plat["remise"]) / 100)

def preparer_plat(plat):
    plat["note"] = float(plat["note"])
    plat["disponible"] = bool(plat["disponible"])
    plat["prix_final"] = prix_final(plat)
    return plat

# ===== Accès à la base de données =====

# Ordre de la carte : les plats, puis les boissons, puis les desserts ; par nom dans chaque rubrique
ORDRE_CARTE = "CASE categorie WHEN 'plat' THEN 0 WHEN 'boisson' THEN 1 ELSE 2 END, nom"

def lire_plats(recherche=""):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    if recherche:
        # On échappe % et _ : pour LIKE, ce sont des jokers
        motif = "%" + recherche.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        curseur.execute(
            f"SELECT * FROM plats WHERE nom ILIKE %s OR description ILIKE %s ORDER BY {ORDRE_CARTE}",
            (motif, motif),
        )
    else:
        curseur.execute(f"SELECT * FROM plats ORDER BY {ORDRE_CARTE}")
    plats = [preparer_plat(plat) for plat in curseur.fetchall()]
    connexion.close()
    return plats

def lire_plat(id_plat):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT * FROM plats WHERE id = %s", (id_plat,))
    plat = curseur.fetchone()
    connexion.close()
    return preparer_plat(plat) if plat else None

def enregistrer_plat(plat):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute(
        "INSERT INTO plats (nom, description, prix, remise, note, image, categorie) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (plat["nom"], plat["description"], plat["prix"], plat["remise"], plat["note"], plat["image"], plat["categorie"]),
    )
    connexion.commit()
    connexion.close()

def mettre_a_jour_plat(id_plat, plat):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute(
        """
        UPDATE plats SET nom = %s, description = %s, prix = %s, remise = %s, note = %s, image = %s, categorie = %s
        WHERE id = %s
        """,
        (plat["nom"], plat["description"], plat["prix"], plat["remise"], plat["note"], plat["image"],
         plat["categorie"], id_plat),
    )
    connexion.commit()
    connexion.close()

def basculer_disponible_en_base(id_plat):
    """Épuisé ↔ disponible, en un clic. Renvoie le nouvel état, ou None si le plat n'existe pas."""
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("UPDATE plats SET disponible = NOT disponible WHERE id = %s RETURNING disponible", (id_plat,))
    ligne = curseur.fetchone()
    connexion.commit()
    connexion.close()
    return None if ligne is None else bool(ligne[0])

def basculer_plat_du_jour_en_base(id_plat):
    """Fait du plat LE plat du jour (un seul à la fois), ou le retire s'il l'était déjà."""
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT plat_du_jour FROM plats WHERE id = %s", (id_plat,))
    ligne = curseur.fetchone()
    if ligne is None:
        connexion.close()
        return None
    curseur.execute("UPDATE plats SET plat_du_jour = FALSE WHERE plat_du_jour")
    if not ligne[0]:
        curseur.execute("UPDATE plats SET plat_du_jour = TRUE WHERE id = %s", (id_plat,))
    connexion.commit()
    connexion.close()
    return not ligne[0]

def effacer_plat(id_plat):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("DELETE FROM plats WHERE id = %s", (id_plat,))
    connexion.commit()
    connexion.close()

def enregistrer_commande(commande, lignes):
    connexion = connecter()
    try:
        curseur = connexion.cursor()
        # Le jeton secret de la facture : 32 caractères aléatoires, impossibles à deviner
        curseur.execute(
            """
            INSERT INTO commandes (nom_client, telephone, mode, zone, adresse, repere, latitude, longitude,
                                   total, frais_livraison, paiement, jeton_facture)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (commande["nom_client"], commande["telephone"], commande["mode"], commande["zone"],
             commande["adresse"], commande["repere"], commande["latitude"], commande["longitude"],
             commande["total"], commande["frais_livraison"], commande["paiement"], secrets.token_hex(16)),
        )
        id_commande = curseur.fetchone()[0]
        # Le prix enregistré est le prix APRÈS promotion : c'est celui que le client paie
        curseur.executemany(
            "INSERT INTO lignes_commande (commande_id, plat_id, nom_plat, prix_unitaire, quantite) VALUES (%s, %s, %s, %s, %s)",
            [(id_commande, ligne["plat"]["id"], ligne["plat"]["nom"], ligne["plat"]["prix_final"], ligne["quantite"])
             for ligne in lignes],
        )
        connexion.commit()
        return id_commande
    except Exception:
        connexion.rollback()
        raise
    finally:
        connexion.close()

def lire_commande(id_commande=None, jeton=None):
    """Une commande et ses lignes, retrouvée par son numéro OU par le jeton secret de sa facture."""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    if jeton is not None:
        curseur.execute("SELECT * FROM commandes WHERE jeton_facture = %s", (jeton,))
    else:
        curseur.execute("SELECT * FROM commandes WHERE id = %s", (id_commande,))
    commande = curseur.fetchone()
    if commande is None:
        connexion.close()
        return None, []
    id_commande = commande["id"]
    curseur.execute(
        "SELECT nom_plat, prix_unitaire, quantite FROM lignes_commande WHERE commande_id = %s ORDER BY id",
        (id_commande,),
    )
    lignes = curseur.fetchall()
    connexion.close()
    return commande, lignes

def lire_commandes(vue, limite=None):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    # LEFT JOIN : on garde aussi les commandes SANS livreur (le livreur vaut alors NULL)
    curseur.execute(f"""
        SELECT c.id, c.nom_client, c.telephone, c.mode, c.zone, c.adresse, c.repere, c.latitude, c.longitude,
               c.total, c.frais_livraison, c.statut, c.date_commande,
               c.paiement, c.payee, c.jeton_facture, c.livreur_id, lv.nom AS livreur_nom, lv.telephone AS livreur_telephone,
               l.nom_plat, l.quantite
        FROM commandes c
        JOIN lignes_commande l ON l.commande_id = c.id
        LEFT JOIN livreurs lv ON lv.id = c.livreur_id
        WHERE {VUES[vue]}
        ORDER BY c.date_commande DESC, c.id DESC, l.id
    """)
    resultats = curseur.fetchall()
    connexion.close()

    # Le JOIN renvoie une ligne par plat : on les regroupe par commande
    commandes = {}
    for ligne in resultats:
        id_commande = ligne["id"]
        if id_commande not in commandes:
            commandes[id_commande] = {
                "id": id_commande,
                "nom_client": ligne["nom_client"],
                "telephone": ligne["telephone"],
                "mode": ligne["mode"],
                "zone": ligne["zone"],
                "adresse": ligne["adresse"],
                "repere": ligne["repere"],
                "latitude": ligne["latitude"],
                "longitude": ligne["longitude"],
                "total": ligne["total"],
                "frais_livraison": ligne["frais_livraison"],
                "statut": ligne["statut"],
                "date_commande": ligne["date_commande"],
                "paiement": ligne["paiement"],
                "payee": bool(ligne["payee"]),
                "jeton_facture": ligne["jeton_facture"],
                "livreur_id": ligne["livreur_id"],
                "livreur_nom": ligne["livreur_nom"],
                "livreur_telephone": ligne["livreur_telephone"],
                "lignes": [],
            }
        commandes[id_commande]["lignes"].append({"nom_plat": ligne["nom_plat"], "quantite": ligne["quantite"]})
    commandes = list(commandes.values())
    return commandes[:limite] if limite else commandes

def compter_commandes():
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT COUNT(*) FILTER (WHERE statut <> 'livree'), COUNT(*) FILTER (WHERE statut = 'livree'), COUNT(*) FROM commandes")
    en_cours, livrees, toutes = (int(n or 0) for n in curseur.fetchone())
    connexion.close()
    return {"en_cours": en_cours, "livrees": livrees, "toutes": toutes}

def changer_statut_en_base(id_commande, statut):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT id FROM commandes WHERE id = %s", (id_commande,))
    trouvee = curseur.fetchone() is not None
    if trouvee:
        curseur.execute("UPDATE commandes SET statut = %s WHERE id = %s", (statut, id_commande))
        connexion.commit()
    connexion.close()
    return trouvee

def enregistrer_reservation(reservation):
    """Enregistre la réservation s'il reste assez de places.
    Renvoie (id de la réservation, None) ou (None, nombre de places restantes)."""
    connexion = connecter()
    try:
        curseur = connexion.cursor()
        # Ce verrou bloque ce créneau jusqu'au commit : deux clients
        # qui réservent au même moment ne peuvent pas prendre les mêmes places.
        curseur.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (f"reservation {reservation['date_reservation']} {reservation['heure']}",),
        )
        curseur.execute(
            """
            SELECT COALESCE(SUM(personnes), 0) FROM reservations
            WHERE date_reservation = %s AND heure = %s AND statut <> 'annulee'
            """,
            (reservation["date_reservation"], reservation["heure"]),
        )
        places_restantes = CAPACITE_PAR_CRENEAU - int(curseur.fetchone()[0])

        if reservation["personnes"] > places_restantes:
            connexion.rollback()
            return None, max(places_restantes, 0)

        curseur.execute(
            """
            INSERT INTO reservations (nom_client, telephone, date_reservation, heure, personnes, message)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (reservation["nom_client"], reservation["telephone"], reservation["date_reservation"],
             reservation["heure"], reservation["personnes"], reservation["message"]),
        )
        id_reservation = curseur.fetchone()[0]
        connexion.commit()
        return id_reservation, None
    except Exception:
        connexion.rollback()
        raise
    finally:
        connexion.close()

def lire_reservation(id_reservation):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT * FROM reservations WHERE id = %s", (id_reservation,))
    reservation = curseur.fetchone()
    connexion.close()
    return reservation

def lire_reservations(vue):
    condition, ordre = VUES_RESERVATIONS[vue]
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute(f"SELECT * FROM reservations WHERE {condition} ORDER BY {ordre}")
    reservations = curseur.fetchall()
    connexion.close()
    return reservations

def lire_reservations_du_jour():
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute(
        "SELECT * FROM reservations WHERE date_reservation = CURRENT_DATE AND statut <> 'annulee' ORDER BY heure"
    )
    reservations = curseur.fetchall()
    connexion.close()
    return reservations

def compter_reservations():
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("""
        SELECT COUNT(*) FILTER (WHERE date_reservation >= CURRENT_DATE AND statut <> 'annulee'),
               COUNT(*) FILTER (WHERE date_reservation < CURRENT_DATE AND statut <> 'annulee'),
               COUNT(*) FILTER (WHERE statut = 'annulee')
        FROM reservations
    """)
    a_venir, passees, annulees = (int(n or 0) for n in curseur.fetchone())
    connexion.close()
    return {"a_venir": a_venir, "passees": passees, "annulees": annulees}

def lire_remplissage():
    """Nombre de couverts réservés pour chacun des prochains créneaux."""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("""
        SELECT date_reservation, heure, SUM(personnes) AS couverts, COUNT(*) AS tables_reservees
        FROM reservations
        WHERE date_reservation >= CURRENT_DATE AND statut <> 'annulee'
        GROUP BY date_reservation, heure
        ORDER BY date_reservation, heure
        LIMIT 10
    """)
    remplissage = curseur.fetchall()
    connexion.close()
    return remplissage

def changer_statut_reservation_en_base(id_reservation, statut):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT id FROM reservations WHERE id = %s", (id_reservation,))
    trouvee = curseur.fetchone() is not None
    if trouvee:
        curseur.execute("UPDATE reservations SET statut = %s WHERE id = %s", (statut, id_reservation))
        connexion.commit()
    connexion.close()
    return trouvee

def lire_statistiques():
    """Les chiffres du tableau de bord, en une seule requête."""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("""
        SELECT
          (SELECT COUNT(*) FROM commandes WHERE DATE(date_commande) = CURRENT_DATE) AS commandes_jour,
          (SELECT COALESCE(SUM(total), 0) FROM commandes WHERE DATE(date_commande) = CURRENT_DATE) AS recette_jour,
          (SELECT COUNT(*) FROM commandes WHERE statut <> 'livree') AS commandes_a_traiter,
          (SELECT COUNT(*) FROM reservations
             WHERE date_reservation = CURRENT_DATE AND statut <> 'annulee') AS reservations_jour,
          (SELECT COALESCE(SUM(personnes), 0) FROM reservations
             WHERE date_reservation = CURRENT_DATE AND statut <> 'annulee') AS couverts_jour,
          (SELECT COUNT(*) FROM reservations
             WHERE statut = 'en_attente' AND date_reservation >= CURRENT_DATE) AS reservations_a_confirmer,
          (SELECT COUNT(*) FROM commandes
             WHERE mode = 'livraison' AND statut <> 'livree') AS livraisons_en_cours,
          (SELECT COUNT(*) FROM commandes
             WHERE mode = 'livraison' AND statut <> 'livree' AND livreur_id IS NULL) AS livraisons_a_assigner,
          (SELECT COUNT(*) FROM livreurs WHERE disponible = TRUE) AS livreurs_disponibles,
          (SELECT COUNT(*) FROM livreurs) AS livreurs_total,
          (SELECT COUNT(*) FROM avis WHERE date_avis >= CURRENT_DATE - 6) AS avis_semaine,
          (SELECT COALESCE(ROUND(AVG(note_plat) * 10), 0) FROM avis) AS note_moyenne_x10
    """)
    statistiques = {cle: int(valeur) for cle, valeur in curseur.fetchone().items()}
    connexion.close()
    # La moyenne arrive multipliée par 10 (entier) : on la remet sous forme 4.3
    statistiques["note_moyenne"] = statistiques.pop("note_moyenne_x10") / 10
    return statistiques

def lire_livreurs():
    """Les livreurs, avec le nombre de courses en cours (commandes à livrer qui leur sont confiées)."""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("""
        SELECT lv.*, COUNT(c.id) AS courses
        FROM livreurs lv
        LEFT JOIN commandes c ON c.livreur_id = lv.id AND c.statut <> 'livree'
        GROUP BY lv.id
        ORDER BY lv.nom
    """)
    livreurs = curseur.fetchall()
    connexion.close()
    for livreur in livreurs:
        livreur["zones"] = livreur["zones"].split(",")       # « Plateau,Médina » → ["Plateau", "Médina"]
        livreur["disponible"] = bool(livreur["disponible"])
        livreur["etat"] = "pause" if not livreur["disponible"] else ("course" if livreur["courses"] else "libre")
    return livreurs

def livreurs_conseilles(livreurs, zone):
    """Les livreurs triés du plus adapté au moins adapté pour une zone :
    disponibles ET qui couvrent la zone d'abord, puis disponibles, puis en pause."""
    def score(livreur):
        return (not livreur["disponible"], zone not in livreur["zones"], livreur["courses"])
    return sorted(livreurs, key=score)

def lire_livreur(id_livreur):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT * FROM livreurs WHERE id = %s", (id_livreur,))
    livreur = curseur.fetchone()
    connexion.close()
    return livreur

def mettre_a_jour_livreur(id_livreur, position, disponible):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("UPDATE livreurs SET position = %s, disponible = %s WHERE id = %s", (position, disponible, id_livreur))
    connexion.commit()
    connexion.close()

def marquer_paiement_en_base(id_commande, payee, paiement=None):
    """Marque une commande payée (ou non). Si un mode de paiement est donné, il est enregistré aussi
    (cas des livraisons : le livreur indique comment le client a payé)."""
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT id FROM commandes WHERE id = %s", (id_commande,))
    trouvee = curseur.fetchone() is not None
    if trouvee:
        if paiement:
            curseur.execute("UPDATE commandes SET payee = %s, paiement = %s WHERE id = %s", (payee, paiement, id_commande))
        else:
            curseur.execute("UPDATE commandes SET payee = %s WHERE id = %s", (payee, id_commande))
        connexion.commit()
    connexion.close()
    return trouvee

def commande_a_determiner(id_commande):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT paiement FROM commandes WHERE id = %s", (id_commande,))
    ligne = curseur.fetchone()
    connexion.close()
    return ligne is not None and ligne[0] == A_DETERMINER

def assigner_livreur_en_base(id_commande, id_livreur):
    """Confie une commande en livraison à un livreur (ou la libère si id_livreur vaut None)."""
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT id FROM commandes WHERE id = %s AND mode = 'livraison'", (id_commande,))
    trouvee = curseur.fetchone() is not None
    if trouvee:
        curseur.execute("UPDATE commandes SET livreur_id = %s WHERE id = %s", (id_livreur, id_commande))
        connexion.commit()
    connexion.close()
    return trouvee

def enregistrer_avis(avis):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute(
        """
        INSERT INTO avis (nom_client, telephone, zone, plat_id, nom_plat, note_plat, note_livraison, commentaire,
                          commande_id, publie)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
        """,
        # Publié tout de suite, sans relecture : la parole des clients, telle quelle.
        # La gestion peut seulement masquer après coup un avis abusif.
        (avis["nom_client"], avis["telephone"], avis["zone"], avis["plat_id"], avis["nom_plat"],
         avis["note_plat"], avis["note_livraison"], avis["commentaire"], avis["commande_id"]),
    )
    connexion.commit()
    connexion.close()

def lire_avis(vue="publies", limite=None):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    requete = f"SELECT * FROM avis WHERE {VUES_AVIS[vue]} ORDER BY date_avis DESC"
    if limite:
        requete += f" LIMIT {int(limite)}"
    curseur.execute(requete)
    avis = curseur.fetchall()
    connexion.close()
    return avis

def lire_statistiques_avis(seulement_publies=False):
    """Moyennes générales, par plat et par zone de livraison."""
    filtre = "WHERE publie = TRUE" if seulement_publies else ""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute(f"""
        SELECT COUNT(*) AS nombre, AVG(note_plat) AS moyenne_plats,
               AVG(note_livraison) AS moyenne_livraison, COUNT(note_livraison) AS nombre_livraison
        FROM avis {filtre}
    """)
    general = curseur.fetchone()
    curseur.execute(f"""
        SELECT nom_plat, COUNT(*) AS nombre, AVG(note_plat) AS moyenne
        FROM avis {filtre}
        GROUP BY nom_plat ORDER BY moyenne DESC, nombre DESC
    """)
    par_plat = curseur.fetchall()
    curseur.execute(f"""
        SELECT zone, COUNT(note_livraison) AS nombre, AVG(note_livraison) AS moyenne
        FROM avis
        WHERE note_livraison IS NOT NULL {"AND publie = TRUE" if seulement_publies else ""}
        GROUP BY zone ORDER BY moyenne DESC, nombre DESC
    """)
    par_zone = curseur.fetchall()
    connexion.close()

    def en_nombre(valeur):
        return round(float(valeur), 1) if valeur is not None else None

    general = {"nombre": general["nombre"], "nombre_livraison": general["nombre_livraison"],
               "moyenne_plats": en_nombre(general["moyenne_plats"]),
               "moyenne_livraison": en_nombre(general["moyenne_livraison"])}
    for ligne in par_plat + par_zone:
        ligne["moyenne"] = en_nombre(ligne["moyenne"])
    return {"general": general, "par_plat": par_plat, "par_zone": par_zone}

def compter_avis():
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("""
        SELECT COUNT(*) FILTER (WHERE NOT publie), COUNT(*) FILTER (WHERE publie),
               COUNT(*) FILTER (WHERE a_la_une), COUNT(*)
        FROM avis
    """)
    a_moderer, publies, a_la_une, tous = (int(n or 0) for n in curseur.fetchone())
    connexion.close()
    return {"a_moderer": a_moderer, "publies": publies, "a_la_une": a_la_une, "tous": tous}

def moderer_avis_en_base(id_avis, action):
    """Renvoie False si l'avis n'existe pas. Lève ValueError si l'accueil a déjà ses 5 avis."""
    connexion = connecter()
    try:
        curseur = connexion.cursor()
        # Verrou : deux clics simultanés ne peuvent pas mettre un 6e avis à l'accueil
        curseur.execute("SELECT pg_advisory_xact_lock(hashtext('avis a la une'))")
        curseur.execute("SELECT a_la_une FROM avis WHERE id = %s", (id_avis,))
        ligne = curseur.fetchone()
        if ligne is None:
            connexion.rollback()
            return False
        if action == "supprimer":
            curseur.execute("DELETE FROM avis WHERE id = %s", (id_avis,))
        elif action == "publier":
            curseur.execute("UPDATE avis SET publie = TRUE WHERE id = %s", (id_avis,))
        elif action == "masquer":
            # Un avis masqué n'a plus rien à faire sur l'accueil
            curseur.execute("UPDATE avis SET publie = FALSE, a_la_une = FALSE WHERE id = %s", (id_avis,))
        elif action == "retirer_accueil":
            curseur.execute("UPDATE avis SET a_la_une = FALSE WHERE id = %s", (id_avis,))
        elif action == "accueil" and not ligne[0]:
            curseur.execute("SELECT COUNT(*) FROM avis WHERE a_la_une")
            if curseur.fetchone()[0] >= MAX_AVIS_ACCUEIL:
                connexion.rollback()
                raise ValueError(f"L'accueil affiche déjà {MAX_AVIS_ACCUEIL} avis : retirez-en un d'abord.")
            # Mettre un avis à l'accueil le publie aussi
            curseur.execute("UPDATE avis SET publie = TRUE, a_la_une = TRUE WHERE id = %s", (id_avis,))
        connexion.commit()
        return True
    finally:
        connexion.close()

def repondre_avis_en_base(id_avis, reponse):
    """Enregistre (ou efface, si vide) la réponse du restaurant sous un avis."""
    connexion = connecter()
    curseur = connexion.cursor()
    if reponse:
        curseur.execute("UPDATE avis SET reponse = %s, date_reponse = CURRENT_TIMESTAMP WHERE id = %s RETURNING id",
                        (reponse, id_avis))
    else:
        curseur.execute("UPDATE avis SET reponse = NULL, date_reponse = NULL WHERE id = %s RETURNING id", (id_avis,))
    trouve = curseur.fetchone() is not None
    connexion.commit()
    connexion.close()
    return trouve

# ===== Clients (regroupés par numéro de téléphone) =====

# Les 9 derniers chiffres du numéro : « +221 77 123 45 67 » et « 771234567 » sont le même client
NUMERO_SQL = "RIGHT(regexp_replace(telephone, '[^0-9]', '', 'g'), 9)"

def numero_client(telephone):
    return "".join(caractere for caractere in telephone if caractere.isdigit())[-9:]

def niveau_fidelite(nombre_commandes):
    if nombre_commandes >= 5:
        return "Fidèle"
    if nombre_commandes >= 2:
        return "Habitué"
    return "Nouveau"

def lire_clients(recherche=""):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    filtre, parametres = "", ()
    if recherche:
        motif = "%" + recherche.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        chiffres = "".join(caractere for caractere in recherche if caractere.isdigit())
        filtre = f"HAVING BOOL_OR(nom_client ILIKE %s) OR {NUMERO_SQL} LIKE %s"
        parametres = (motif, f"%{chiffres[-9:] or recherche}%")
    curseur.execute(f"""
        SELECT {NUMERO_SQL} AS numero,
               (ARRAY_AGG(nom_client ORDER BY date_commande DESC))[1] AS nom,
               (ARRAY_AGG(telephone ORDER BY date_commande DESC))[1] AS telephone,
               (ARRAY_AGG(zone ORDER BY date_commande DESC) FILTER (WHERE zone IS NOT NULL))[1] AS zone,
               (ARRAY_AGG(repere ORDER BY date_commande DESC) FILTER (WHERE repere IS NOT NULL))[1] AS repere,
               COUNT(*) AS commandes, SUM(total) AS depense, MAX(date_commande) AS derniere
        FROM commandes
        GROUP BY {NUMERO_SQL}
        {filtre}
        ORDER BY MAX(date_commande) DESC
        LIMIT 200
    """, parametres)
    clients = curseur.fetchall()
    connexion.close()
    for client in clients:
        client["niveau"] = niveau_fidelite(client["commandes"])
    return clients

def lire_fiche_client(numero):
    """Tout ce qu'on sait d'un client : ses commandes (avec les plats), ses adresses et repères, ses avis."""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute(f"""
        SELECT c.*, COALESCE(STRING_AGG(l.quantite || ' × ' || l.nom_plat, ', ' ORDER BY l.id), '') AS resume
        FROM commandes c LEFT JOIN lignes_commande l ON l.commande_id = c.id
        WHERE {NUMERO_SQL.replace('telephone', 'c.telephone')} = %s
        GROUP BY c.id ORDER BY c.date_commande DESC
    """, (numero,))
    commandes = curseur.fetchall()
    curseur.execute(f"""
        SELECT nom_plat, SUM(l.quantite) AS quantite
        FROM lignes_commande l JOIN commandes c ON c.id = l.commande_id
        WHERE {NUMERO_SQL.replace('telephone', 'c.telephone')} = %s
        GROUP BY nom_plat ORDER BY quantite DESC LIMIT 3
    """, (numero,))
    plats_preferes = curseur.fetchall()
    curseur.execute(f"SELECT * FROM avis WHERE {NUMERO_SQL} = %s ORDER BY date_avis DESC", (numero,))
    avis = curseur.fetchall()
    connexion.close()
    if not commandes:
        return None
    # Les lieux de livraison connus (adresse + repère), sans doublon, du plus récent au plus ancien
    lieux, vus = [], set()
    for commande in commandes:
        if commande["mode"] == "livraison" and commande["adresse"]:
            cle = (commande["adresse"], commande["repere"])
            if cle not in vus:
                vus.add(cle)
                lieux.append(commande)
    nombre = len(commandes)
    return {
        "numero": numero, "nom": commandes[0]["nom_client"], "telephone": commandes[0]["telephone"],
        "commandes": commandes, "nombre": nombre, "depense": sum(c["total"] for c in commandes),
        "panier_moyen": round(sum(c["total"] for c in commandes) / nombre),
        "niveau": niveau_fidelite(nombre), "lieux": lieux, "plats_preferes": plats_preferes, "avis": avis,
        # Fidélité : où en est le client vers son plat offert
        "vers_cadeau": nombre % COMMANDES_POUR_CADEAU,
        "cadeau_maintenant": nombre % COMMANDES_POUR_CADEAU == 0,
    }

# ===== Statistiques de vente =====

def lire_statistiques_ventes(jours=30):
    """Chiffre d'affaires par jour et par semaine, plats les plus vendus, heures de pointe, zones."""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    debut = (maintenant().date() - timedelta(days=jours - 1))
    curseur.execute("""
        SELECT COUNT(*) AS commandes, COALESCE(SUM(total), 0) AS recette,
               COUNT(*) FILTER (WHERE mode = 'livraison') AS livraisons,
               COUNT(DISTINCT RIGHT(regexp_replace(telephone, '[^0-9]', '', 'g'), 9)) AS clients
        FROM commandes WHERE date_commande >= %s
    """, (debut,))
    resume = curseur.fetchone()
    # Une ligne par jour, même les jours sans commande (generate_series)
    curseur.execute("""
        SELECT jour::date AS jour, COUNT(c.id) AS commandes, COALESCE(SUM(c.total), 0) AS recette
        FROM generate_series(%s::date, %s::date, INTERVAL '1 day') AS jour
        LEFT JOIN commandes c ON DATE(c.date_commande) = jour::date
        GROUP BY jour ORDER BY jour
    """, (debut, maintenant().date()))
    par_jour = curseur.fetchall()
    curseur.execute("""
        SELECT DATE_TRUNC('week', jour)::date AS semaine, COALESCE(SUM(c.total), 0) AS recette, COUNT(c.id) AS commandes
        FROM generate_series(DATE_TRUNC('week', %s::date), %s::date, INTERVAL '1 week') AS jour
        LEFT JOIN commandes c ON DATE_TRUNC('week', c.date_commande) = DATE_TRUNC('week', jour)
        GROUP BY semaine ORDER BY semaine
    """, (maintenant().date() - timedelta(weeks=7), maintenant().date()))
    par_semaine = curseur.fetchall()
    curseur.execute("""
        SELECT l.nom_plat, SUM(l.quantite) AS quantite, SUM(l.quantite * l.prix_unitaire) AS montant
        FROM lignes_commande l JOIN commandes c ON c.id = l.commande_id
        WHERE c.date_commande >= %s
        GROUP BY l.nom_plat ORDER BY quantite DESC, montant DESC LIMIT 8
    """, (debut,))
    top_plats = curseur.fetchall()
    curseur.execute("""
        SELECT EXTRACT(HOUR FROM date_commande)::int AS heure, COUNT(*) AS commandes
        FROM commandes WHERE date_commande >= %s
        GROUP BY heure ORDER BY heure
    """, (debut,))
    par_heure = {ligne["heure"]: ligne["commandes"] for ligne in curseur.fetchall()}
    curseur.execute("""
        SELECT COALESCE(zone, 'Zone ?') AS zone, COUNT(*) AS commandes, SUM(total) AS recette
        FROM commandes WHERE mode = 'livraison' AND date_commande >= %s
        GROUP BY zone ORDER BY commandes DESC, recette DESC
    """, (debut,))
    par_zone = curseur.fetchall()
    connexion.close()

    # Heures de pointe : de 11h à 23h, toutes les heures affichées (même vides)
    heures = [{"heure": heure, "commandes": par_heure.get(heure, 0)} for heure in range(11, 24)]
    commandes = int(resume["commandes"])
    return {
        "jours": jours,
        "commandes": commandes, "recette": int(resume["recette"]), "clients": int(resume["clients"]),
        "panier_moyen": round(int(resume["recette"]) / commandes) if commandes else 0,
        "part_livraison": round(100 * int(resume["livraisons"]) / commandes) if commandes else 0,
        "par_jour": par_jour, "par_semaine": par_semaine, "top_plats": top_plats,
        "par_heure": heures, "par_zone": par_zone,
    }

# ===== Livreurs : leur page « mes courses » (lien secret, sans mot de passe) =====

def lire_livreur_par_jeton(jeton):
    if not jeton_valide(jeton):
        return None
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT * FROM livreurs WHERE jeton = %s", (jeton,))
    livreur = curseur.fetchone()
    connexion.close()
    return livreur

def lire_commandes_du_livreur(id_livreur):
    """Les courses en cours d'un livreur, et ce qu'il a livré aujourd'hui."""
    commandes = [commande for commande in lire_commandes("a_livrer") if commande["livreur_id"] == id_livreur]
    commandes.sort(key=lambda commande: commande["date_commande"])
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("""
        SELECT COUNT(*) AS livrees,
               COALESCE(SUM(total) FILTER (WHERE payee AND paiement = 'especes'), 0) AS especes
        FROM commandes WHERE livreur_id = %s AND statut = 'livree' AND DATE(date_commande) = %s
    """, (id_livreur, maintenant().date()))
    bilan = curseur.fetchone()
    connexion.close()
    return commandes, {"livrees": int(bilan["livrees"]), "especes": int(bilan["especes"])}

def enregistrer_position_livreur(id_livreur, latitude, longitude):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("UPDATE livreurs SET latitude = %s, longitude = %s, position_maj = %s WHERE id = %s",
                    (latitude, longitude, maintenant(), id_livreur))
    connexion.commit()
    connexion.close()

def position_en_direct(livreur):
    """La position GPS récente d'un livreur ({lat, lng, secondes}), ou None si trop ancienne ou absente."""
    if not livreur or livreur.get("latitude") is None or livreur.get("position_maj") is None:
        return None
    age = maintenant() - livreur["position_maj"]
    if age > POSITION_FRAICHE:
        return None
    return {"lat": livreur["latitude"], "lng": livreur["longitude"], "secondes": max(0, int(age.total_seconds()))}

def destination_commande(commande):
    """Où va la commande : la position GPS du client, sinon le centre de son quartier (ou None)."""
    if commande.get("latitude") is not None:
        return {"lat": commande["latitude"], "lng": commande["longitude"], "precise": True}
    if commande.get("zone") in ZONES:
        latitude, longitude = ZONES[commande["zone"]]
        return {"lat": latitude, "lng": longitude, "precise": False}
    return None

def lire_utilisateur(identifiant):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT identifiant, mot_de_passe FROM utilisateurs WHERE identifiant = %s", (identifiant,))
    utilisateur = curseur.fetchone()
    connexion.close()
    return utilisateur

# ===== Photos des plats =====

def enregistrer_image(fichier):
    """Vérifie et enregistre une photo envoyée. Renvoie son chemin dans static/, ou lève ValueError."""
    extension = fichier.filename.rsplit(".", 1)[-1].lower() if "." in fichier.filename else ""
    if extension not in FORMATS_IMAGE:
        raise ValueError("La photo doit être au format JPG, PNG ou WEBP.")

    # On vérifie le CONTENU du fichier, pas seulement son nom (un .jpg peut cacher autre chose)
    debut = fichier.stream.read(12)
    fichier.stream.seek(0)
    if not any(debut.startswith(signature) for signature in FORMATS_IMAGE[extension]):
        raise ValueError("Ce fichier n'est pas une image valide.")
    if extension == "webp" and debut[8:12] != b"WEBP":
        raise ValueError("Ce fichier n'est pas une image valide.")

    # La photo est rangée dans la base (en ligne, le serveur ne garde pas les fichiers envoyés)
    type_mime = "image/jpeg" if extension in ("jpg", "jpeg") else f"image/{extension}"
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("INSERT INTO photos (type_mime, donnees) VALUES (%s, %s) RETURNING id",
                    (type_mime, fichier.stream.read()))
    id_photo = curseur.fetchone()[0]
    connexion.commit()
    connexion.close()
    return f"{PREFIXE_PHOTO}{id_photo}"

def supprimer_image(chemin):
    # On ne supprime que les photos envoyées depuis le site, jamais celles fournies avec le projet
    if chemin and chemin.startswith(PREFIXE_PHOTO):
        connexion = connecter()
        curseur = connexion.cursor()
        curseur.execute("DELETE FROM photos WHERE id = %s", (int(chemin[len(PREFIXE_PHOTO):]),))
        connexion.commit()
        connexion.close()

@app.route("/photos/<int:id_photo>")
def photo_plat(id_photo):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("SELECT type_mime, donnees FROM photos WHERE id = %s", (id_photo,))
    ligne = curseur.fetchone()
    connexion.close()
    if ligne is None:
        abort(404)
    # Une photo ne change jamais (une nouvelle photo = un nouveau numéro) : le navigateur peut la garder un an
    return Response(bytes(ligne[1]), mimetype=ligne[0],
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})

@app.template_filter("url_image")
def url_image(chemin):
    """Adresse d'une image de plat : photo rangée dans la base, ou fichier de public/static."""
    if chemin.startswith(PREFIXE_PHOTO):
        return url_for("photo_plat", id_photo=int(chemin[len(PREFIXE_PHOTO):]), v=VERSION_PHOTOS)
    return url_for("static", filename=chemin)

# ===== Protection des pages =====

def connexion_requise(vue):
    @wraps(vue)
    def vue_protegee(*args, **kwargs):
        if "utilisateur" not in session:
            flash("Veuillez vous connecter pour accéder à cette page.")
            return redirect(url_for("se_connecter"))
        return vue(*args, **kwargs)
    return vue_protegee

# ===== Validation =====

def valider_plat(formulaire):
    erreurs = []

    nom = formulaire.get("nom", "").strip()
    if not nom:
        erreurs.append("Le nom du plat est obligatoire.")
    elif len(nom) > 100:
        erreurs.append("Le nom ne doit pas dépasser 100 caractères.")

    description = formulaire.get("description", "").strip()
    if len(description) > 255:
        erreurs.append("La description ne doit pas dépasser 255 caractères.")

    prix = formulaire.get("prix", "").strip()
    if not prix.isdigit() or int(prix) <= 0:
        erreurs.append("Le prix doit être un nombre entier supérieur à 0.")

    remise = formulaire.get("remise", "").strip() or "0"
    if not remise.isdigit() or int(remise) > REMISE_MAX:
        erreurs.append(f"La promotion doit être comprise entre 0 et {REMISE_MAX} %.")

    note = formulaire.get("note", "").strip().replace(",", ".")
    try:
        note_valeur = round(float(note), 1)
        if not NOTE_MIN <= note_valeur <= NOTE_MAX:
            raise ValueError
    except ValueError:
        note_valeur = None
        erreurs.append("La note doit être comprise entre 3 et 5 étoiles.")

    categorie = formulaire.get("categorie", "plat")
    if categorie not in CATEGORIES:
        erreurs.append("Choisissez une rubrique : plat, boisson ou dessert.")
        categorie = "plat"

    plat = {
        "nom": nom,
        "categorie": categorie,
        "description": description,
        "prix": int(prix) if prix.isdigit() else 0,
        "remise": int(remise) if remise.isdigit() else 0,
        "note": note_valeur,
    }
    return erreurs, plat

def simplifier(texte):
    """« Grand-Yoff, près de l'école » → « grand yoff pres de l ecole » : sans accents, sans majuscules,
    la ponctuation remplacée par des espaces. On peut alors comparer les mots facilement."""
    texte = texte.replace("œ", "oe").replace("Œ", "oe").replace("æ", "ae").replace("Æ", "ae")   # ligatures
    sans_accents = unicodedata.normalize("NFD", texte)
    sans_accents = "".join(caractere for caractere in sans_accents if unicodedata.category(caractere) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sans_accents.lower()).split())

def lire_position(formulaire):
    """Latitude et longitude envoyées par le formulaire, ou (None, None) si absentes ou hors de Dakar."""
    try:
        latitude = float(formulaire.get("latitude", ""))
        longitude = float(formulaire.get("longitude", ""))
    except (TypeError, ValueError):
        return None, None
    if not (REGION_LIVRAISON["lat"][0] <= latitude <= REGION_LIVRAISON["lat"][1]
            and REGION_LIVRAISON["lng"][0] <= longitude <= REGION_LIVRAISON["lng"][1]):
        return None, None
    return round(latitude, 6), round(longitude, 6)

def distance_km(point_a, point_b):
    """Distance « à vol d'oiseau » entre deux points GPS, en kilomètres."""
    lat_a, lng_a, lat_b, lng_b = map(math.radians, (*point_a, *point_b))
    h = math.sin((lat_b - lat_a) / 2) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin((lng_b - lng_a) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))

def zone_la_plus_proche(latitude, longitude, rayon_km=4):
    """La zone de livraison dont le centre est le plus proche (à moins de 4 km), sinon « Autre zone »."""
    distance, zone = min((distance_km((latitude, longitude), centre), zone) for zone, centre in ZONES.items())
    return zone if distance <= rayon_km else AUTRE_ZONE

def detecter_zone(adresse):
    """Cherche un quartier connu dans l'adresse. Renvoie la zone trouvée, ou « Autre zone »."""
    adresse = f" {simplifier(adresse)} "
    # On teste les mots les plus longs d'abord : « grand yoff » doit passer avant « yoff »
    mots = sorted(((mot, zone) for zone, liste in MOTS_DES_ZONES.items() for mot in liste),
                  key=lambda paire: len(paire[0]), reverse=True)
    for mot, zone in mots:
        if f" {mot} " in adresse:
            return zone
    return AUTRE_ZONE

def jeton_valide(jeton):
    """Les jetons secrets (facture, suivi, livreur) font 32 caractères hexadécimaux."""
    return len(jeton) == 32 and all(caractere in "0123456789abcdef" for caractere in jeton)

def nom_valide(nom):
    return 0 < len(nom) <= 100

def telephone_valide(telephone):
    chiffres = telephone.replace(" ", "").replace("-", "").replace(".", "").removeprefix("+")
    return chiffres.isdigit() and 8 <= len(chiffres) <= 15

def valider_commande(formulaire, plats):
    erreurs = []

    # Les quantités : un champ « quantite_<id> » par plat
    lignes = []
    for plat in plats:
        quantite = formulaire.get(f"quantite_{plat['id']}", "").strip() or "0"
        if not quantite.isdigit() or int(quantite) > 20:
            erreurs.append(f"Quantité invalide pour « {plat['nom']} » (entre 0 et 20).")
        elif int(quantite) > 0 and not plat["disponible"]:
            erreurs.append(f"« {plat['nom']} » est épuisé aujourd'hui : retirez-le de votre commande.")
        elif int(quantite) > 0:
            lignes.append({"plat": plat, "quantite": int(quantite)})
    if not lignes:
        erreurs.append("Choisissez au moins un plat.")

    # Les coordonnées
    nom_client = formulaire.get("nom_client", "").strip()
    if not nom_valide(nom_client):
        erreurs.append("Indiquez votre nom (100 caractères maximum).")

    telephone = formulaire.get("telephone", "").strip()
    if not telephone_valide(telephone):
        erreurs.append("Indiquez un numéro de téléphone valide.")

    mode = formulaire.get("mode", "")
    if mode not in ("emporter", "livraison"):
        erreurs.append("Choisissez « à emporter » ou « livraison ».")

    # À emporter : le client choisit son mode de paiement. En livraison : le livreur le notera à l'arrivée.
    if mode == "livraison":
        paiement = A_DETERMINER
    else:
        paiement = formulaire.get("paiement", "")
        if paiement not in MODES_PAIEMENT:
            erreurs.append("Choisissez votre mode de paiement : espèces, Orange Money ou Wave.")

    adresse = formulaire.get("adresse", "").strip()
    if mode == "livraison" and not adresse:
        erreurs.append("Indiquez l'adresse de livraison.")
    elif len(adresse) > 255:
        erreurs.append("L'adresse ne doit pas dépasser 255 caractères.")

    # Le point de repère (« près de la station Total, portail bleu ») : facultatif, mais précieux pour le livreur
    repere = formulaire.get("repere", "").strip()
    if len(repere) > 255:
        erreurs.append("Le point de repère ne doit pas dépasser 255 caractères.")

    # La position GPS partagée par le téléphone (facultative) : gardée seulement si elle est dans la région de Dakar
    latitude, longitude = lire_position(formulaire)

    # La zone : celle choisie par le client si elle est valable, sinon la plus proche de sa position GPS,
    # sinon celle qu'on reconnaît dans l'adresse ou le repère
    zone = formulaire.get("zone", "")
    if zone not in ZONES and zone != AUTRE_ZONE:
        zone = zone_la_plus_proche(latitude, longitude) if latitude is not None else detecter_zone(f"{adresse} {repere}")

    # Le total est TOUJOURS calculé ici, avec les prix (promotions comprises) de la base
    sous_total = sum(ligne["plat"]["prix_final"] * ligne["quantite"] for ligne in lignes)
    frais = 0
    if mode == "livraison":
        if lignes and sous_total < MINIMUM_LIVRAISON:
            erreurs.append(f"La livraison est possible à partir de {format_fcfa(MINIMUM_LIVRAISON)} de plats "
                           f"(il manque {format_fcfa(MINIMUM_LIVRAISON - sous_total)}). Sinon, choisissez « à emporter ».")
        frais = frais_livraison(zone, sous_total)
    commande = {
        "nom_client": nom_client,
        "telephone": telephone,
        "mode": mode,
        "zone": zone if mode == "livraison" else None,
        "adresse": adresse if mode == "livraison" else None,
        "repere": (repere or None) if mode == "livraison" else None,
        "latitude": latitude if mode == "livraison" else None,
        "longitude": longitude if mode == "livraison" else None,
        "paiement": paiement,
        "sous_total": sous_total,
        "frais_livraison": frais,
        "total": sous_total + frais,
    }
    return erreurs, commande, lignes

def valider_reservation(formulaire):
    erreurs = []
    aujourd_hui = date.today()

    # La date : le champ HTML envoie le format "2026-10-14"
    jour = None
    try:
        jour = date.fromisoformat(formulaire.get("date_reservation", ""))
    except ValueError:
        erreurs.append("Choisissez une date valide.")
    if jour:
        if jour < aujourd_hui:
            erreurs.append("Cette date est déjà passée.")
        elif jour > aujourd_hui + timedelta(days=JOURS_A_L_AVANCE):
            erreurs.append(f"On ne peut réserver que {JOURS_A_L_AVANCE} jours à l'avance.")
        elif jour.weekday() not in JOURS_OUVERTS:
            erreurs.append(f"Le restaurant est fermé le {NOMS_JOURS[jour.weekday()]}.")

    # L'heure : uniquement un des créneaux prévus, et pas déjà passé aujourd'hui
    heure = formulaire.get("heure", "")
    if heure not in CRENEAUX:
        erreurs.append("Choisissez un horaire dans la liste.")
    elif jour == aujourd_hui and heure <= datetime.now().strftime("%H:%M"):
        erreurs.append("Cet horaire est déjà passé aujourd'hui.")

    personnes = formulaire.get("personnes", "").strip()
    if not personnes.isdigit() or not 1 <= int(personnes) <= MAX_PERSONNES:
        erreurs.append(f"Le nombre de personnes doit être entre 1 et {MAX_PERSONNES}. "
                       "Pour un groupe plus grand, appelez-nous.")

    nom_client = formulaire.get("nom_client", "").strip()
    if not nom_valide(nom_client):
        erreurs.append("Indiquez votre nom (100 caractères maximum).")

    telephone = formulaire.get("telephone", "").strip()
    if not telephone_valide(telephone):
        erreurs.append("Indiquez un numéro de téléphone valide.")

    message = formulaire.get("message", "").strip()
    if len(message) > 255:
        erreurs.append("Le message ne doit pas dépasser 255 caractères.")

    reservation = {
        "nom_client": nom_client,
        "telephone": telephone,
        "date_reservation": jour,
        "heure": heure,
        "personnes": int(personnes) if personnes.isdigit() else 0,
        "message": message or None,
    }
    return erreurs, reservation

def valider_avis(formulaire, plats):
    erreurs = []

    nom_client = formulaire.get("nom_client", "").strip()
    if not nom_valide(nom_client):
        erreurs.append("Indiquez votre nom (100 caractères maximum).")

    telephone = formulaire.get("telephone", "").strip()
    if not telephone_valide(telephone):
        erreurs.append("Indiquez un numéro de téléphone valide.")

    zone = formulaire.get("zone", "")
    if zone and zone not in ZONES and zone != AUTRE_ZONE:
        erreurs.append("Zone de livraison inconnue.")

    plats_par_id = {str(plat["id"]): plat for plat in plats}
    plat = plats_par_id.get(formulaire.get("plat", ""))
    if plat is None:
        erreurs.append("Choisissez le plat que vous avez goûté.")

    note_plat = formulaire.get("note_plat", "")
    if note_plat not in ("1", "2", "3", "4", "5"):
        erreurs.append("Donnez une note au plat (de 1 à 5 étoiles).")

    # La note de livraison n'a de sens que si le client a été livré (zone choisie)
    note_livraison = formulaire.get("note_livraison", "")
    if zone and note_livraison not in ("1", "2", "3", "4", "5"):
        erreurs.append("Donnez une note à la livraison (de 1 à 5 étoiles).")

    commentaire = formulaire.get("commentaire", "").strip()
    if len(commentaire) > 500:
        erreurs.append("Le commentaire ne doit pas dépasser 500 caractères.")

    # Avis laissé depuis le lien reçu après une commande : il porte le badge « Commande vérifiée »
    commande_verifiee = None
    jeton = formulaire.get("commande", "")
    if jeton_valide(jeton):
        commande_verifiee, _ = lire_commande(jeton=jeton)

    avis = {
        "nom_client": nom_client,
        "telephone": telephone,
        "zone": zone or None,
        "plat_id": plat["id"] if plat else None,
        "nom_plat": plat["nom"] if plat else "",
        "note_plat": int(note_plat) if note_plat.isdigit() else None,
        "note_livraison": int(note_livraison) if zone and note_livraison.isdigit() else None,
        "commentaire": commentaire,
        "commande_id": commande_verifiee["id"] if commande_verifiee else None,
    }
    return erreurs, avis

# ===== Pages publiques =====

@app.route("/")
def accueil():
    plats = lire_plats()
    signatures = sorted((plat for plat in plats if plat["categorie"] == "plat"),
                        key=lambda plat: plat["note"], reverse=True)[:4]
    promotions = [plat for plat in plats if plat["remise"] > 0]
    photos_par_nom = {plat["nom"]: plat for plat in plats if plat["image"]}
    return render_template("accueil.html", signatures=signatures, promotions=promotions,
                           avis_accueil=lire_avis("a_la_une", limite=MAX_AVIS_ACCUEIL),
                           plat_vedette=photos_par_nom.get("Thiéboudienne"), plat_histoire=photos_par_nom.get("Mafé"))

@app.route("/menu")
def menu():
    recherche = request.args.get("q", "").strip()[:100]
    plats = lire_plats(recherche)
    rubriques = [(categorie, titre, [plat for plat in plats if plat["categorie"] == categorie])
                 for categorie, titre in CATEGORIES.items()]
    plat_du_jour = next((plat for plat in plats if plat["plat_du_jour"] and plat["disponible"]), None)
    return render_template("menu.html", plats=plats, rubriques=[r for r in rubriques if r[2]], recherche=recherche,
                           plat_du_jour=plat_du_jour if not recherche else None,
                           frais_par_zone=FRAIS_PAR_ZONE, frais_autre_zone=FRAIS_AUTRE_ZONE)

@app.route("/notre-histoire")
def histoire():
    return render_template("histoire.html")

@app.route("/commander", methods=["GET", "POST"])
def commander():
    plats = lire_plats()
    erreurs = []

    etat = etat_ouverture()
    if request.method == "POST":
        erreurs, commande, lignes = valider_commande(request.form, plats)
        if etat["pause"]:
            # Cuisine débordée : la gestion a mis les commandes en pause quelques minutes
            erreurs.insert(0, f"Notre cuisine est débordée : les commandes reprennent à "
                              f"{etat['pause'].hour}h{etat['pause'].minute:02d}. Merci de votre patience !")
        if not erreurs:
            session["derniere_commande"] = enregistrer_commande(commande, lignes)
            return redirect(url_for("confirmation_commande"))
        formulaire = request.form
    else:
        # Depuis le menu, le bouton « Commander » d'un plat le pré-sélectionne : /commander?plat=3
        formulaire = {}
        plat_choisi = request.args.get("plat", "")
        if plat_choisi.isdigit():
            formulaire = {f"quantite_{plat_choisi}": "1"}

    en_cuisine = compter_en_cuisine()
    rubriques = [(titre, [plat for plat in plats if plat["categorie"] == categorie])
                 for categorie, titre in CATEGORIES.items()]
    return render_template(
        "commander.html", plats=plats, rubriques=[r for r in rubriques if r[1]], erreurs=erreurs,
        formulaire=formulaire, zones=ZONES, autre_zone=AUTRE_ZONE, mots_des_zones=MOTS_DES_ZONES, centres_zones=ZONES,
        etat=etat, delais={"emporter": delai_estime("emporter", en_cuisine), "livraison": delai_estime("livraison", en_cuisine)},
        reglages_frais={"zones": FRAIS_PAR_ZONE, "autre": FRAIS_AUTRE_ZONE, "minimum": MINIMUM_LIVRAISON,
                        "offerte": LIVRAISON_OFFERTE_DES},
    )

@app.route("/commande/confirmation")
def confirmation_commande():
    id_commande = session.get("derniere_commande")
    if id_commande is None:
        return redirect(url_for("commander"))

    commande, lignes = lire_commande(id_commande)
    if commande is None:
        abort(404)
    return render_template("confirmation_commande.html", commande=commande, lignes=lignes,
                           etat=etat_ouverture(), delai=delai_estime(commande["mode"], compter_en_cuisine()))

def etat_du_suivi(commande):
    """Où en est la commande, vu par le client : étapes, étape actuelle, délai, livreur."""
    etapes = ETAPES_SUIVI[commande["mode"]]
    rang = [statut for statut, _ in etapes].index(commande["statut"])
    livreur = None
    if commande["mode"] == "livraison" and commande["livreur_id"] and commande["statut"] == "prete":
        livreur = lire_livreur(commande["livreur_id"])
    delai = None
    if commande["statut"] in ("nouvelle", "en_preparation"):
        delai = delai_estime(commande["mode"], compter_en_cuisine())
    # En route : la position du livreur en direct (si son téléphone la partage), et la destination
    en_direct = position_en_direct(livreur)
    destination = destination_commande(commande) if livreur else None
    if en_direct and destination:
        en_direct["km"] = round(distance_km((en_direct["lat"], en_direct["lng"]), (destination["lat"], destination["lng"])), 1)
    return {"etapes": etapes, "rang": rang, "libelle": etapes[rang][1], "statut": commande["statut"],
            "livreur": livreur, "delai": delai, "en_direct": en_direct, "destination": destination}

@app.route("/suivi/<jeton>")
def suivi_commande(jeton):
    """Le suivi en direct, pour le client (même lien secret que sa facture)."""
    if not jeton_valide(jeton):
        abort(404)
    commande, lignes = lire_commande(jeton=jeton)
    if commande is None:
        abort(404)
    suivi = etat_du_suivi(commande)
    carte = None
    if suivi["destination"]:
        carte = {"restaurant": {"lat": POSITION_RESTAURANT[0], "lng": POSITION_RESTAURANT[1]},
                 "destination": suivi["destination"], "livreur": suivi["en_direct"]}
    return render_template("suivi.html", commande=commande, lignes=lignes, suivi=suivi, carte=carte,
                           etat=etat_ouverture())

@app.route("/suivi/<jeton>/etat")
def suivi_commande_etat(jeton):
    """Interrogée toutes les 20 secondes par la page de suivi : le statut actuel de la commande."""
    if not jeton_valide(jeton):
        abort(404)
    commande, _ = lire_commande(jeton=jeton)
    if commande is None:
        abort(404)
    reponse = jsonify(statut=commande["statut"], payee=bool(commande["payee"]),
                      livreur=etat_du_suivi(commande)["en_direct"])
    reponse.headers["Cache-Control"] = "no-store"
    return reponse

@app.route("/facture/<jeton>")
def facture(jeton):
    # Le jeton fait 32 caractères hexadécimaux : on refuse tout le reste sans même interroger la base
    if not jeton_valide(jeton):
        abort(404)
    commande, lignes = lire_commande(jeton=jeton)
    if commande is None:
        abort(404)
    return render_template("facture.html", commande=commande, lignes=lignes,
                           est_admin="utilisateur" in session)

@app.route("/reserver", methods=["GET", "POST"])
def reserver():
    erreurs = []

    if request.method == "POST":
        erreurs, reservation = valider_reservation(request.form)
        if not erreurs:
            id_reservation, places_restantes = enregistrer_reservation(reservation)
            if id_reservation:
                session["derniere_reservation"] = id_reservation
                return redirect(url_for("confirmation_reservation"))
            if places_restantes == 0:
                erreurs.append("Ce créneau est complet. Choisissez un autre horaire.")
            else:
                erreurs.append(f"Il ne reste que {places_restantes} place(s) sur ce créneau.")

    aujourd_hui = date.today()
    return render_template(
        "reserver.html", erreurs=erreurs, formulaire=request.form,
        creneaux=CRENEAUX, texte_horaires=TEXTE_HORAIRES, max_personnes=MAX_PERSONNES,
        date_min=aujourd_hui.isoformat(),
        date_max=(aujourd_hui + timedelta(days=JOURS_A_L_AVANCE)).isoformat(),
    )

@app.route("/avis", methods=["GET", "POST"])
def avis():
    plats = lire_plats()
    erreurs = []
    formulaire = request.form

    if request.method == "POST":
        # Champ piège, invisible pour les humains : s'il est rempli, c'est un robot.
        # On fait semblant d'accepter, sans rien enregistrer.
        if request.form.get("site_web"):
            flash("Merci pour votre avis !")
            return redirect(url_for("avis"))

        erreurs, nouvel_avis = valider_avis(request.form, plats)
        if not erreurs:
            enregistrer_avis(nouvel_avis)
            flash("Merci pour votre avis ! Il est déjà en ligne.")
            return redirect(url_for("avis"))
    else:
        plat_choisi = request.args.get("plat", "")
        formulaire = {"plat": plat_choisi} if plat_choisi.isdigit() else {}
        # Lien reçu après une commande : on pré-remplit avec ce que l'on sait déjà
        jeton = request.args.get("commande", "")
        if jeton_valide(jeton):
            commande, lignes = lire_commande(jeton=jeton)
            if commande:
                ids_par_nom = {plat["nom"]: str(plat["id"]) for plat in plats}
                premier_plat = next((ids_par_nom[l["nom_plat"]] for l in lignes if l["nom_plat"] in ids_par_nom), "")
                formulaire = {"nom_client": commande["nom_client"], "telephone": commande["telephone"],
                              "zone": commande["zone"] or "", "plat": premier_plat, "commande": jeton}

    return render_template(
        "avis.html", plats=plats, zones=ZONES, autre_zone=AUTRE_ZONE, erreurs=erreurs, formulaire=formulaire,
        avis_publies=lire_avis("publies", limite=12), statistiques=lire_statistiques_avis(seulement_publies=True),
    )

# ===== Application installable (téléphone) =====
# En ligne, Vercel sert directement public/sw.js et public/manifest.webmanifest :
# ces deux routes ne servent qu'en local (python app.py).

@app.route("/sw.js")
def service_worker():
    reponse = send_from_directory("public", "sw.js", mimetype="text/javascript")
    reponse.headers["Cache-Control"] = "no-cache"
    return reponse

@app.route("/manifest.webmanifest")
def manifeste():
    return send_from_directory("public", "manifest.webmanifest", mimetype="application/manifest+json")

@app.route("/hors-ligne")
def hors_ligne():
    """Affichée par l'application quand le téléphone n'a pas de réseau."""
    return render_template("hors_ligne.html")

@app.route("/reservation/confirmation")
def confirmation_reservation():
    id_reservation = session.get("derniere_reservation")
    if id_reservation is None:
        return redirect(url_for("reserver"))

    reservation = lire_reservation(id_reservation)
    if reservation is None:
        abort(404)
    return render_template("confirmation_reservation.html", reservation=reservation)

# ===== Connexion / déconnexion =====

@app.route("/admin/connexion", methods=["GET", "POST"])
def se_connecter():
    if "utilisateur" in session:
        return redirect(url_for("tableau_de_bord"))

    erreur = None
    identifiant = ""

    if request.method == "POST":
        identifiant = request.form.get("identifiant", "").strip()
        mot_de_passe = request.form.get("mot_de_passe", "")

        # On ne garde que les échecs des 15 dernières minutes
        cle = identifiant.lower()
        limite = datetime.now() - DUREE_BLOCAGE
        echecs = [moment for moment in echecs_connexion.get(cle, []) if moment > limite]

        if len(echecs) >= MAX_ECHECS_CONNEXION:
            erreur = "Trop de tentatives. Réessayez dans 15 minutes."
        else:
            utilisateur = lire_utilisateur(identifiant)
            if utilisateur and check_password_hash(utilisateur["mot_de_passe"], mot_de_passe):
                echecs_connexion.pop(cle, None)
                session.clear()
                session["utilisateur"] = utilisateur["identifiant"]
                flash(f"Bienvenue, {utilisateur['identifiant']} !")
                return redirect(url_for("tableau_de_bord"))

            echecs.append(datetime.now())
            erreur = "Identifiant ou mot de passe incorrect."
        echecs_connexion[cle] = echecs

    return render_template("admin/connexion.html", erreur=erreur, identifiant=identifiant)

@app.route("/admin/deconnexion", methods=["POST"])
def se_deconnecter():
    session.clear()
    flash("Vous êtes déconnecté.")
    return redirect(url_for("se_connecter"))

# ===== Tableau de bord (réservé) =====

@app.route("/admin")
def tableau_de_bord():
    # Porte d'entrée de Fatou : sans connexion, direction la page de connexion (sans message)
    if "utilisateur" not in session:
        return redirect(url_for("se_connecter"))
    a_livrer = lire_commandes("a_livrer")
    return render_template(
        "admin/tableau_de_bord.html",
        statistiques=lire_statistiques(),
        commandes=lire_commandes("en_cours", limite=5),
        reservations=lire_reservations_du_jour(),
        sans_livreur=[commande for commande in a_livrer if not commande["livreur_id"]][:5],
        derniers_avis=lire_avis("tous", limite=4),
        statuts=STATUTS, etape_suivante=ETAPE_SUIVANTE, statuts_reservation=STATUTS_RESERVATION,
        etat=etat_ouverture(),
    )

# ===== Alertes : nouvelles commandes et réservations =====

@app.route("/admin/nouveautes")
def nouveautes():
    """Interrogée toutes les 30 secondes par les pages de gestion (static/alertes.js).
    Reçoit les derniers numéros déjà vus, renvoie combien il y en a de nouveaux."""
    if "utilisateur" not in session:
        return jsonify(erreur="deconnecte"), 401
    vu_commande = request.args.get("commande", type=int)
    vu_reservation = request.args.get("reservation", type=int)
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute(
        """
        SELECT (SELECT COALESCE(MAX(id), 0) FROM commandes),
               (SELECT COUNT(*) FROM commandes WHERE id > %s),
               (SELECT COALESCE(MAX(id), 0) FROM reservations),
               (SELECT COUNT(*) FROM reservations WHERE id > %s)
        """,
        # Pas encore de numéro vu (première visite) : rien n'est « nouveau »
        (vu_commande if vu_commande is not None else 2**31 - 1,
         vu_reservation if vu_reservation is not None else 2**31 - 1),
    )
    derniere_commande, nouvelles_commandes, derniere_reservation, nouvelles_reservations = curseur.fetchone()
    connexion.close()
    reponse = jsonify(
        derniere_commande=derniere_commande, nouvelles_commandes=nouvelles_commandes,
        derniere_reservation=derniere_reservation, nouvelles_reservations=nouvelles_reservations,
    )
    reponse.headers["Cache-Control"] = "no-store"
    return reponse

# ===== Gestion des commandes (réservée) =====

@app.route("/admin/commandes")
@connexion_requise
def liste_commandes():
    vue = request.args.get("vue", "en_cours")
    if vue not in VUES:
        vue = "en_cours"
    return render_template(
        "admin/commandes.html", commandes=lire_commandes(vue), vue=vue, compteurs=compter_commandes(),
        statuts=STATUTS, etape_suivante=ETAPE_SUIVANTE,
        livreurs=lire_livreurs(), livreurs_conseilles=livreurs_conseilles,
    )

@app.route("/admin/commandes/<int:id_commande>/paiement", methods=["POST"])
@connexion_requise
def marquer_paiement(id_commande):
    payee = request.form.get("payee") == "1"
    paiement = request.form.get("paiement", "")
    if paiement and paiement not in MODES_PAIEMENT:
        flash("Mode de paiement inconnu.")
    elif payee and not paiement and commande_a_determiner(id_commande):
        flash(f"Commande n°{id_commande} : indiquez comment le client a payé (espèces, Orange Money ou Wave).")
    elif not marquer_paiement_en_base(id_commande, payee, paiement or None):
        abort(404)
    else:
        mode = f" ({MODES_PAIEMENT[paiement]})" if paiement else ""
        flash(f"Commande n°{id_commande} : {'paiement reçu' + mode if payee else 'paiement à régler'}.")
    return redirect(retour_securise(url_for("liste_commandes")))

@app.route("/admin/commandes/<int:id_commande>/livreur", methods=["POST"])
@connexion_requise
def assigner_livreur(id_commande):
    choix = request.form.get("livreur_id", "")
    id_livreur = int(choix) if choix.isdigit() else None
    if id_livreur is not None and lire_livreur(id_livreur) is None:
        flash("Livreur inconnu.")
    elif not assigner_livreur_en_base(id_commande, id_livreur):
        abort(404)
    elif id_livreur is None:
        flash(f"Commande n°{id_commande} : livreur retiré.")
    else:
        flash(f"Commande n°{id_commande} confiée à {lire_livreur(id_livreur)['nom']}.")
    return redirect(retour_securise(url_for("liste_commandes")))

# ===== Livraisons et livreurs (réservé) =====

@app.route("/admin/livraisons")
@connexion_requise
def livraisons():
    livreurs = lire_livreurs()
    a_livrer = lire_commandes("a_livrer")

    # Les points de la carte. Un petit décalage par livreur évite que deux points se superposent.
    points_livreurs = []
    for numero, livreur in enumerate(livreurs):
        en_direct = position_en_direct(livreur)
        livreur["en_direct"] = en_direct
        if en_direct:
            latitude, longitude = en_direct["lat"], en_direct["lng"]
        else:
            latitude, longitude = ZONES.get(livreur["position"], POSITION_RESTAURANT)
            latitude, longitude = latitude + 0.0025 * (numero % 3 - 1), longitude + 0.0025 * (numero % 2)
        points_livreurs.append({
            "nom": livreur["nom"], "etat": livreur["etat"], "position": livreur["position"],
            "vehicule": livreur["vehicule"], "lat": latitude, "lng": longitude,
            "en_direct": en_direct["secondes"] if en_direct else None,
        })
    # Position exacte si le client l'a partagée, sinon le centre de sa zone (légèrement décalé)
    points_clients = []
    for commande in a_livrer:
        if commande["latitude"] is not None:
            latitude, longitude, precise = commande["latitude"], commande["longitude"], True
        elif commande["zone"] in ZONES:
            latitude, longitude, precise = ZONES[commande["zone"]][0] - 0.002, ZONES[commande["zone"]][1] + 0.002, False
        else:
            continue
        points_clients.append({
            "numero": commande["id"], "client": commande["nom_client"], "zone": commande["zone"],
            "livreur": commande["livreur_nom"], "repere": commande["repere"], "precise": precise,
            "lat": latitude, "lng": longitude,
        })
    carte = {"restaurant": {"lat": POSITION_RESTAURANT[0], "lng": POSITION_RESTAURANT[1]},
             "livreurs": points_livreurs, "clients": points_clients}

    return render_template(
        "admin/livraisons.html", livreurs=livreurs, a_livrer=a_livrer, zones=ZONES, carte=carte,
        statuts=STATUTS, livreurs_conseilles=livreurs_conseilles,
    )

@app.route("/admin/livreurs/<int:id_livreur>", methods=["POST"])
@connexion_requise
def modifier_livreur(id_livreur):
    livreur = lire_livreur(id_livreur)
    if livreur is None:
        abort(404)
    position = request.form.get("position", "")
    if position not in ZONES:
        flash("Position inconnue.")
    else:
        disponible = request.form.get("disponible") == "1"
        mettre_a_jour_livreur(id_livreur, position, disponible)
        flash(f"{livreur['nom']} : {position}, {'disponible' if disponible else 'en pause'}.")
    return redirect(url_for("livraisons"))

# ===== Avis des clients (réservé) =====

@app.route("/admin/avis")
@connexion_requise
def liste_avis():
    vue = request.args.get("vue", "tous")
    if vue not in VUES_AVIS:
        vue = "tous"
    return render_template(
        "admin/avis.html", avis=lire_avis(vue), vue=vue, compteurs=compter_avis(),
        statistiques=lire_statistiques_avis(), max_accueil=MAX_AVIS_ACCUEIL,
    )

@app.route("/admin/avis/<int:id_avis>", methods=["POST"])
@connexion_requise
def moderer_avis(id_avis):
    action = request.form.get("action", "")
    messages = {"publier": "publié", "masquer": "masqué", "supprimer": "supprimé",
                "accueil": "ajouté à la page d'accueil", "retirer_accueil": "retiré de la page d'accueil"}
    if action not in messages:
        flash("Action inconnue.")
    else:
        try:
            if not moderer_avis_en_base(id_avis, action):
                abort(404)
            flash(f"Avis n°{id_avis} {messages[action]}.")
        except ValueError as probleme:
            flash(str(probleme))
    return redirect(retour_securise(url_for("liste_avis")))

@app.route("/admin/commandes/<int:id_commande>/statut", methods=["POST"])
@connexion_requise
def changer_statut(id_commande):
    statut = request.form.get("statut", "")
    if statut not in STATUTS:
        flash("Statut inconnu.")
    elif not changer_statut_en_base(id_commande, statut):
        abort(404)
    else:
        flash(f"Commande n°{id_commande} : {STATUTS[statut]}.")
    return redirect(retour_securise(url_for("liste_commandes")))

# ===== Gestion des réservations (réservée) =====

@app.route("/admin/reservations")
@connexion_requise
def liste_reservations():
    vue = request.args.get("vue", "a_venir")
    if vue not in VUES_RESERVATIONS:
        vue = "a_venir"
    return render_template(
        "admin/reservations.html", reservations=lire_reservations(vue), remplissage=lire_remplissage(),
        vue=vue, compteurs=compter_reservations(), statuts=STATUTS_RESERVATION, capacite=CAPACITE_PAR_CRENEAU,
    )

@app.route("/admin/reservations/<int:id_reservation>/statut", methods=["POST"])
@connexion_requise
def changer_statut_reservation(id_reservation):
    statut = request.form.get("statut", "")
    if statut not in STATUTS_RESERVATION:
        flash("Statut inconnu.")
    elif not changer_statut_reservation_en_base(id_reservation, statut):
        abort(404)
    else:
        flash(f"Réservation n°{id_reservation} : {STATUTS_RESERVATION[statut]}.")
    return redirect(retour_securise(url_for("liste_reservations")))

def retour_securise(par_defaut):
    """Après une action, revenir sur la page d'où elle vient (tableau de bord ou liste),
    uniquement si c'est une page de notre site."""
    precedente = request.referrer or ""
    return precedente if precedente.startswith(request.host_url) else par_defaut

# ===== Gestion des plats (réservée) =====

@app.route("/admin/plats")
@connexion_requise
def gestion_plats():
    return render_template("admin/gestion_plats.html", plats=lire_plats())

@app.route("/admin/plats/ajouter", methods=["GET", "POST"])
@connexion_requise
def ajouter_plat():
    erreurs = []
    plat = {"nom": "", "description": "", "prix": "", "remise": 0, "note": 4.5, "image": None, "categorie": "plat"}

    if request.method == "POST":
        erreurs, plat = valider_plat(request.form)
        plat["image"] = None
        photo = request.files.get("photo")
        if not erreurs and photo and photo.filename:
            try:
                plat["image"] = enregistrer_image(photo)
            except ValueError as probleme:
                erreurs.append(str(probleme))

        if not erreurs:
            enregistrer_plat(plat)
            flash(f"« {plat['nom']} » a été ajouté au menu.")
            return redirect(url_for("gestion_plats"))

    return render_template("admin/formulaire_plat.html", titre="Ajouter un plat",
                           bouton="Ajouter au menu", erreurs=erreurs, plat=plat)

@app.route("/admin/plats/<int:id_plat>/modifier", methods=["GET", "POST"])
@connexion_requise
def modifier_plat(id_plat):
    ancien = lire_plat(id_plat)
    if ancien is None:
        abort(404)

    erreurs = []
    plat = ancien

    if request.method == "POST":
        erreurs, plat = valider_plat(request.form)
        plat["id"] = id_plat
        plat["image"] = ancien["image"]
        photo = request.files.get("photo")
        if not erreurs and photo and photo.filename:
            try:
                plat["image"] = enregistrer_image(photo)
            except ValueError as probleme:
                erreurs.append(str(probleme))
        elif not erreurs and request.form.get("retirer_photo"):
            plat["image"] = None

        if not erreurs:
            mettre_a_jour_plat(id_plat, plat)
            if plat["image"] != ancien["image"]:
                supprimer_image(ancien["image"])
            flash(f"« {plat['nom']} » a été modifié.")
            return redirect(url_for("gestion_plats"))

    return render_template("admin/formulaire_plat.html", titre="Modifier un plat",
                           bouton="Enregistrer", erreurs=erreurs, plat=plat)

@app.route("/admin/plats/<int:id_plat>/supprimer", methods=["GET", "POST"])
@connexion_requise
def supprimer_plat(id_plat):
    plat = lire_plat(id_plat)
    if plat is None:
        abort(404)

    if request.method == "POST":
        effacer_plat(id_plat)
        supprimer_image(plat["image"])
        flash(f"« {plat['nom']} » a été supprimé.")
        return redirect(url_for("gestion_plats"))

    return render_template("admin/supprimer_plat.html", plat=plat)

# ===== Cuisine : écran de tablette, ticket, pause (réservé) =====

@app.route("/admin/cuisine")
@connexion_requise
def cuisine():
    commandes = sorted(lire_commandes("en_cours"), key=lambda commande: commande["date_commande"])
    colonnes = [(statut, STATUTS[statut], [c for c in commandes if c["statut"] == statut])
                for statut in ("nouvelle", "en_preparation", "prete")]
    return render_template("admin/cuisine.html", colonnes=colonnes, etape_suivante=ETAPE_SUIVANTE,
                           etat=etat_ouverture(), maintenant=maintenant(),
                           plats=lire_plats(), duree_pause=int(DUREE_PAUSE.total_seconds() // 60))

@app.route("/admin/commandes/<int:id_commande>/ticket")
@connexion_requise
def ticket_cuisine(id_commande):
    """Ticket à imprimer sur une imprimante de caisse (papier de 80 mm)."""
    commande, lignes = lire_commande(id_commande)
    if commande is None:
        abort(404)
    return render_template("admin/ticket.html", commande=commande, lignes=lignes)

@app.route("/admin/pause", methods=["POST"])
@connexion_requise
def basculer_pause():
    if request.form.get("action") == "reprendre":
        ecrire_reglage("pause_jusqua", None)
        flash("Les commandes en ligne sont rouvertes.")
    else:
        fin = maintenant() + DUREE_PAUSE
        ecrire_reglage("pause_jusqua", fin.isoformat(timespec="minutes"))
        flash(f"Commandes en pause jusqu'à {fin.hour}h{fin.minute:02d}. Les clients voient le message sur le site.")
    return redirect(retour_securise(url_for("cuisine")))

@app.route("/admin/plats/<int:id_plat>/disponible", methods=["POST"])
@connexion_requise
def basculer_disponible(id_plat):
    plat = lire_plat(id_plat)
    if plat is None:
        abort(404)
    disponible = basculer_disponible_en_base(id_plat)
    flash(f"« {plat['nom']} » : {'de nouveau disponible' if disponible else 'épuisé pour aujourd’hui'}.")
    return redirect(retour_securise(url_for("gestion_plats")))

@app.route("/admin/plats/<int:id_plat>/plat-du-jour", methods=["POST"])
@connexion_requise
def basculer_plat_du_jour(id_plat):
    plat = lire_plat(id_plat)
    if plat is None:
        abort(404)
    du_jour = basculer_plat_du_jour_en_base(id_plat)
    flash(f"« {plat['nom']} » {'est le plat du jour' if du_jour else 'n’est plus le plat du jour'}.")
    return redirect(retour_securise(url_for("gestion_plats")))

@app.route("/admin/avis/<int:id_avis>/reponse", methods=["POST"])
@connexion_requise
def repondre_avis(id_avis):
    reponse = request.form.get("reponse", "").strip()
    if len(reponse) > 500:
        flash("La réponse ne doit pas dépasser 500 caractères.")
    elif not repondre_avis_en_base(id_avis, reponse or None):
        abort(404)
    else:
        flash(f"Avis n°{id_avis} : {'réponse publiée' if reponse else 'réponse retirée'}.")
    return redirect(retour_securise(url_for("liste_avis")))

# ===== Statistiques et clients (réservé) =====

@app.route("/admin/statistiques")
@connexion_requise
def statistiques():
    jours = request.args.get("jours", "30")
    jours = int(jours) if jours in ("7", "30", "90") else 30
    return render_template("admin/statistiques.html", stats=lire_statistiques_ventes(jours))

@app.route("/admin/clients")
@connexion_requise
def clients():
    recherche = request.args.get("q", "").strip()[:100]
    return render_template("admin/clients.html", clients=lire_clients(recherche), recherche=recherche)

@app.route("/admin/clients/<numero>")
@connexion_requise
def fiche_client(numero):
    if not numero.isdigit() or len(numero) > 15:
        abort(404)
    fiche = lire_fiche_client(numero)
    if fiche is None:
        abort(404)
    return render_template("admin/fiche_client.html", fiche=fiche, statuts=STATUTS,
                           commandes_pour_cadeau=COMMANDES_POUR_CADEAU)

@app.template_filter("numero_client")
def filtre_numero_client(telephone):
    return numero_client(telephone)

# ===== Page des livreurs : leurs courses sur leur téléphone (lien secret) =====

@app.route("/livreur/<jeton>")
def page_livreur(jeton):
    livreur = lire_livreur_par_jeton(jeton)
    if livreur is None:
        abort(404)
    courses, bilan = lire_commandes_du_livreur(livreur["id"])
    en_route = any(course["statut"] == "prete" for course in courses)
    return render_template("livreur.html", livreur=livreur, courses=courses, bilan=bilan, en_route=en_route)

@app.route("/livreur/<jeton>/position", methods=["POST"])
def position_livreur(jeton):
    """Envoyée par le téléphone du livreur pendant qu'il est en route : sa position GPS."""
    livreur = lire_livreur_par_jeton(jeton)
    if livreur is None:
        abort(404)
    courses, _ = lire_commandes_du_livreur(livreur["id"])
    # On ne garde sa position que pendant une course « en route » : jamais en dehors du travail
    if not any(course["statut"] == "prete" for course in courses):
        return jsonify(ok=False, raison="aucune course en route"), 409
    latitude, longitude = lire_position(request.get_json(silent=True) or request.form)
    if latitude is None:
        return jsonify(ok=False, raison="position hors de la région de Dakar"), 400
    enregistrer_position_livreur(livreur["id"], latitude, longitude)
    return jsonify(ok=True)

@app.route("/livreur/<jeton>/courses/<int:id_commande>", methods=["POST"])
def action_livreur(jeton, id_commande):
    livreur = lire_livreur_par_jeton(jeton)
    if livreur is None:
        abort(404)
    commande, _ = lire_commande(id_commande)
    # Un livreur ne peut agir que sur SES courses
    if commande is None or commande["livreur_id"] != livreur["id"] or commande["mode"] != "livraison":
        abort(404)
    action = request.form.get("action", "")
    if action == "en_route":
        changer_statut_en_base(id_commande, "prete")
        flash(f"Course n°{id_commande} : en route ! Le client le voit sur son suivi.")
    elif action == "livree":
        paiement = request.form.get("paiement", "")
        if not commande["payee"]:
            if paiement not in MODES_PAIEMENT:
                flash(f"Course n°{id_commande} : indiquez comment le client a payé.")
                return redirect(url_for("page_livreur", jeton=jeton))
            marquer_paiement_en_base(id_commande, True, paiement)
        changer_statut_en_base(id_commande, "livree")
        encaisse = f" · {format_fcfa(commande['total'])} encaissés ({MODES_PAIEMENT[paiement]})" if not commande["payee"] else ""
        flash(f"Course n°{id_commande} livrée{encaisse}. Merci !")
    else:
        flash("Action inconnue.")
    return redirect(url_for("page_livreur", jeton=jeton))

@app.template_filter("lien_whatsapp_page_livreur")
def lien_whatsapp_page_livreur(livreur):
    """Message WhatsApp qui envoie au livreur le lien de sa page « mes courses »."""
    lien = url_for("page_livreur", jeton=livreur["jeton"], _external=True)
    message = (f"Bonjour {livreur['nom'].split()[0]}, voici ta page de courses {RESTAURANT['nom']} "
               f"(garde-la, elle est personnelle) : {lien}")
    return f"https://wa.me/{numero_whatsapp(livreur['telephone'])}?text={quote(message)}"

# ===== Pages d'erreur =====

@app.errorhandler(CSRFError)
def erreur_csrf(erreur):
    flash("Le formulaire a expiré. Merci de réessayer.")
    # On ne renvoie vers la page précédente que si elle fait partie de notre site
    return redirect(retour_securise(url_for("accueil")))

@app.errorhandler(413)
def fichier_trop_lourd(erreur):
    flash("La photo est trop lourde (3 Mo maximum).")
    return redirect(retour_securise(url_for("gestion_plats")))

@app.errorhandler(404)
def page_introuvable(erreur):
    return render_template("erreur.html", titre="Page introuvable",
                           texte="Cette page n'existe pas ou n'existe plus."), 404

@app.errorhandler(500)
def erreur_serveur(erreur):
    return render_template("erreur.html", titre="Oups, un problème en cuisine",
                           texte="Une erreur est survenue. Réessayez dans un instant."), 500

if __name__ == "__main__":
    import socket
    import sys

    # Sécurité : refuser de lancer un 2e serveur si le port 5000 est déjà occupé.
    # (WERKZEUG_RUN_MAIN existe seulement quand le mode debug relance le serveur lui-même.)
    if not os.environ.get("WERKZEUG_RUN_MAIN"):
        with socket.socket() as test:
            if test.connect_ex(("127.0.0.1", 5000)) == 0:
                sys.exit("⚠️  Un serveur tourne déjà sur le port 5000. "
                         "Faites Ctrl+C dans le terminal « serveur » avant d'en relancer un.")

    # Le mode debug ne s'active QUE si FLASK_DEBUG=1 dans .env (jamais en ligne)
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
