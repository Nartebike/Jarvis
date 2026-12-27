"""Mises à jour : chez vos amis, Jarvis se met à jour tout seul à l'ouverture, depuis la version que vous avez publiée.

- `version.json` porte la liste des fichiers et leurs empreintes, signées avec votre clé. Sans la bonne signature, rien n'est installé :
  même quelqu'un qui prendrait votre compte GitHub ne pourrait pas envoyer un faux Jarvis à vos amis.
- La nouvelle version est préparée et essayée à côté. L'ancienne n'est remplacée que si l'essai réussit, et elle est gardée.
- Les données (mémoire, clés, réglages) sont dans un autre dossier : une mise à jour n'y touche pas.
- Sans Internet, ou si quoi que ce soit cloche, Jarvis s'ouvre avec la version en place.

Chez vous, le dossier est suivi par Git : c'est la version de travail, elle ne se met jamais à jour toute seule.
Ce fichier sert aussi à l'installateur : il ne dépend d'aucun autre.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from functools import cache
from pathlib import Path, PurePosixPath

APPLI = Path(__file__).resolve().parent.parent
MAX_TELECHARGE = 600 * 2**20


class MajImpossible(Exception):
    """Message prêt à afficher."""


@cache
def certificats() -> ssl.SSLContext:
    """Les autorités de confiance de Windows, sans les périmées : Python s'y perd et refuse alors des sites sains."""
    if not hasattr(ssl, "enum_certificates"):
        return ssl.create_default_context()
    bons = b""
    for magasin in ("CA", "ROOT"):
        for der, genre, usage in ssl.enum_certificates(magasin):
            if genre == "x509_asn" and (usage is True or ssl.Purpose.SERVER_AUTH.oid in usage):
                seul = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                try:
                    seul.load_verify_locations(cadata=der)
                except ssl.SSLError:
                    continue
                if any(ssl.cert_time_to_seconds(x["notAfter"]) > time.time() for x in seul.get_ca_certs()):
                    bons += der
    return ssl.create_default_context(cadata=bons) if bons else ssl.create_default_context()


# --- signature Ed25519 (RFC 8032), en Python seul : vos amis n'ont aucune bibliothèque à installer
_P, _L = 2**255 - 19, 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, -1, _P) % _P


def _plus(a, b):
    p, q = (a[1] - a[0]) * (b[1] - b[0]) % _P, (a[1] + a[0]) * (b[1] + b[0]) % _P
    r, s = 2 * a[3] * b[3] * _D % _P, 2 * a[2] * b[2] % _P
    e, f, g, h = q - p, s - r, s + r, q + p
    return e * f % _P, g * h % _P, f * g % _P, e * h % _P


def _fois(n: int, a):
    r = (0, 1, 1, 0)
    while n:
        if n & 1:
            r = _plus(r, a)
        a, n = _plus(a, a), n >> 1
    return r


def _x(y: int, signe: int) -> int | None:
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, -1, _P) % _P
    if not x2:
        return None if signe else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P:
        x = x * pow(2, (_P - 1) // 4, _P) % _P
    if (x * x - x2) % _P:
        return None
    return _P - x if (x & 1) != signe else x


_GY = 4 * pow(5, -1, _P) % _P
_G = (_x(_GY, 0), _GY, 1, _x(_GY, 0) * _GY % _P)


def _ranger(a) -> bytes:
    z = pow(a[2], -1, _P)
    return (a[1] * z % _P | (a[0] * z % _P & 1) << 255).to_bytes(32, "little")


def _lire_point(b: bytes):
    y = int.from_bytes(b, "little")
    signe, y = y >> 255, y & (1 << 255) - 1
    x = _x(y, signe)
    return None if x is None else (x, y, 1, x * y % _P)


def _h(*morceaux: bytes) -> int:
    return int.from_bytes(hashlib.sha512(b"".join(morceaux)).digest(), "little")


def _secret(graine: bytes) -> tuple[int, bytes]:
    h = hashlib.sha512(graine).digest()
    return int.from_bytes(h[:32], "little") & (1 << 254) - 8 | 1 << 254, h[32:]


def cle_publique(graine: bytes) -> bytes:
    return _ranger(_fois(_secret(graine)[0], _G))


def signer(graine: bytes, message: bytes) -> bytes:
    a, prefixe = _secret(graine)
    r = _h(prefixe, message) % _L
    rr = _ranger(_fois(r, _G))
    return rr + ((r + _h(rr, _ranger(_fois(a, _G)), message) % _L * a) % _L).to_bytes(32, "little")


def signature_ok(publique: bytes, message: bytes, signature: bytes) -> bool:
    if len(publique) != 32 or len(signature) != 64:
        return False
    a, r, s = _lire_point(publique), _lire_point(signature[:32]), int.from_bytes(signature[32:], "little")
    if a is None or r is None or s >= _L:
        return False
    g, d = _fois(s, _G), _plus(r, _fois(_h(signature[:32], publique, message) % _L, a))
    return (g[0] * d[2] - d[0] * g[2]) % _P == 0 and (g[1] * d[2] - d[1] * g[2]) % _P == 0


# --- d'où viennent les versions
class Source:
    """L'endroit où vous publiez. depot : « compte/nom » sur GitHub ; une adresse de ce PC sert aux essais."""

    def __init__(self, depot: str, cle: str):
        self.depot, self.cle = depot, bytes.fromhex(cle)
        if not (re.fullmatch(r"[\w.-]+/[\w.-]+", depot) or re.fullmatch(r"http://127\.0\.0\.1:\d+", depot)):
            raise MajImpossible("L'adresse des mises à jour n'est pas valable.")

    @classmethod
    def lire(cls, appli: Path = APPLI) -> Source | None:
        try:
            d = json.loads((appli / "partage" / "source.json").read_text("utf-8"))
            return cls(d["depot"], d["cle"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def adresse(self, quoi: str) -> str:
        if self.depot.startswith("http://"):
            return f"{self.depot}/{quoi}"
        if quoi == "version.json":
            return f"https://raw.githubusercontent.com/{self.depot}/main/version.json"
        return f"https://codeload.github.com/{self.depot}/zip/refs/tags/{quoi}"

    def telecharger(self, quoi: str, patience: float, avancer=lambda fait: None, limite: int = MAX_TELECHARGE) -> bytes:
        try:
            with urllib.request.urlopen(urllib.request.Request(self.adresse(quoi), headers={"User-Agent": "jarvis-pc"}), timeout=patience, context=certificats()) as r:
                res = bytearray()
                while morceau := r.read(1 << 18):
                    res += morceau
                    if len(res) > limite:
                        raise MajImpossible("Le fichier reçu est anormalement gros : je l'ai refusé.")
                    avancer(len(res))
                return bytes(res)
        except (OSError, ValueError) as e:
            raise MajImpossible(f"Je n'ai pas pu joindre les mises à jour ({getattr(e, 'reason', e)}).") from None

    def derniere(self, patience: float = 5) -> dict:
        """La dernière version publiée. Le contenu n'est lu qu'une fois la signature vérifiée."""
        return ouvrir_version(self.telecharger("version.json", patience, limite=2**21), self.cle)


def emballer_version(v: dict, graine: bytes) -> bytes:
    contenu = json.dumps(v, ensure_ascii=False, sort_keys=True)
    return json.dumps({"contenu": contenu, "signature": signer(graine, contenu.encode()).hex()}, ensure_ascii=False, indent=1).encode()


def ouvrir_version(octets: bytes, cle: bytes) -> dict:
    try:
        d = json.loads(octets)
        contenu, signature = d["contenu"].encode(), bytes.fromhex(d["signature"])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise MajImpossible("La liste des mises à jour est illisible.") from None
    if not signature_ok(cle, contenu, signature):
        raise MajImpossible("La signature de la mise à jour n'est pas la bonne : je n'installe rien.")
    v = json.loads(contenu)
    for n in [*v["fichiers"], *v["voix"]]:
        p = PurePosixPath(n)
        if p.is_absolute() or ".." in p.parts or not p.parts or re.search(r'[\\:*?"<>|\x00-\x1f]', n) or any(x != x.rstrip(" .") for x in p.parts):
            raise MajImpossible(f"Nom de fichier refusé dans la mise à jour : {n[:60]}")
    return v


# --- préparer, essayer, remplacer
def _empreinte(octets: bytes) -> str:
    return hashlib.sha256(octets).hexdigest()


def _extraire(archive: bytes, attendus: dict, dossier: Path) -> None:
    """N'écrit que les fichiers de la liste signée, et seulement si leur contenu est exactement celui annoncé."""
    try:
        z = zipfile.ZipFile(io.BytesIO(archive))
        dedans = {i.filename.split("/", 1)[1]: i for i in z.infolist() if "/" in i.filename and not i.is_dir()}  # GitHub range tout dans un dossier
        for nom, (sha, taille) in attendus.items():
            i = dedans.get(nom)
            octets = z.read(i) if i and i.file_size == taille else b""
            if not i or _empreinte(octets) != sha:
                raise MajImpossible(f"Le fichier reçu n'est pas le bon ({nom}) : je n'installe rien.")
            cible = dossier / nom
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_bytes(octets)
    except (zipfile.BadZipFile, IndexError, NotImplementedError, RuntimeError):
        raise MajImpossible("L'archive reçue est abîmée : je n'installe rien.") from None


def preparer(source: Source, v: dict, neuf: Path, actuel: Path | None = None, avancer=lambda quoi, fait: None) -> None:
    """Écrit la version v dans le dossier neuf. Les voix, lourdes, sont reprises de la version en place si elles n'ont pas changé."""
    shutil.rmtree(neuf, ignore_errors=True)
    neuf.mkdir(parents=True)
    _extraire(source.telecharger(f"v{v['version']}", 60, lambda n: avancer("programme", n)), v["fichiers"], neuf)
    manquent = {}
    for nom, (sha, taille) in v["voix"].items():
        a = actuel / nom if actuel else None
        if a and a.is_file() and a.stat().st_size == taille and _empreinte(a.read_bytes()) == sha:
            (neuf / nom).parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(a, neuf / nom)  # le même fichier sous deux noms : aucune place perdue
            except OSError:
                shutil.copy2(a, neuf / nom)
        else:
            manquent[nom] = (sha, taille)
    if manquent:
        _extraire(source.telecharger(v["archive_voix"], 60, lambda n: avancer("voix", n)), manquent, neuf)
    if actuel and (ancienne := version(actuel)):  # le caractère de Jarvis est à vous : s'il a été personnalisé, il est gardé
        p = actuel / "personnalite.txt"
        if p.is_file() and _empreinte(p.read_bytes()) != (ancienne["fichiers"].get("personnalite.txt") or [""])[0]:
            shutil.copy2(p, neuf / "personnalite.txt")
    (neuf / "version-installee.json").write_text(json.dumps(v, ensure_ascii=False), "utf-8")


def essayer(neuf: Path) -> None:
    """La nouvelle version démarre-t-elle vraiment ? Elle s'essaie à part, avec des données vides."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        try:
            r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(neuf / "jarvis.py"), "--essai"], cwd=d, env={**os.environ, "JARVIS_HOME": d}, capture_output=True, timeout=60,
                               creationflags=0x08000000 if os.name == "nt" else 0)
        except (OSError, subprocess.SubprocessError):
            raise MajImpossible("La nouvelle version ne démarre pas : je garde l'ancienne.") from None
    if r.returncode or b"essai reussi" not in r.stdout:
        raise MajImpossible("La nouvelle version ne démarre pas : je garde l'ancienne.")


def _renommer(a: Path, b: Path) -> None:
    for k in range(20):  # un antivirus peut tenir un fichier un instant
        try:
            return a.rename(b)
        except PermissionError:
            if k == 19:
                raise
            time.sleep(.25)


def remplacer(appli: Path, neuf: Path) -> None:
    avant = appli.with_name(appli.name + ".avant")
    try:
        shutil.rmtree(avant, ignore_errors=True)
        if avant.exists():
            _renommer(avant, avant.with_name(f"{avant.name}-{int(time.time())}"))
        _renommer(appli, avant)
    except OSError:
        raise MajImpossible("Le dossier de Jarvis est utilisé par un autre programme : la mise à jour attendra la prochaine ouverture.") from None
    try:
        _renommer(neuf, appli)
    except OSError:
        _renommer(avant, appli)
        raise MajImpossible("La mise à jour n'a pas pu être mise en place : l'ancienne version est gardée.") from None


def version(appli: Path = APPLI) -> dict | None:
    """La version publiée qui est installée ici ; None pour votre version de travail."""
    try:
        return json.loads((appli / "version-installee.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


def active(donnees: Path, appli: Path = APPLI) -> bool:
    """Les mises à jour automatiques : jamais sur la version de travail, et seulement si vous ne les avez pas coupées."""
    try:
        coupees = json.loads((donnees / "reglages.json").read_text("utf-8")).get("maj_auto") is False
    except (OSError, ValueError, AttributeError):
        coupees = False
    return not coupees and not (appli / ".git").exists() and version(appli) is not None and Source.lire(appli) is not None


def nouvelle(appli: Path = APPLI) -> dict | None:
    """La version publiée, si elle est plus récente que celle d'ici et n'a pas déjà échoué."""
    v = Source.lire(appli).derniere()
    rate = version(appli.with_name(appli.name + ".panne"))
    return v if v["version"] > max(version(appli)["version"], rate["version"] if rate else 0) else None


def a_l_ouverture(donnees: Path, port: int, dire=print, appli: Path = APPLI) -> bool:
    """Met Jarvis à jour avant son démarrage. Rend True si une nouvelle version est en place."""
    if not active(donnees, appli):
        return False
    with socket.socket() as s:
        s.settimeout(.3)
        if not s.connect_ex(("127.0.0.1", port)):
            return False  # Jarvis tourne déjà : on n'y touche pas
    neuf = appli.with_name(appli.name + ".nouveau")
    try:
        if not (v := nouvelle(appli)):
            return False
        dire(f"Mise à jour de Jarvis vers la version {v['version']}…")
        preparer(Source.lire(appli), v, neuf, appli)
        essayer(neuf)
        remplacer(appli, neuf)
        dire("Mise à jour terminée.")
        return True
    except (MajImpossible, OSError, KeyError, TypeError, ValueError) as e:
        dire(f"Pas de mise à jour cette fois. {e if isinstance(e, MajImpossible) else ''}".strip())
        return False
    finally:
        shutil.rmtree(neuf, ignore_errors=True)
