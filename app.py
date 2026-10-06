import os
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, abort, session
from werkzeug.security import check_password_hash
from db import connecter

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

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

# ===== Pages publiques =====

@app.route("/")
def accueil():
    return render_template("accueil.html")

@app.route("/menu")
def menu():
    return render_template("menu.html", plats=lire_plats())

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
