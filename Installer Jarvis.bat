@echo off
chcp 65001 >nul
title Installation de Jarvis
echo.
echo   Installation de Jarvis
echo.
echo   Aucun reglage de Windows n'est modifie. Pas besoin d'etre administrateur.
echo   Tout est ecrit en clair dans ce fichier : vous pouvez le donner a Claude pour qu'il vous l'explique.
echo.
set "JARVIS_TMP=%TEMP%\jarvis-installation"
set "JARVIS_FICHIER=%~f0"
echo   Preparation : Python, 15 Mo...
powershell -NoProfile -Command "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = 'Tls12'; try { $t = $env:JARVIS_TMP; if (Test-Path -LiteralPath $t) { Remove-Item -LiteralPath $t -Recurse -Force }; [void](New-Item -ItemType Directory -Path $t); $x = [IO.File]::ReadAllText($env:JARVIS_FICHIER, [Text.Encoding]::UTF8) -split '(?m)^#=== '; foreach ($m in ($x | Select-Object -Skip 1)) { $n, $c = $m -split '\r?\n', 2; [IO.File]::WriteAllText([IO.Path]::Combine($t, $n.Trim()), $c) }; $z = [IO.Path]::Combine($t, 'python.zip'); Invoke-WebRequest -UseBasicParsing -Uri 'https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg' -OutFile $z; if ((Get-FileHash -LiteralPath $z -Algorithm SHA256).Hash -ne 'DCE409744B088F94C6E37BA41F8100C384C27E029E843237364C602D30D475E5') { throw 'le fichier Python recu n est pas le bon' }; Expand-Archive -LiteralPath $z -DestinationPath ([IO.Path]::Combine($t, 'python')) } catch { Write-Host ('  Erreur : ' + $_.Exception.Message); exit 1 }"
if errorlevel 1 goto rate
"%JARVIS_TMP%\python\tools\python.exe" -X utf8 "%JARVIS_TMP%\installeur.py" %*
set "CODE=%ERRORLEVEL%"
rd /s /q "%JARVIS_TMP%" 2>nul
echo.
if not defined JARVIS_SANS_PAUSE pause
exit /b %CODE%

:rate
echo.
echo   L'installation n'a pas pu commencer. Verifiez votre connexion Internet, puis relancez ce fichier.
if not defined JARVIS_SANS_PAUSE pause
exit /b 1

#=== source.json
{"depot": "Nartebike/Jarvis", "cle": "2011d8c588d345c3e0eb81357bfbd60963340f057f6bed13600ac4937f10c74e"}
#=== maj.py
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
#=== installeur.py
"""L'installateur de vos amis. Il ne change aucun réglage de Windows et ne demande pas les droits d'administrateur :
tout va dans un seul dossier, plus un raccourci sur le Bureau. Pour désinstaller, il suffit de supprimer ce dossier et le raccourci.

Ce qu'il télécharge, et d'où :
- Jarvis, depuis le dépôt GitHub de votre ami (chaque fichier est comparé à une liste signée) ;
- Python, depuis nuget.org, le dépôt officiel utilisé par la fondation Python (fait par le début du fichier .bat) ;
- si vous dites oui, les voix (github.com/kyutai-labs et huggingface.co) et l'IA locale (github.com/ollama et ollama.com).
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path[:0] = [str(ICI), str(ICI.parent / "noyau")]
import maj  # noqa: E402

OLLAMA = ("https://github.com/ollama/ollama/releases/download/v0.40.25/ollama-windows-amd64.zip", "200af8fb0c11526e1f35fff6302edd18908e571da77d30a228eeed49a73b0ec1")
MODELE, SERVEUR_IA = "qwen3.5:9b", "http://127.0.0.1:11434"
LANCEUR = r"""@echo off
chcp 65001 >nul
title Jarvis
cd /d "%~dp0"
set "JARVIS_HOME=%~dp0donnees"
if not exist "jarvis-pc\jarvis.py" if exist "jarvis-pc.avant\jarvis.py" ren "jarvis-pc.avant" "jarvis-pc"
if exist "Ollama\ollama.exe" call :ollama
"python\python.exe" -X utf8 "jarvis-pc\jarvis.py" %*
if not errorlevel 1 exit /b
echo.
echo Jarvis s'est arrete a cause d'une erreur. Le texte ci-dessus aide a la trouver : montrez-le a Claude.
if not exist "jarvis-pc.avant\jarvis.py" goto fin
choice /c ON /m "Revenir a la version d'avant"
if errorlevel 2 goto fin
if exist "jarvis-pc.panne" rd /s /q "jarvis-pc.panne"
ren "jarvis-pc" "jarvis-pc.panne"
ren "jarvis-pc.avant" "jarvis-pc"
echo C'est fait. Vos donnees n'ont pas change. Relancez Jarvis.
:fin
pause
exit /b

:ollama
set "OLLAMA_MODELS=%~dp0modeles"
curl -s -m 2 http://127.0.0.1:11434/api/version >nul 2>&1 && exit /b
start "Ollama" /min "%~dp0Ollama\ollama.exe" serve
exit /b
"""
VOIX = r"""@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "JARVIS_HOME=%~dp0donnees"
"python\python.exe" -X utf8 "jarvis-pc\jarvis.py" --installer-voix
pause
"""


def dire(texte: str = "") -> None:
    print("  " + texte.replace("\n", "\n  "), flush=True)


def question(texte: str, choix: str, defaut: str) -> str:
    while True:
        try:
            r = input(f"  {texte} ").strip().lower() or defaut
        except EOFError:
            return defaut
        if r[:1] in choix:
            return r[0]


def avancer(quoi: str, fait: int) -> None:
    print(f"\r  {quoi} : {fait >> 20} Mo   ", end="", flush=True)


def refus(d: Path) -> str:
    """Pourquoi Jarvis ne peut pas aller dans ce dossier ; vide si tout va bien."""
    d, e = Path(os.path.abspath(d)), os.environ.get
    if d == Path(d.anchor):
        return "Choisissez un dossier, pas un disque entier (par exemple D:\\Jarvis)."
    if re.search(r'[%!&^"<>|]', str(d)) or len(str(d)) > 120:
        return "Ce chemin est trop long, ou contient un signe que Windows gère mal (% ! & ^)."
    for p in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA", "OneDrive"):
        if e(p) and os.path.normcase(d).startswith(os.path.normcase(e(p))):
            return "Ce dossier est réservé à Windows, à ses programmes ou à OneDrive. Choisissez-en un autre."
    if d.exists() and any(d.iterdir()) and not (d / "jarvis-pc").exists():
        return "Ce dossier contient déjà autre chose. Choisissez un dossier vide ou nouveau."
    try:
        d.mkdir(parents=True, exist_ok=True)
        (d / "essai.tmp").write_text("x")
        (d / "essai.tmp").unlink()
    except OSError:
        return "Je n'ai pas le droit d'écrire dans ce dossier."
    return "Il faut au moins 1 Go libre." if shutil.disk_usage(d).free < 10**9 else ""


def choisir(donne: str) -> Path:
    propose = Path.home() / "Jarvis"
    while True:
        r = donne
        if not r:
            dire(f"Où installer Jarvis ? Appuyez sur Entrée pour {propose}")
            try:
                r = input("  ou tapez un autre dossier : ").strip().strip('"')
            except EOFError:
                r = ""
        d = Path(os.path.expandvars(r)) if r else propose
        if not (raison := refus(d) if d.is_absolute() else "Donnez le chemin entier, par exemple D:\\Jarvis."):
            return Path(os.path.abspath(d))
        dire(raison)
        if donne:
            raise SystemExit(1)


def carte_graphique() -> int:
    """La mémoire, en Go, de la meilleure carte NVIDIA. Lecture seule."""
    try:
        s = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=0x08000000).stdout
        return max((round(int(x) / 1024) for x in s.split() if x.isdigit()), default=0)
    except (OSError, subprocess.SubprocessError):
        return 0


def installer_jarvis(source: maj.Source, v: dict, d: Path) -> None:
    appli, neuf = d / "jarvis-pc", d / "jarvis-pc.nouveau"
    dire(f"Téléchargement de Jarvis, version {v['version']}…")
    maj.preparer(source, v, neuf, appli if appli.exists() else None, avancer)
    print()
    if not (d / "python" / "python.exe").exists():
        shutil.rmtree(d / "python", ignore_errors=True)
        shutil.copytree(sys.base_prefix, d / "python")
    maj.essayer(neuf)
    if appli.exists():
        maj.remplacer(appli, neuf)
    else:
        neuf.rename(appli)
    (d / "donnees").mkdir(exist_ok=True)
    (d / "Lancer Jarvis.bat").write_bytes(LANCEUR.replace("\n", "\r\n").encode())
    (d / "installer_les_voix.bat").write_bytes(VOIX.replace("\n", "\r\n").encode())
    if (guide := appli / "partage" / "Guide pour Claude.md").exists():
        shutil.copy2(guide, d / guide.name)


def raccourci(d: Path) -> None:
    code = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'), 'Jarvis.lnk')); $s.TargetPath = [IO.Path]::Combine($env:JARVIS_DOSSIER, 'Lancer Jarvis.bat'); "
            "$s.WorkingDirectory = $env:JARVIS_DOSSIER; $s.WindowStyle = 7; $s.IconLocation = [IO.Path]::Combine($env:JARVIS_DOSSIER, 'jarvis-pc\\web\\icone.ico'); $s.Save()")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", code], env={**os.environ, "JARVIS_DOSSIER": str(d)}, capture_output=True, timeout=60)
    dire("Un raccourci « Jarvis » est sur le Bureau." if not r.returncode else "Le raccourci n'a pas pu être créé : ouvrez « Lancer Jarvis.bat » dans le dossier.")


def ia_en_marche() -> bool:
    try:
        return urllib.request.urlopen(SERVEUR_IA + "/api/version", timeout=2).status == 200
    except OSError:
        return False


def installer_ia(d: Path) -> bool:
    """L'IA locale, rangée dans le dossier de Jarvis. Si Ollama tourne déjà sur ce PC, c'est lui qui sert."""
    if shutil.disk_usage(d).free < 14 * 10**9:
        dire("Il faut 14 Go libres pour l'IA sur ce PC.")
        return False
    serveur = None
    try:
        if not ia_en_marche():
            if not (d / "Ollama" / "ollama.exe").exists():
                archive, h, n = d / "ollama.zip", hashlib.sha256(), 0
                with urllib.request.urlopen(OLLAMA[0], timeout=60, context=maj.certificats()) as r, archive.open("wb") as f:
                    while morceau := r.read(1 << 20):
                        f.write(morceau)
                        h.update(morceau)
                        avancer("moteur de l'IA (1 700 Mo)", n := n + len(morceau))
                print()
                if h.hexdigest() != OLLAMA[1]:
                    archive.unlink()
                    dire("Le fichier reçu n'est pas le bon : je ne l'installe pas.")
                    return False
                with zipfile.ZipFile(archive) as z:
                    z.extractall(d / "Ollama")
                archive.unlink()
            serveur = subprocess.Popen([str(d / "Ollama" / "ollama.exe"), "serve"], env={**os.environ, "OLLAMA_MODELS": str(d / "modeles")}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
            for _ in range(60):
                if ia_en_marche():
                    break
                time.sleep(.5)
        q = urllib.request.Request(SERVEUR_IA + "/api/pull", json.dumps({"model": MODELE}).encode(), {"content-type": "application/json"})
        fini = False
        with urllib.request.urlopen(q, timeout=120) as r:
            for ligne in r:
                x = json.loads(ligne)
                if x.get("error"):
                    raise ValueError(x["error"])
                if x.get("total"):
                    avancer(f"IA {MODELE} ({x['total'] >> 20} Mo)", x.get("completed") or 0)
                fini = fini or x.get("status") == "success"
        print()
        return fini
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print()
        dire(f"L'IA n'a pas pu être installée ({e}).")
        return False
    finally:
        if serveur:
            serveur.terminate()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dossier", default="")
    p.add_argument("--ia", choices=("cle", "pc", "plus-tard"))
    p.add_argument("--voix", choices=("oui", "non"))
    p.add_argument("--sans-raccourci", action="store_true")
    p.add_argument("--ne-pas-ouvrir", action="store_true")
    o = p.parse_args()
    if sys.getwindowsversion().build < 17763 or ctypes.sizeof(ctypes.c_void_p) != 8:
        dire("Il faut Windows 10 (2018 ou plus récent) ou Windows 11, en 64 bits.")
        return 1
    try:
        s = json.loads((ICI / "source.json").read_text("utf-8"))
        source = maj.Source(s["depot"], s["cle"])
        v = source.derniere(20)
        d = choisir(o.dossier)
        installer_jarvis(source, v, d)
    except (maj.MajImpossible, OSError) as e:
        print()
        dire(f"Installation arrêtée : {e}")
        return 1
    if not o.sans_raccourci:
        raccourci(d)

    reglages = d / "donnees" / "reglages.json"
    r = json.loads(reglages.read_text("utf-8")) if reglages.exists() else {}
    if not r.get("fournisseur"):
        go, ia = carte_graphique(), o.ia
        dire()
        if not ia and go >= 8:
            dire(f"Le cerveau de Jarvis. Votre carte graphique a {go} Go : l'IA peut tourner sur ce PC.\n1. Sur ce PC : gratuit, privé, sans compte (9 Go à télécharger)\n2. Par Internet, avec une clé gratuite de Google (compte Google, 18 ans et plus)")
            ia = "pc" if question("Votre choix [1] :", "12", "1") == "1" else "cle"
        if ia == "pc" and installer_ia(d):
            reglages.write_text(json.dumps({**r, "fournisseur": "ollama", "modeles": {**r.get("modeles", {}), "ollama": MODELE}}, ensure_ascii=False, indent=2), "utf-8")
        elif ia != "plus-tard":
            dire("Le cerveau de Jarvis : une clé gratuite de Google (Gemini). Il faut un compte Google et avoir 18 ans.\nVotre abonnement Claude, gratuit ou payant, ne peut pas servir de clé : c'est un service à part.\n"
                 "1. Une page va s'ouvrir : cliquez sur « Créer une clé API », puis copiez la clé.\n2. Dans Jarvis : Réglages > Cerveau > IA : Gemini, collez la clé, puis Relier.\nCette clé est personnelle : ne l'envoyez à personne, pas même à Claude.")
            if not o.ne_pas_ouvrir and question("Ouvrir la page maintenant ? [O/n]", "on", "o") == "o":
                webbrowser.open("https://aistudio.google.com/apikey")
    if not (d / "voix").exists():
        dire()
        voix = o.voix or ("oui" if question("Installer les voix naturelles ? 3 Go, environ 15 minutes. Sinon, voix de Windows. [O/n]", "on", "o") == "o" else "non")
        if voix == "oui":
            subprocess.call([str(d / "python" / "python.exe"), "-X", "utf8", str(d / "jarvis-pc" / "jarvis.py"), "--installer-voix"], cwd=d, env={**os.environ, "JARVIS_HOME": str(d / "donnees")})
        else:
            dire("Plus tard : ouvrez « installer_les_voix.bat » dans le dossier de Jarvis.")
    dire()
    dire(f"Jarvis est installé dans {d}. Il se mettra à jour tout seul à chaque ouverture (réglable dans Réglages > Version).")
    if not o.ne_pas_ouvrir and question("Ouvrir Jarvis maintenant ? [O/n]", "on", "o") == "o":
        subprocess.Popen(["cmd", "/c", "start", "Jarvis", "/min", str(d / "Lancer Jarvis.bat")], cwd=d)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n  Installation interrompue. Vous pouvez la relancer quand vous voulez.")
        raise SystemExit(1)
