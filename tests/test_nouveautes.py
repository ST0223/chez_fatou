"""Les améliorations « expérience client » et « gestion » : frais, ouverture, pause, épuisé, plat du jour,
suivi, avis vérifiés, réponses, cuisine, statistiques, clients, page des livreurs."""
from datetime import datetime

import pytest

import app as application
from conftest import requete

CLIENT = {"nom_client": "Awa Diop", "telephone": "77 123 45 67"}


def commander(client, **champs):
    donnees = {**CLIENT, "mode": "emporter", "paiement": "especes", **champs}
    return client.post("/commander", data=donnees)


def livrer(client, zone="Mermoz", **champs):
    return commander(client, mode="livraison", adresse="Rue 10", zone=zone, **champs)


def derniere_commande():
    return requete("SELECT * FROM commandes ORDER BY id DESC LIMIT 1")[0]


@pytest.fixture
def heure(monkeypatch):
    """Fixe l'heure de Dakar : heure(2026, 12, 8, 13, 0)."""
    def fixer(*moment):
        monkeypatch.setattr(application, "maintenant", lambda: datetime(*moment))
    return fixer


# ----- Frais de livraison et minimum -----

def test_a_emporter_sans_frais(client):
    commander(client, quantite_1="1")
    commande = derniere_commande()
    assert commande["frais_livraison"] == 0 and commande["total"] == 2500


def test_frais_selon_la_zone(client):
    livrer(client, zone="Plateau", quantite_1="2")
    assert derniere_commande()["frais_livraison"] == 500
    livrer(client, zone="Autre zone", quantite_1="2")
    assert derniere_commande()["frais_livraison"] == application.FRAIS_AUTRE_ZONE


def test_livraison_offerte_au_dela_du_seuil(client):
    livrer(client, zone="Almadies", quantite_1="6")          # 15 000 FCFA de plats
    commande = derniere_commande()
    assert commande["frais_livraison"] == 0 and commande["total"] == 15000


def test_minimum_de_livraison(client):
    reponse = livrer(client, quantite_1="1")                 # 2 500 FCFA < 3 000
    assert reponse.status_code == 200
    assert "il manque 500" in reponse.get_data(as_text=True)
    assert requete("SELECT COUNT(*) AS n FROM commandes")[0]["n"] == 0


def test_frais_annonces_avant_de_commander(client):
    assert "Voir les quartiers" in client.get("/menu").get_data(as_text=True)
    html = client.get("/commander").get_data(as_text=True)
    assert 'id="frais-livraison"' in html and "Mermoz · " + application.format_fcfa(1000) in html


def test_facture_et_ticket_montrent_la_livraison(admin):
    livrer(admin, quantite_1="2")
    commande = derniere_commande()
    facture = admin.get(f"/facture/{commande['jeton_facture']}").get_data(as_text=True)
    assert "Livraison (Mermoz)" in facture and application.format_fcfa(6000) in facture
    ticket = admin.get(f"/admin/commandes/{commande['id']}/ticket").get_data(as_text=True)
    assert f"COMMANDE N°{commande['id']}" in ticket and "LIVRAISON" in ticket


# ----- Ouvert / fermé / pause -----

def test_badge_ouvert(client, heure):
    heure(2026, 12, 8, 13, 0)                                # mardi 13h
    assert "Ouvert · jusqu&#39;à 15h00" in client.get("/").get_data(as_text=True)


def test_badge_ferme_entre_deux_services(client, heure):
    heure(2026, 12, 8, 16, 30)                               # mardi 16h30
    assert "Fermé · ouvre aujourd&#39;hui à 19h00" in client.get("/menu").get_data(as_text=True)


def test_ferme_le_lundi_mais_precommande_possible(client, heure):
    heure(2026, 12, 7, 10, 0)                                # lundi
    html = client.get("/commander").get_data(as_text=True)
    assert "Fermé · ouvre demain à 12h00" in html and "préparée <strong>demain à 12h00</strong>" in html
    assert commander(client, quantite_1="1").status_code == 302


def test_pause_des_commandes(admin):
    admin.post("/admin/pause", data={"action": "pause"})
    assert "Commandes en pause" in admin.get("/commander").get_data(as_text=True)
    assert commander(admin, quantite_1="1").status_code == 200
    assert requete("SELECT COUNT(*) AS n FROM commandes")[0]["n"] == 0
    admin.post("/admin/pause", data={"action": "reprendre"})
    assert commander(admin, quantite_1="1").status_code == 302


# ----- La carte : rubriques, épuisé, plat du jour -----

def test_menu_par_rubriques(client):
    html = client.get("/menu").get_data(as_text=True)
    assert 'id="rubrique-boisson"' in html and "Bissap" in html and "Thiakry" in html
    # Les boissons ne passent pas dans les « plats signature » de l'accueil
    assert "Bissap" not in client.get("/").get_data(as_text=True)


def test_plat_epuise(admin):
    admin.post("/admin/plats/1/disponible")
    assert "Épuisé aujourd'hui" in admin.get("/menu").get_data(as_text=True)
    reponse = commander(admin, quantite_1="1")
    assert reponse.status_code == 200 and "épuisé aujourd" in reponse.get_data(as_text=True)
    admin.post("/admin/plats/1/disponible")                  # remis en vente
    assert commander(admin, quantite_1="1").status_code == 302


def test_un_seul_plat_du_jour(admin):
    admin.post("/admin/plats/3/plat-du-jour")
    admin.post("/admin/plats/2/plat-du-jour")
    assert [p["id"] for p in requete("SELECT id FROM plats WHERE plat_du_jour")] == [2]
    html = admin.get("/menu").get_data(as_text=True)
    assert "Plat du jour" in html and "Je le veux" in html
    admin.post("/admin/plats/2/plat-du-jour")
    assert requete("SELECT COUNT(*) AS n FROM plats WHERE plat_du_jour")[0]["n"] == 0


def test_ajouter_une_boisson(admin):
    admin.post("/admin/plats/ajouter", data={"nom": "Café Touba", "prix": "300", "remise": "0", "note": "4.5",
                                              "categorie": "boisson", "description": ""})
    assert requete("SELECT categorie FROM plats WHERE nom = 'Café Touba'")[0]["categorie"] == "boisson"


# ----- Suivi de commande -----

def test_suivi_en_direct(admin):
    livrer(admin, quantite_1="2")
    commande = derniere_commande()
    jeton = commande["jeton_facture"]
    assert "Suivre ma commande" in admin.get("/commande/confirmation").get_data(as_text=True)
    assert "Reçue" in admin.get(f"/suivi/{jeton}").get_data(as_text=True)
    assert admin.get(f"/suivi/{jeton}/etat").get_json()["statut"] == "nouvelle"

    admin.post(f"/admin/commandes/{commande['id']}/livreur", data={"livreur_id": "2"})
    admin.post(f"/admin/commandes/{commande['id']}/statut", data={"statut": "prete"})
    html = admin.get(f"/suivi/{jeton}").get_data(as_text=True)
    assert "En route" in html and "Ibrahima Fall" in html
    assert admin.get(f"/suivi/{jeton}/etat").get_json()["statut"] == "prete"


def test_suivi_jeton_inconnu(client):
    assert client.get("/suivi/" + "0" * 32).status_code == 404
    assert client.get("/suivi/pas-un-jeton").status_code == 404


def test_whatsapp_selon_le_statut(admin):
    commander(admin, quantite_1="1")
    html = admin.get("/admin/commandes").get_data(as_text=True)
    assert "Prévenir : « Nouvelle »" in html and "/suivi/" in html


# ----- Avis vérifiés et réponses -----

def test_avis_verifie_depuis_la_commande(client):
    commander(client, quantite_1="1")
    jeton = derniere_commande()["jeton_facture"]
    formulaire = client.get(f"/avis?commande={jeton}").get_data(as_text=True)
    assert 'value="Awa Diop"' in formulaire and "Commande vérifiée" in formulaire
    client.post("/avis", data={**CLIENT, "plat": "1", "note_plat": "5", "commentaire": "Excellent", "commande": jeton})
    client.post("/avis", data={"nom_client": "Inconnu", "telephone": "77 000 00 00", "plat": "1", "note_plat": "4"})
    avis = requete("SELECT nom_client, commande_id FROM avis ORDER BY id")
    assert avis[0]["commande_id"] is not None and avis[1]["commande_id"] is None
    assert client.get("/avis").get_data(as_text=True).count("Commande vérifiée") == 1


def test_reponse_du_restaurant(admin):
    admin.post("/avis", data={**CLIENT, "plat": "1", "note_plat": "4"})
    id_avis = requete("SELECT id FROM avis")[0]["id"]
    admin.post(f"/admin/avis/{id_avis}/reponse", data={"reponse": "Merci Awa, à bientôt !"})
    assert "Merci Awa, à bientôt !" in admin.get("/avis").get_data(as_text=True)
    admin.post(f"/admin/avis/{id_avis}/reponse", data={"reponse": ""})
    assert requete("SELECT reponse FROM avis")[0]["reponse"] is None
    assert admin.post("/admin/avis/999/reponse", data={"reponse": "x"}).status_code == 404


# ----- Cuisine, statistiques, clients -----

def test_ecran_cuisine(admin):
    commander(admin, quantite_1="2", quantite_5="1")
    html = admin.get("/admin/cuisine").get_data(as_text=True)
    assert "Thiéboudienne" in html and "Lancer la préparation" in html and "Bissap" in html


def test_statistiques(admin):
    commander(admin, quantite_1="2")
    livrer(admin, zone="Ouakam", quantite_2="2")
    html = admin.get("/admin/statistiques").get_data(as_text=True)
    assert "Thiéboudienne" in html and "Ouakam" in html
    assert application.lire_statistiques_ventes(7)["commandes"] == 2


def test_fiche_client(admin):
    commander(admin, quantite_1="1")
    livrer(admin, quantite_1="2", telephone="+221 77 123 45 67", repere="Près de la pharmacie")
    liste = admin.get("/admin/clients").get_data(as_text=True)
    assert "Awa Diop" in liste and "Habitué" in liste
    fiche = admin.get("/admin/clients/771234567").get_data(as_text=True)
    assert "Près de la pharmacie" in fiche and "2/10" in fiche
    assert admin.get("/admin/clients/999999999").status_code == 404


# ----- Page des livreurs -----

def jeton_livreur(id_livreur):
    return requete("SELECT jeton FROM livreurs WHERE id = %s", (id_livreur,))[0]["jeton"]


def test_page_livreur(admin):
    livrer(admin, quantite_1="2", repere="Portail bleu")
    id_commande = derniere_commande()["id"]
    admin.post(f"/admin/commandes/{id_commande}/livreur", data={"livreur_id": "2"})
    jeton = jeton_livreur(2)
    assert "Portail bleu" in admin.get(f"/livreur/{jeton}").get_data(as_text=True)
    assert "Portail bleu" not in admin.get(f"/livreur/{jeton_livreur(1)}").get_data(as_text=True)
    assert admin.get("/livreur/" + "0" * 32).status_code == 404

    # Un autre livreur ne peut pas toucher à cette course
    assert admin.post(f"/livreur/{jeton_livreur(1)}/courses/{id_commande}", data={"action": "livree"}).status_code == 404

    admin.post(f"/livreur/{jeton}/courses/{id_commande}", data={"action": "en_route"})
    assert derniere_commande()["statut"] == "prete"
    # Livrée sans dire comment le client a payé : refusé
    admin.post(f"/livreur/{jeton}/courses/{id_commande}", data={"action": "livree"})
    assert derniere_commande()["statut"] == "prete"
    admin.post(f"/livreur/{jeton}/courses/{id_commande}", data={"action": "livree", "paiement": "especes"})
    commande = derniere_commande()
    assert commande["statut"] == "livree" and commande["payee"] and commande["paiement"] == "especes"
    assert application.format_fcfa(6000) in admin.get(f"/livreur/{jeton}").get_data(as_text=True)    # espèces à rendre


def test_lien_de_la_page_livreur_dans_la_gestion(admin):
    html = admin.get("/admin/livraisons").get_data(as_text=True)
    assert f"/livreur/{jeton_livreur(1)}" in html and "Lui envoyer le lien" in html


# ----- Position du livreur en direct -----

def test_position_du_livreur_en_direct(admin, monkeypatch):
    livrer(admin, quantite_1="2", latitude="14.7100", longitude="-17.4700")
    commande = derniere_commande()
    admin.post(f"/admin/commandes/{commande['id']}/livreur", data={"livreur_id": "2"})
    jeton = jeton_livreur(2)
    adresse = f"/livreur/{jeton}/position"
    position = {"latitude": 14.6900, "longitude": -17.4500}

    # Pas encore en route : sa position n'est pas enregistrée
    assert admin.post(adresse, json=position).status_code == 409
    assert "data-partage-position" not in admin.get(f"/livreur/{jeton}").get_data(as_text=True)

    admin.post(f"/livreur/{jeton}/courses/{commande['id']}", data={"action": "en_route"})
    assert "data-partage-position" in admin.get(f"/livreur/{jeton}").get_data(as_text=True)
    assert admin.post(adresse, json={"latitude": 48.85, "longitude": 2.35}).status_code == 400   # Paris
    assert admin.post(adresse, json={"latitude": None, "longitude": "x"}).status_code == 400
    assert admin.post("/livreur/" + "0" * 32 + "/position", json=position).status_code == 404
    assert admin.post(adresse, json=position).status_code == 200

    # Le client voit le livreur sur sa carte, avec la distance jusqu'à chez lui
    suivi = f"/suivi/{commande['jeton_facture']}"
    etat = admin.get(suivi + "/etat").get_json()
    assert etat["livreur"]["lat"] == 14.69 and etat["livreur"]["km"] > 0
    html = admin.get(suivi).get_data(as_text=True)
    assert 'id="carte-suivi"' in html and "de chez vous" in html
    assert "GPS en direct" in admin.get("/admin/livraisons").get_data(as_text=True)

    # Plus de nouvelles depuis 6 minutes : la position n'est plus montrée
    plus_tard = application.maintenant() + application.POSITION_FRAICHE + application.timedelta(minutes=1)
    monkeypatch.setattr(application, "maintenant", lambda: plus_tard)
    assert admin.get(suivi + "/etat").get_json()["livreur"] is None
    assert "dès que son téléphone partagera" in admin.get(suivi).get_data(as_text=True)
