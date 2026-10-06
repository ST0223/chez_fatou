import os
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, abort, session
from flask_wtf.csrf import CSRFProtect, CSRFError
from werkzeug.security import check_password_hash
from db import connecter

app = Flask(__name__)

app.secret_key = os.getenv("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("SECRET_KEY est absente du fichier .env : le site ne peut pas démarrer sans elle.")

# Cookie de session : invisible pour JavaScript, pas envoyé par les autres sites,
# et uniquement en HTTPS quand COOKIE_SECURE=1 (en ligne)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE") == "1"

# Protection CSRF : chaque formulaire POST doit contenir un jeton secret
csrf = CSRFProtect(app)

# Limite d'essais de connexion : 5 échecs max par identifiant sur 15 minutes
MAX_ECHECS_CONNEXION = 5
DUREE_BLOCAGE = timedelta(minutes=15)
echecs_connexion = {}   # identifiant → liste des dates des échecs récents

# Les statuts possibles d'une commande, dans l'ordre (valeur en base → texte affiché)
STATUTS = {
    "nouvelle": "Nouvelle",
    "en_preparation": "En préparation",
    "prete": "Prête",
    "livree": "Livrée / remise",
}

# Les onglets de la page Commandes (nom dans l'adresse → condition SQL)
VUES = {
    "en_cours": "c.statut <> 'livree'",
    "livrees": "c.statut = 'livree'",
    "toutes": "1 = 1",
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
    "a_venir": ("date_reservation >= CURDATE() AND statut <> 'annulee'", "date_reservation, heure"),
    "passees": ("date_reservation < CURDATE() AND statut <> 'annulee'", "date_reservation DESC, heure DESC"),
    "annulees": ("statut = 'annulee'", "date_reservation DESC, heure DESC"),
}

NOMS_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# ===== Filtres pour les modèles HTML =====

@app.template_filter("date_fr")
def date_fr(valeur):
    return f"{NOMS_JOURS[valeur.weekday()]} {valeur.strftime('%d/%m/%Y')}"

@app.template_filter("heure")
def format_heure(valeur):
    # MySQL renvoie les heures sous forme de durée (timedelta), les réglages sous forme de texte "20:00"
    if isinstance(valeur, timedelta):
        minutes = int(valeur.total_seconds()) // 60
        return f"{minutes // 60}h{minutes % 60:02d}"
    heures, minutes = valeur.split(":")
    return f"{int(heures)}h{minutes}"

# ===== Accès à la base de données =====

def lire_plats():
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT id, nom, prix FROM plats ORDER BY nom")
    plats = curseur.fetchall()
    connexion.close()
    return plats

def lire_plat(id_plat):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT id, nom, prix FROM plats WHERE id = %s", (id_plat,))
    plat = curseur.fetchone()
    connexion.close()
    return plat

def enregistrer_plat(nom, prix):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("INSERT INTO plats (nom, prix) VALUES (%s, %s)", (nom, prix))
    connexion.commit()
    connexion.close()

def mettre_a_jour_plat(id_plat, nom, prix):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("UPDATE plats SET nom = %s, prix = %s WHERE id = %s", (nom, prix, id_plat))
    connexion.commit()
    connexion.close()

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
        curseur.execute(
            "INSERT INTO commandes (nom_client, telephone, mode, adresse, total) VALUES (%s, %s, %s, %s, %s)",
            (commande["nom_client"], commande["telephone"], commande["mode"], commande["adresse"], commande["total"]),
        )
        id_commande = curseur.lastrowid
        curseur.executemany(
            "INSERT INTO lignes_commande (commande_id, plat_id, nom_plat, prix_unitaire, quantite) VALUES (%s, %s, %s, %s, %s)",
            [(id_commande, ligne["plat"]["id"], ligne["plat"]["nom"], ligne["plat"]["prix"], ligne["quantite"])
             for ligne in lignes],
        )
        connexion.commit()
        return id_commande
    except Exception:
        connexion.rollback()
        raise
    finally:
        connexion.close()

def lire_commande(id_commande):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT * FROM commandes WHERE id = %s", (id_commande,))
    commande = curseur.fetchone()
    curseur.execute(
        "SELECT nom_plat, prix_unitaire, quantite FROM lignes_commande WHERE commande_id = %s ORDER BY id",
        (id_commande,),
    )
    lignes = curseur.fetchall()
    connexion.close()
    return commande, lignes

def lire_commandes(vue):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute(f"""
        SELECT c.id, c.nom_client, c.telephone, c.mode, c.adresse, c.total, c.statut, c.date_commande,
               l.nom_plat, l.quantite
        FROM commandes c
        JOIN lignes_commande l ON l.commande_id = c.id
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
                "adresse": ligne["adresse"],
                "total": ligne["total"],
                "statut": ligne["statut"],
                "date_commande": ligne["date_commande"],
                "lignes": [],
            }
        commandes[id_commande]["lignes"].append({"nom_plat": ligne["nom_plat"], "quantite": ligne["quantite"]})
    return list(commandes.values())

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
        # FOR UPDATE verrouille ce créneau jusqu'au commit : deux clients
        # qui réservent au même moment ne peuvent pas prendre les mêmes places.
        curseur.execute(
            """
            SELECT COALESCE(SUM(personnes), 0) FROM reservations
            WHERE date_reservation = %s AND heure = %s AND statut <> 'annulee'
            FOR UPDATE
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
            """,
            (reservation["nom_client"], reservation["telephone"], reservation["date_reservation"],
             reservation["heure"], reservation["personnes"], reservation["message"]),
        )
        id_reservation = curseur.lastrowid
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

def lire_remplissage():
    """Nombre de couverts réservés pour chacun des prochains créneaux."""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("""
        SELECT date_reservation, heure, SUM(personnes) AS couverts, COUNT(*) AS tables_reservees
        FROM reservations
        WHERE date_reservation >= CURDATE() AND statut <> 'annulee'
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

def lire_utilisateur(identifiant):
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT identifiant, mot_de_passe FROM utilisateurs WHERE identifiant = %s", (identifiant,))
    utilisateur = curseur.fetchone()
    connexion.close()
    return utilisateur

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

def valider_plat(nom, prix):
    erreurs = []
    if not nom:
        erreurs.append("Le nom du plat est obligatoire.")
    elif len(nom) > 100:
        erreurs.append("Le nom ne doit pas dépasser 100 caractères.")
    if not prix.isdigit() or int(prix) <= 0:
        erreurs.append("Le prix doit être un nombre entier supérieur à 0.")
    return erreurs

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

    adresse = formulaire.get("adresse", "").strip()
    if mode == "livraison" and not adresse:
        erreurs.append("Indiquez l'adresse de livraison.")
    elif len(adresse) > 255:
        erreurs.append("L'adresse ne doit pas dépasser 255 caractères.")

    # Le total est TOUJOURS calculé ici, avec les prix de la base
    commande = {
        "nom_client": nom_client,
        "telephone": telephone,
        "mode": mode,
        "adresse": adresse if mode == "livraison" else None,
        "total": sum(ligne["plat"]["prix"] * ligne["quantite"] for ligne in lignes),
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

# ===== Pages publiques =====

@app.route("/")
def accueil():
    return render_template("accueil.html")

@app.route("/menu")
def menu():
    return render_template("menu.html", plats=lire_plats())

@app.route("/commander", methods=["GET", "POST"])
def commander():
    plats = lire_plats()
    erreurs = []

    if request.method == "POST":
        erreurs, commande, lignes = valider_commande(request.form, plats)
        if not erreurs:
            session["derniere_commande"] = enregistrer_commande(commande, lignes)
            return redirect(url_for("confirmation_commande"))

    return render_template("commander.html", plats=plats, erreurs=erreurs, formulaire=request.form)

@app.route("/commande/confirmation")
def confirmation_commande():
    id_commande = session.get("derniere_commande")
    if id_commande is None:
        return redirect(url_for("commander"))

    commande, lignes = lire_commande(id_commande)
    if commande is None:
        abort(404)
    return render_template("confirmation_commande.html", commande=commande, lignes=lignes)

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

@app.route("/admin")
def admin():
    # Porte d'entrée de Fatou : http://.../admin
    if "utilisateur" in session:
        return redirect(url_for("liste_commandes"))
    return redirect(url_for("se_connecter"))

@app.route("/admin/connexion", methods=["GET", "POST"])
def se_connecter():
    if "utilisateur" in session:
        return redirect(url_for("liste_commandes"))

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
                return redirect(url_for("liste_commandes"))

            echecs.append(datetime.now())
            erreur = "Identifiant ou mot de passe incorrect."
        echecs_connexion[cle] = echecs

    return render_template("connexion.html", erreur=erreur, identifiant=identifiant)

@app.route("/admin/deconnexion", methods=["POST"])
def se_deconnecter():
    session.clear()
    flash("Vous êtes déconnecté.")
    return redirect(url_for("se_connecter"))

# ===== Gestion des commandes (réservée) =====

@app.route("/admin/commandes")
@connexion_requise
def liste_commandes():
    vue = request.args.get("vue", "en_cours")
    if vue not in VUES:
        vue = "en_cours"
    return render_template("commandes.html", commandes=lire_commandes(vue), vue=vue, statuts=STATUTS)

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
    return redirect(url_for("liste_commandes", vue=request.form.get("vue", "en_cours")))

# ===== Gestion des réservations (réservée) =====

@app.route("/admin/reservations")
@connexion_requise
def liste_reservations():
    vue = request.args.get("vue", "a_venir")
    if vue not in VUES_RESERVATIONS:
        vue = "a_venir"
    return render_template(
        "reservations.html", reservations=lire_reservations(vue), remplissage=lire_remplissage(),
        vue=vue, statuts=STATUTS_RESERVATION, capacite=CAPACITE_PAR_CRENEAU,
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
    return redirect(url_for("liste_reservations", vue=request.form.get("vue", "a_venir")))

# ===== Gestion des plats (réservée) =====

@app.route("/admin/plats")
@connexion_requise
def gestion_plats():
    return render_template("gestion_plats.html", plats=lire_plats())

@app.route("/admin/plats/ajouter", methods=["GET", "POST"])
@connexion_requise
def ajouter_plat():
    erreurs = []
    nom = ""
    prix = ""

    if request.method == "POST":
        nom = request.form.get("nom", "").strip()
        prix = request.form.get("prix", "").strip()
        erreurs = valider_plat(nom, prix)

        if not erreurs:
            enregistrer_plat(nom, int(prix))
            flash(f"« {nom} » a été ajouté au menu.")
            return redirect(url_for("gestion_plats"))

    return render_template("formulaire_plat.html", titre="Ajouter un plat",
                           bouton="Ajouter au menu", erreurs=erreurs, nom=nom, prix=prix)

@app.route("/admin/plats/<int:id_plat>/modifier", methods=["GET", "POST"])
@connexion_requise
def modifier_plat(id_plat):
    plat = lire_plat(id_plat)
    if plat is None:
        abort(404)

    erreurs = []
    nom = plat["nom"]
    prix = str(plat["prix"])

    if request.method == "POST":
        nom = request.form.get("nom", "").strip()
        prix = request.form.get("prix", "").strip()
        erreurs = valider_plat(nom, prix)

        if not erreurs:
            mettre_a_jour_plat(id_plat, nom, int(prix))
            flash(f"« {nom} » a été modifié.")
            return redirect(url_for("gestion_plats"))

    return render_template("formulaire_plat.html", titre="Modifier un plat",
                           bouton="Enregistrer", erreurs=erreurs, nom=nom, prix=prix)

@app.route("/admin/plats/<int:id_plat>/supprimer", methods=["GET", "POST"])
@connexion_requise
def supprimer_plat(id_plat):
    plat = lire_plat(id_plat)
    if plat is None:
        abort(404)

    if request.method == "POST":
        effacer_plat(id_plat)
        flash(f"« {plat['nom']} » a été supprimé.")
        return redirect(url_for("gestion_plats"))

    return render_template("supprimer_plat.html", plat=plat)

# ===== Pages d'erreur =====

@app.errorhandler(CSRFError)
def erreur_csrf(erreur):
    flash("Le formulaire a expiré. Merci de réessayer.")
    # On ne renvoie vers la page précédente que si elle fait partie de notre site
    precedente = request.referrer or ""
    if precedente.startswith(request.host_url):
        return redirect(precedente)
    return redirect(url_for("accueil"))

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
