import os
import ssl
from urllib.parse import urlparse, parse_qs, unquote

import pg8000.dbapi
from dotenv import load_dotenv

load_dotenv()

# Base PostgreSQL (Neon en ligne). Une seule variable : DATABASE_URL, l'adresse donnée par Neon :
#   postgresql://utilisateur:mot_de_passe@ep-xxxx.eu-central-1.aws.neon.tech/neondb?sslmode=require
# pg8000 est écrit entièrement en Python : rien à compiler, il marche partout (Windows, Vercel...).


class CurseurDict:
    """Curseur qui renvoie chaque ligne sous forme de dictionnaire {colonne: valeur}."""

    def __init__(self, curseur):
        self._curseur = curseur

    def execute(self, requete, parametres=()):
        self._curseur.execute(requete, parametres)

    def executemany(self, requete, lignes):
        self._curseur.executemany(requete, lignes)

    def _en_dict(self, ligne):
        if ligne is None:
            return None
        colonnes = [description[0] for description in self._curseur.description]
        return dict(zip(colonnes, ligne))

    def fetchone(self):
        return self._en_dict(self._curseur.fetchone())

    def fetchall(self):
        return [self._en_dict(ligne) for ligne in self._curseur.fetchall()]

    @property
    def rowcount(self):
        return self._curseur.rowcount


class Connexion:
    """Petite enveloppe : connexion.cursor(dictionary=True) donne des lignes en dictionnaires."""

    def __init__(self, connexion):
        self._connexion = connexion
        self.partagee = False      # True : une seule connexion pour toute la page (voir connecter)

    def cursor(self, dictionary=False):
        curseur = self._connexion.cursor()
        return CurseurDict(curseur) if dictionary else curseur

    def commit(self):
        self._connexion.commit()

    def rollback(self):
        self._connexion.rollback()

    def close(self):
        # Connexion partagée : on ne la ferme qu'à la fin de la page (fermer_connexion_partagee)
        if not self.partagee:
            self._connexion.close()

    def fermer_vraiment(self):
        try:
            self._connexion.rollback()   # annule ce qui n'a pas été validé (lectures seules, erreur...)
        finally:
            self._connexion.close()


def connecter():
    """Pendant une page du site, renvoie toujours la même connexion : ouvrir une connexion chiffrée
    coûte plusieurs allers-retours avec Neon, alors qu'une page fait souvent 5 ou 6 requêtes.
    Hors du site (init_db.py, creer_admin.py), renvoie une nouvelle connexion à chaque appel."""
    try:
        from flask import g, has_app_context
    except ImportError:
        has_app_context = lambda: False
    if not has_app_context():
        return ouvrir_connexion()
    if "connexion_bd" not in g:
        g.connexion_bd = ouvrir_connexion()
        g.connexion_bd.partagee = True
    return g.connexion_bd


def fermer_connexion_partagee(_erreur=None):
    """Appelée par Flask à la fin de chaque page."""
    from flask import g
    connexion = g.pop("connexion_bd", None)
    if connexion is not None:
        connexion.fermer_vraiment()


def ouvrir_connexion():
    adresse = os.getenv("DATABASE_URL")
    if not adresse:
        raise RuntimeError("DATABASE_URL est absente (fichier .env ou réglages Vercel).")
    morceaux = urlparse(adresse)
    options = parse_qs(morceaux.query)

    # Chiffrement SSL : obligatoire chez Neon, inutile pour une base sur son propre ordinateur
    mode_ssl = options.get("sslmode", ["disable" if morceaux.hostname in ("localhost", "127.0.0.1") else "require"])[0]
    contexte_ssl = ssl.create_default_context() if mode_ssl != "disable" else None

    connexion = pg8000.dbapi.connect(
        user=unquote(morceaux.username or ""),
        password=unquote(morceaux.password or ""),
        host=morceaux.hostname,
        port=morceaux.port or 5432,
        database=(morceaux.path or "/").lstrip("/") or "postgres",
        ssl_context=contexte_ssl,
        timeout=15,
        # Les heures enregistrées sont celles de Dakar (GMT toute l'année)
        startup_params={"TimeZone": "GMT"},
    )
    return Connexion(connexion)
