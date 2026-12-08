"""Les alertes de nouvelles commandes et réservations (/admin/nouveautes)."""
from conftest import requete


def nouvelle_commande():
    requete("INSERT INTO commandes (nom_client, telephone, mode, total) VALUES ('Awa', '770000000', 'emporter', 2500)")


def nouvelle_reservation():
    requete("INSERT INTO reservations (nom_client, telephone, date_reservation, heure, personnes) "
            "VALUES ('Moussa', '770000000', CURRENT_DATE + 1, '20:00', 2)")


def test_reservee_a_la_gestion(client):
    assert client.get("/admin/nouveautes").status_code == 401


def test_premiere_visite_rien_de_nouveau(admin):
    nouvelle_commande()
    etat = admin.get("/admin/nouveautes").get_json()
    assert etat["nouvelles_commandes"] == 0 and etat["derniere_commande"] == 1


def test_compte_ce_qui_est_arrive_depuis_le_dernier_vu(admin):
    nouvelle_commande()
    nouvelle_commande()
    nouvelle_commande()
    nouvelle_reservation()
    reponse = admin.get("/admin/nouveautes?commande=1&reservation=0")
    assert reponse.headers["Cache-Control"] == "no-store"
    assert reponse.get_json() == {"derniere_commande": 3, "nouvelles_commandes": 2,
                                  "derniere_reservation": 1, "nouvelles_reservations": 1}


def test_le_script_d_alerte_est_sur_les_pages_de_gestion(admin, client):
    html = admin.get("/admin").get_data(as_text=True)
    assert "alertes.js" in html and 'data-url="/admin/nouveautes"' in html
    assert client.get("/static/alertes.js").status_code == 200
