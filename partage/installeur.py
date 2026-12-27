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
