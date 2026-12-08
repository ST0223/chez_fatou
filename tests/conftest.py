"""Préparation des tests : une base PostgreSQL vide, remplie par init_db.py, et un client web Flask.

Quelle base ?
- TEST_DATABASE_URL si elle est définie (c'est le cas sur GitHub Actions) ;
- sinon un PostgreSQL intégré (paquet pgserver), lancé dans un dossier temporaire.
⚠️ Jamais la base Neon : les tests effacent tout.
"""
import os
import runpy
import sys
import tempfile
from pathlib import Path

import pytest

PROJET = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJET))


def _adresse_base_de_test():
    adresse = os.getenv("TEST_DATABASE_URL")
    if adresse:
        return adresse
    try:
        import pgserver
    except ImportError:
        pytest.exit("Ni TEST_DATABASE_URL ni pgserver : installez requirements-dev.txt", returncode=1)
    serveur = pgserver.get_server(Path(tempfile.gettempdir()) / "chez_fatou_tests_pg", cleanup_mode="stop")
    serveur.psql("DROP DATABASE IF EXISTS tests_chez_fatou;")
    serveur.psql("CREATE DATABASE tests_chez_fatou;")
    return serveur.get_uri("tests_chez_fatou")


# Les variables doivent exister AVANT d'importer app.py (et elles remplacent celles du fichier .env)
os.environ["DATABASE_URL"] = _adresse_base_de_test()
os.environ["SECRET_KEY"] = "cle-de-test"
os.environ.pop("COOKIE_SECURE", None)

import app as application  # noqa: E402
from db import connecter  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

IDENTIFIANT, MOT_DE_PASSE = "fatou", "motdepasse123"


def requete(sql, parametres=()):
    """Exécute une requête directement dans la base de test et renvoie les lignes (si SELECT)."""
    connexion = connecter()
    curseur = connexion.cursor(dictionary=True)
    curseur.execute(sql, parametres)
    lignes = curseur.fetchall() if curseur._curseur.description else None
    connexion.commit()
    connexion.close()
    return lignes


@pytest.fixture(autouse=True)
def base_neuve():
    """Avant CHAQUE test : base remise à zéro par init_db.py + un compte de gestion."""
    dossier = os.getcwd()
    os.chdir(PROJET)
    try:
        runpy.run_path(str(PROJET / "init_db.py"))
    finally:
        os.chdir(dossier)
    requete("DELETE FROM utilisateurs")
    requete("INSERT INTO utilisateurs (identifiant, mot_de_passe) VALUES (%s, %s)",
            (IDENTIFIANT, generate_password_hash(MOT_DE_PASSE)))


@pytest.fixture
def client():
    application.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    with application.app.test_client() as client:
        yield client


@pytest.fixture
def admin(client):
    """Un client déjà connecté à l'espace de gestion."""
    reponse = client.post("/admin/connexion", data={"identifiant": IDENTIFIANT, "mot_de_passe": MOT_DE_PASSE})
    assert reponse.status_code == 302
    return client
