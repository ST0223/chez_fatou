from flask import Flask, render_template
from db import connecter

app = Flask(__name__)

def lire_plats():
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute("SELECT nom, prix FROM plats ORDER BY nom")
    plats = curseur.fetchall()
    connexion.close()
    return plats

@app.route("/")
def accueil():
    return "Bienvenue Chez Fatou ! La cuisine est ouverte."

@app.route("/menu")
def menu():
    return render_template("menu.html", plats=lire_plats())

if __name__ == "__main__":
    app.run(debug=True)