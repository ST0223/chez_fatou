import os
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, abort, session
from werkzeug.security import check_password_hash
from db import connecter

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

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
    if not nom_client or len(nom_client) > 100:
        erreurs.append("Indiquez votre nom (100 caractères maximum).")

    telephone = formulaire.get("telephone", "").strip()
    chiffres = telephone.replace(" ", "").replace("-", "").replace(".", "").removeprefix("+")
    if not chiffres.isdigit() or not 8 <= len(chiffres) <= 15:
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

# ===== Connexion / déconnexion =====

@app.route("/connexion", methods=["GET", "POST"])
def se_connecter():
    erreur = None
    identifiant = ""

    if request.method == "POST":
        identifiant = request.form.get("identifiant", "").strip()
        mot_de_passe = request.form.get("mot_de_passe", "")
        utilisateur = lire_utilisateur(identifiant)

        if utilisateur and check_password_hash(utilisateur["mot_de_passe"], mot_de_passe):
            session.clear()
            session["utilisateur"] = utilisateur["identifiant"]
            flash(f"Bienvenue, {utilisateur['identifiant']} !")
            return redirect(url_for("gestion_plats"))

        erreur = "Identifiant ou mot de passe incorrect."

    return render_template("connexion.html", erreur=erreur, identifiant=identifiant)

@app.route("/deconnexion", methods=["POST"])
def se_deconnecter():
    session.clear()
    flash("Vous êtes déconnecté.")
    return redirect(url_for("accueil"))

# ===== Gestion des commandes (réservée) =====

@app.route("/commandes")
@connexion_requise
def liste_commandes():
    vue = request.args.get("vue", "en_cours")
    if vue not in VUES:
        vue = "en_cours"
    return render_template("commandes.html", commandes=lire_commandes(vue), vue=vue, statuts=STATUTS)

@app.route("/commandes/<int:id_commande>/statut", methods=["POST"])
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

# ===== Gestion des plats (réservée) =====

@app.route("/plats")
@connexion_requise
def gestion_plats():
    return render_template("gestion_plats.html", plats=lire_plats())

@app.route("/plats/ajouter", methods=["GET", "POST"])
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

@app.route("/plats/<int:id_plat>/modifier", methods=["GET", "POST"])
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

@app.route("/plats/<int:id_plat>/supprimer", methods=["GET", "POST"])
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

if __name__ == "__main__":
    app.run(debug=True)
