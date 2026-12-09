"""Le côté clients : pages, commande, facture, réservation, avis."""
from datetime import date, timedelta

import pytest

import app as application
from conftest import requete


@pytest.mark.parametrize("adresse", ["/", "/menu", "/menu?q=YASSA", "/notre-histoire", "/commander", "/reserver", "/avis"])
def test_les_pages_s_affichent(client, adresse):
    assert client.get(adresse).status_code == 200


def test_page_inconnue_donne_404(client):
    assert client.get("/page-qui-n-existe-pas").status_code == 404


def test_navigation_sans_onglets_commander_contact_histoire(client):
    nav = client.get("/menu").get_data(as_text=True).split('id="nav-principale"')[1].split("</nav>")[0]
    assert ">Commander<" not in nav and ">Contact<" not in nav and ">Notre histoire<" not in nav
    assert ">Menu<" in nav and ">Avis<" in nav


def test_recherche_ignore_les_majuscules(client):
    html = client.get("/menu?q=YASSA").get_data(as_text=True)
    assert "Yassa poulet" in html and "Mafé" not in html


def commander(client, **modifs):
    formulaire = {"quantite_1": "2", "quantite_2": "1", "nom_client": "Awa Diop", "telephone": "77 123 45 67",
                  "mode": "livraison", "paiement": "wave", "adresse": "Rue 10, Mermoz", "zone": "Mermoz"}
    formulaire.update(modifs)
    return client.post("/commander", data=formulaire)


def test_commande_enregistree_au_prix_apres_promotion(client):
    assert commander(client).status_code == 302
    commande = requete("SELECT * FROM commandes")[0]
    # Thiéboudienne 2500 × 2 + Yassa 2000 − 10 % = 5000 + 1800, + 1000 de livraison à Mermoz
    assert commande["total"] == 7800 and commande["frais_livraison"] == 1000
    assert commande["statut"] == "nouvelle" and commande["mode"] == "livraison"
    lignes = requete("SELECT nom_plat, prix_unitaire, quantite FROM lignes_commande ORDER BY id")
    assert [(l["nom_plat"], l["prix_unitaire"], l["quantite"]) for l in lignes] == [
        ("Thiéboudienne", 2500, 2), ("Yassa poulet", 1800, 1)]


def test_facture_accessible_par_son_jeton_seulement(client):
    commander(client)
    jeton = requete("SELECT jeton_facture FROM commandes")[0]["jeton_facture"]
    assert client.get(f"/facture/{jeton}").status_code == 200
    assert client.get("/facture/" + "0" * 32).status_code == 404


def test_commande_refusee_sans_plat(client):
    assert commander(client, quantite_1="0", quantite_2="0").status_code == 200
    assert requete("SELECT COUNT(*) AS n FROM commandes")[0]["n"] == 0


def prochain_jour_ouvert():
    jour = date.today() + timedelta(days=1)
    while jour.weekday() not in application.JOURS_OUVERTS:
        jour += timedelta(days=1)
    return jour


def reserver(client, personnes):
    return client.post("/reserver", data={
        "date_reservation": prochain_jour_ouvert().isoformat(), "heure": "20:00", "personnes": str(personnes),
        "nom_client": "Moussa Fall", "telephone": "77 000 11 22", "message": ""})


def test_reservation_puis_creneau_plein(client):
    assert reserver(client, 10).status_code == 302
    assert reserver(client, 10).status_code == 302
    assert reserver(client, 10).status_code == 302          # 30 couverts : le créneau est plein
    assert reserver(client, 1).status_code == 200            # refusée, le formulaire se réaffiche
    assert requete("SELECT SUM(personnes) AS n FROM reservations")[0]["n"] == application.CAPACITE_PAR_CRENEAU


def test_avis_publie_tout_de_suite_sans_relecture(client):
    reponse = client.post("/avis", data={"nom_client": "Ndeye Sarr", "telephone": "77 555 66 77", "zone": "Mermoz",
                                         "plat": "1", "note_plat": "5", "note_livraison": "4", "commentaire": "Délicieux"})
    assert reponse.status_code == 302
    avis = requete("SELECT * FROM avis")[0]
    assert avis["publie"] is True and avis["a_la_une"] is False
    assert "Délicieux" in client.get("/avis").get_data(as_text=True)


def test_avis_robot_ignore(client):
    client.post("/avis", data={"nom_client": "Robot", "telephone": "770000000", "plat": "1", "note_plat": "5",
                               "site_web": "http://spam.example"})
    assert requete("SELECT COUNT(*) AS n FROM avis")[0]["n"] == 0


def test_histoire_accessible_depuis_l_accueil(client):
    accueil = client.get("/").get_data(as_text=True)
    assert '<p class="surtitre">Notre histoire</p>' in accueil
    assert 'href="/notre-histoire"' in accueil


def test_facture_vue_par_un_client_sans_boutons_de_gestion(client):
    commander(client)
    jeton = requete("SELECT jeton_facture FROM commandes")[0]["jeton_facture"]
    html = client.get(f"/facture/{jeton}").get_data(as_text=True)
    assert "Retour au site" in html
    assert "/admin" not in html and "Envoyer au client" not in html


def test_pied_de_page_sans_liens_repetes(client):
    pied = client.get("/").get_data(as_text=True).split('<footer class="pied"')[1].split("</footer>")[0]
    assert 'href="/menu"' not in pied and 'href="/avis"' not in pied and 'href="/reserver"' not in pied


def test_application_installable(client):
    manifeste = client.get("/manifest.webmanifest")
    assert manifeste.status_code == 200 and manifeste.get_json()["display"] == "standalone"
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and "javascript" in sw.mimetype
    assert client.get("/hors-ligne").status_code == 200
    for icone in ("icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png"):
        assert client.get(f"/static/icons/{icone}").status_code == 200
    accueil = client.get("/").get_data(as_text=True)
    assert 'rel="manifest"' in accueil and 'class="barre-onglets"' in accueil


def test_commander_sans_onglets_mais_avec_barre_de_validation(client):
    html = client.get("/commander").get_data(as_text=True)
    assert 'class="barre-onglets"' not in html and 'class="barre-validation"' in html



def test_livraison_avec_repere_et_position_gps(client):
    # Position à Ouakam, adresse sans quartier reconnu : la zone vient du GPS
    assert commander(client, adresse="Villa 12", zone="", repere="Près de la station Total, portail bleu",
                     latitude="14.7241", longitude="-17.4921").status_code == 302
    commande = requete("SELECT zone, repere, latitude, longitude FROM commandes")[0]
    assert commande == {"zone": "Ouakam", "repere": "Près de la station Total, portail bleu",
                        "latitude": 14.7241, "longitude": -17.4921}


def test_position_hors_de_dakar_ignoree(client):
    commander(client, latitude="48.8566", longitude="2.3522")      # Paris
    commande = requete("SELECT zone, latitude, longitude FROM commandes")[0]
    assert commande["latitude"] is None and commande["longitude"] is None
    assert commande["zone"] == "Mermoz"                              # zone choisie dans le formulaire


def test_zone_reconnue_dans_le_repere(client):
    commander(client, adresse="Villa 12", zone="", repere="derrière le marché de Yoff")
    assert requete("SELECT zone FROM commandes")[0]["zone"] == "Yoff"


def test_emporter_ne_garde_ni_repere_ni_position(client):
    commander(client, mode="emporter", paiement="especes", repere="x", latitude="14.72", longitude="-17.49")
    assert requete("SELECT repere, latitude FROM commandes")[0] == {"repere": None, "latitude": None}


def test_facture_affiche_le_repere(client):
    commander(client, repere="Immeuble jaune")
    jeton = requete("SELECT jeton_facture FROM commandes")[0]["jeton_facture"]
    assert "Repère : Immeuble jaune" in client.get(f"/facture/{jeton}").get_data(as_text=True)
