"""Range les photos de public/static/images/plats/ dans la base et les attache aux plats.

Les photos sont rangées dans la table photos (comme celles envoyées depuis l'espace de gestion) :
le dossier images/plats/ n'est pas publié avec le code, mais le site en ligne les affiche quand même.
Un plat absent de la carte est créé. On peut relancer le script : la photo d'un plat est alors remplacée.

    python importer_photos.py
"""
import io
from pathlib import Path

from PIL import Image

from db import connecter

DOSSIER = Path(__file__).parent / "public" / "static" / "images" / "plats"
LARGEUR_MAX = 900  # assez pour un écran de téléphone ou une carte de menu, sans alourdir la page

# fichier → plat ; un plat absent est créé avec : prix, description, note, remise, catégorie
PHOTOS = {
    "Senegalese food Thieboudienne.jpg": ("Thiéboudienne", None),
    "Yassa poulet (Sénégal).jpg": ("Yassa poulet", None),
    "MAFÉ.jpg": ("Mafé", None),
    "Thiou boulettes de poisson.jpg": ("Thiou boulettes", None),
    "Porcupine Meatballs Recipe.jpg": ("Boulettes de viande", (
        2000, "Boulettes de bœuf à l'ail et au persil, mijotées en sauce tomate, servies avec du riz.",
        4.5, 0, "plat")),
}


def preparer(chemin):
    """Réduit la photo à LARGEUR_MAX et la réenregistre en JPEG léger."""
    image = Image.open(chemin).convert("RGB")
    if image.width > LARGEUR_MAX:
        image = image.resize((LARGEUR_MAX, round(image.height * LARGEUR_MAX / image.width)), Image.LANCZOS)
    tampon = io.BytesIO()
    image.save(tampon, "JPEG", quality=82, optimize=True, progressive=True)
    return tampon.getvalue()


def main():
    connexion = connecter()
    curseur = connexion.cursor()
    for fichier, (nom, nouveau) in PHOTOS.items():
        chemin = DOSSIER / fichier
        if not chemin.exists():
            print(f"  absent : {fichier}")
            continue
        curseur.execute("INSERT INTO photos (type_mime, donnees) VALUES ('image/jpeg', %s) RETURNING id",
                        (preparer(chemin),))
        image = f"photo:{curseur.fetchone()[0]}"

        curseur.execute("SELECT id, image FROM plats WHERE nom = %s", (nom,))
        ligne = curseur.fetchone()
        if ligne:
            curseur.execute("UPDATE plats SET image = %s WHERE id = %s", (image, ligne[0]))
            if ligne[1] and ligne[1].startswith("photo:"):
                curseur.execute("DELETE FROM photos WHERE id = %s", (int(ligne[1][len("photo:"):]),))
            print(f"  photo mise à jour : {nom}")
        elif nouveau:
            prix, description, note, remise, categorie = nouveau
            curseur.execute(
                "INSERT INTO plats (nom, description, prix, remise, note, image, categorie) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (nom, description, prix, remise, note, image, categorie))
            print(f"  plat ajouté avec sa photo : {nom}")
        else:
            curseur.execute("DELETE FROM photos WHERE id = %s", (int(image[len("photo:"):]),))
            print(f"  plat introuvable : {nom}")
    connexion.commit()
    connexion.close()


if __name__ == "__main__":
    main()
