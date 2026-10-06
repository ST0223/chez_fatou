import os
from flask import Flask, render_template, request, redirect, url_for, flash
from db import connecter

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

def lire_plats():
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT nom, prix FROM plats ORDER BY nom")
    plats = curseur.fetchall()
    connexion.close()
    return plats

def enregistrer_plat(nom, prix):
    connexion = connecter()
    curseur = connexion.cursor()
    curseur.execute("INSERT INTO plats (nom, prix) VALUES (%s, %s)", (nom, prix))
    connexion.commit()
    connexion.close()

@app.route("/")
def accueil():
    return render_template("accueil.html")

@app.route("/menu")
def menu():
    return render_template("menu.html", plats=lire_plats())

@app.route("/plats/ajouter", methods=["GET", "POST"])
def ajouter_plat():
    erreurs = []
    nom = ""
    prix = ""

    if request.method == "POST":
        nom = request.form.get("nom", "").strip()
        prix = request.form.get("prix", "").strip()

        if not nom:
            erreurs.append("Le nom du plat est obligatoire.")
        elif len(nom) > 100:
            erreurs.append("Le nom ne doit pas dépasser 100 caractères.")

        if not prix.isdigit() or int(prix) <= 0:
            erreurs.append("Le prix doit être un nombre entier supérieur à 0.")

        if not erreurs:
            enregistrer_plat(nom, int(prix))
            flash(f"« {nom} » a été ajouté au menu.")
            return redirect(url_for("menu"))

    return render_template("ajouter_plat.html", erreurs=erreurs, nom=nom, prix=prix)

if __name__ == "__main__":
    app.run(debug=True)
