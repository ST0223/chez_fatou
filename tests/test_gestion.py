"""L'espace de gestion : accès, commandes, livraisons, réservations, plats et photos, avis."""
import io
import struct
import zlib

import pytest

from conftest import requete

PAGES = ["/admin", "/admin/commandes", "/admin/commandes?vue=livrees", "/admin/livraisons", "/admin/avis",
         "/admin/avis?vue=a_la_une", "/admin/reservations", "/admin/reservations?vue=passees", "/admin/plats",
         "/admin/plats/ajouter", "/admin/plats/1/modifier", "/admin/cuisine", "/admin/statistiques",
         "/admin/statistiques?jours=7", "/admin/statistiques?jours=90", "/admin/clients", "/admin/clients?q=awa"]


@pytest.mark.parametrize("adresse", PAGES)
def test_pages_protegees_sans_connexion(client, adresse):
    reponse = client.get(adresse)
    assert reponse.status_code == 302 and "/admin/connexion" in reponse.headers["Location"]


@pytest.mark.parametrize("adresse", PAGES)
def test_pages_de_gestion_s_affichent(admin, adresse):
    assert admin.get(adresse).status_code == 200


def test_mauvais_mot_de_passe(client):
    reponse = client.post("/admin/connexion", data={"identifiant": "fatou", "mot_de_passe": "faux"})
    assert reponse.status_code == 200
    assert client.get("/admin/commandes").status_code == 302


def test_suivi_d_une_commande(admin):
    # 2 thiéboudiennes : au-dessus du minimum de livraison (3 000 FCFA)
    admin.post("/commander", data={"quantite_1": "2", "nom_client": "Awa Diop", "telephone": "77 123 45 67",
                                   "mode": "livraison", "paiement": "a_determiner", "adresse": "Rue 10", "zone": "Mermoz"})
    id_commande = requete("SELECT id FROM commandes")[0]["id"]
    assert admin.post(f"/admin/commandes/{id_commande}/statut", data={"statut": "en_preparation"}).status_code == 302
    assert admin.post(f"/admin/commandes/{id_commande}/livreur", data={"livreur_id": "2"}).status_code == 302
    assert admin.post(f"/admin/commandes/{id_commande}/paiement", data={"payee": "1", "paiement": "wave"}).status_code == 302
    commande = requete("SELECT statut, livreur_id, payee, paiement FROM commandes")[0]
    assert commande == {"statut": "en_preparation", "livreur_id": 2, "payee": True, "paiement": "wave"}


def test_livreur_mis_en_pause(admin):
    admin.post("/admin/livreurs/1", data={"position": "Médina"})
    assert requete("SELECT position, disponible FROM livreurs WHERE id = 1")[0] == {"position": "Médina", "disponible": False}


def image_png():
    def morceau(nom, donnees):
        return struct.pack(">I", len(donnees)) + nom + donnees + struct.pack(">I", zlib.crc32(nom + donnees))
    return (b"\x89PNG\r\n\x1a\n" + morceau(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + morceau(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + morceau(b"IEND", b""))


def test_photo_de_plat_rangee_dans_la_base(admin):
    png = image_png()
    reponse = admin.post("/admin/plats/ajouter", content_type="multipart/form-data", data={
        "nom": "Pastels", "description": "Beignets de poisson", "prix": "1000", "remise": "0", "note": "4.5",
        "photo": (io.BytesIO(png), "pastels.png")})
    assert reponse.status_code == 302
    plat = requete("SELECT id, image FROM plats WHERE nom = 'Pastels'")[0]
    assert plat["image"].startswith("photo:")
    adresse = "/photos/" + plat["image"].split(":")[1]
    assert f'src="{adresse}?v=' in admin.get("/menu").get_data(as_text=True)

    photo = admin.get(adresse)
    assert photo.status_code == 200 and photo.data == png and photo.mimetype == "image/png"
    assert "immutable" in photo.headers["Cache-Control"]

    # Retirer la photo la supprime aussi de la base
    admin.post(f"/admin/plats/{plat['id']}/modifier", content_type="multipart/form-data", data={
        "nom": "Pastels", "description": "Beignets", "prix": "1000", "remise": "0", "note": "4.5", "retirer_photo": "1"})
    assert admin.get(adresse).status_code == 404


def test_faux_fichier_image_refuse(admin):
    reponse = admin.post("/admin/plats/ajouter", content_type="multipart/form-data", data={
        "nom": "Piège", "description": "x", "prix": "1000", "remise": "0", "note": "4",
        "photo": (io.BytesIO(b"<script>alert(1)</script>"), "piege.png")})
    assert reponse.status_code == 200
    assert requete("SELECT COUNT(*) AS n FROM photos")[0]["n"] == 0


def deposer_avis(nombre):
    for i in range(nombre):
        requete("INSERT INTO avis (nom_client, telephone, plat_id, nom_plat, note_plat, commentaire) "
                "VALUES (%s, '770000000', 1, 'Thiéboudienne', 5, %s)", (f"Client {i}", f"Commentaire {i}"))


def test_avis_a_l_accueil_cinq_au_maximum(admin):
    deposer_avis(7)
    assert "L'avis de nos clients" not in admin.get("/").get_data(as_text=True)
    for id_avis in range(1, 7):
        admin.post(f"/admin/avis/{id_avis}", data={"action": "accueil"})
    assert requete("SELECT COUNT(*) FILTER (WHERE a_la_une) AS une, COUNT(*) FILTER (WHERE a_la_une AND publie) AS publies FROM avis")[0] \
        == {"une": 5, "publies": 5}
    assert "Accueil complet (5/5)" in admin.get("/admin/avis?vue=tous").get_data(as_text=True)
    accueil = admin.get("/").get_data(as_text=True)
    assert "L'avis de nos clients" in accueil and accueil.count('class="carte-avis apparition"') == 5


def test_masquer_un_avis_le_retire_de_l_accueil(admin):
    deposer_avis(2)
    admin.post("/admin/avis/1", data={"action": "accueil"})
    admin.post("/admin/avis/1", data={"action": "masquer"})
    assert requete("SELECT publie, a_la_une FROM avis WHERE id = 1")[0] == {"publie": False, "a_la_une": False}


def test_avis_inexistant(admin):
    assert admin.post("/admin/avis/999", data={"action": "accueil"}).status_code == 404


def test_facture_vue_par_la_gestion(admin):
    admin.post("/commander", data={"quantite_1": "1", "nom_client": "Awa Diop", "telephone": "77 123 45 67",
                                   "mode": "emporter", "paiement": "especes"})
    jeton = requete("SELECT jeton_facture FROM commandes")[0]["jeton_facture"]
    html = admin.get(f"/facture/{jeton}").get_data(as_text=True)
    assert "Gestion des commandes" in html and "Envoyer au client" in html and "Retour au site" in html



def test_livraison_gps_dans_la_gestion(admin):
    admin.post("/commander", data={"quantite_1": "2", "nom_client": "Awa Diop", "telephone": "77 123 45 67",
                                   "mode": "livraison", "adresse": "Villa 12", "zone": "",
                                   "repere": "Près de la station Total", "latitude": "14.7241", "longitude": "-17.4921"})
    id_commande = requete("SELECT id FROM commandes")[0]["id"]
    admin.post(f"/admin/commandes/{id_commande}/livreur", data={"livreur_id": "2"})
    for adresse in ("/admin/commandes", "/admin/livraisons"):
        html = admin.get(adresse).get_data(as_text=True)
        assert "Près de la station Total" in html
        assert "google.com/maps/dir/?api=1&amp;destination=14.7241,-17.4921" in html
    livraisons = admin.get("/admin/livraisons").get_data(as_text=True)
    assert '"precise": true' in livraisons and "14.7241" in livraisons
    # Message WhatsApp au livreur : client, repère et itinéraire
    assert "Rep%C3%A8re%20%3A%20Pr%C3%A8s%20de%20la%20station%20Total" in livraisons
