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

    def cursor(self, dictionary=False):
        curseur = self._connexion.cursor()
        return CurseurDict(curseur) if dictionary else curseur

    def commit(self):
        self._connexion.commit()

    def rollback(self):
        self._connexion.rollback()

    def close(self):
        self._connexion.close()


def connecter():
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
    )
    return Connexion(connexion)
