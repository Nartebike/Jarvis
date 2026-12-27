"""Point d'entrée : démarre Jarvis et ouvre sa fenêtre."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path


def ouvrir(url: str) -> None:
    # Chrome d'abord : c'est avec lui que l'écoute a été vérifiée. Sinon Edge. Opera et Firefox ne savent pas écouter.
    for exe in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"):
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            chemin = Path(os.environ.get(var, "")) / exe
            if chemin.is_absolute() and chemin.exists():
                subprocess.Popen([str(chemin), f"--app={url}"])
                return
    print("Ni Edge ni Chrome trouvé : le micro risque de ne pas marcher.")
    webbrowser.open(url)


def essayer() -> int:
    """Avant d'adopter une mise à jour : cette version démarre-t-elle, et sert-elle sa page ? Avec des données vides."""
    from noyau.serveur import Jarvis, fabriquer
    from noyau.stockage import Stockage
    st = Stockage()
    s = fabriquer(Jarvis(st), 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base, cookie = f"http://127.0.0.1:{s.server_address[1]}", {"cookie": f"jarvis={st.jeton()}"}
    for page in ("/", "/jarvis.js", "/oreille.js", "/porte.js", "/jarvis.css", "/api/etat", "/api/permissions", "/api/memoire"):
        with urllib.request.urlopen(urllib.request.Request(base + page, headers=cookie), timeout=20) as r:
            if not r.read():
                return 1
    print("essai reussi")
    return 0


def main() -> int:
    from noyau import maj
    if "--essai" in sys.argv:
        return essayer()
    port = int(os.environ.get("JARVIS_PORT") or 8377)
    donnees = Path(os.environ.get("JARVIS_HOME") or Path.home() / ".jarvis")
    if not {"--a-jour", "--installer-voix"} & set(sys.argv):
        if Path.cwd() == maj.APPLI:
            os.chdir(maj.APPLI.parent)  # Windows refuse de remplacer un dossier dans lequel on se trouve
        if maj.a_l_ouverture(donnees, port):  # la suite se fait avec la nouvelle version
            return subprocess.call([sys.executable, "-X", "utf8", str(maj.APPLI / "jarvis.py"), "--a-jour", *sys.argv[1:]])

    from noyau.serveur import PORT, Jarvis, fabriquer
    from noyau.stockage import Stockage
    from noyau.voix import VoixIndisponible, installer
    if "--installer-voix" in sys.argv:
        try:
            installer()
        except (VoixIndisponible, OSError) as e:
            print(f"Installation arrêtée : {e}")
            return 1
        return 0
    st = Stockage()
    url = f"http://127.0.0.1:{PORT}/?t={st.jeton()}"
    try:
        jarvis = Jarvis(st)
        serveur = fabriquer(jarvis)
    except OSError:
        print("Jarvis tourne déjà : j'ouvre sa fenêtre.")
        if "--sans-fenetre" not in sys.argv:
            ouvrir(url)
        return 0
    print("Jarvis est en ligne. Gardez cette fenêtre ouverte ; fermez-la pour l'arrêter.")
    jarvis.prechauffer()
    jarvis.guetter_maj()
    if "--sans-fenetre" not in sys.argv:
        ouvrir(url)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("À bientôt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
