import os
from flask import Flask, render_template, request, redirect, url_for, flash, abort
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

# ===== Gestion des plats =====

@app.route("/plats")
def gestion_plats():
    return render_template("gestion_plats.html", plats=lire_plats())

@app.route("/plats/ajouter", methods=["GET", "POST"])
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
