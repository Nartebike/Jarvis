"""Publier votre Jarvis pour vos amis. Rien ne part en ligne avant que vous ayez tapé OUI.

1. Lance tous les tests : si un seul échoue, rien n'est publié.
2. Copie seulement les fichiers du programme dans un dossier à part (`partage`, à côté de `jarvis-pc`), sans l'historique ni vos données.
3. Cherche dans ces fichiers votre prénom, votre nom de compte, votre e-mail et tout ce qui ressemble à une clé : si quelque chose sort, il s'arrête.
4. Signe la liste des fichiers avec votre clé (chiffrée par Windows, elle ne quitte jamais ce PC).
5. Vérifie le résultat comme le ferait le PC d'un ami, puis vous demande votre accord et l'envoie sur GitHub.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

APPLI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPLI))
from noyau import coffre, maj  # noqa: E402

PYTHON = ("https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg", "dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5")
INSTALLEUR, GUIDE = "Installer Jarvis.bat", "Guide pour Claude.md"
CLES = re.compile(rb"\b(?:sk-[\w-]{16,}|AIza[\w-]{30,}|gh[pousr]_\w{30,}|github_pat_\w{20,}|xox[abp]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY)")


class Arret(Exception):
    pass


def dire(t: str = "") -> None:
    print("  " + t.replace("\n", "\n  "), flush=True)


def demander(t: str) -> str:
    try:
        return input(f"  {t} ").strip()
    except EOFError:
        return ""


def git(dossier: Path, *a, entree: bytes | None = None) -> bytes:
    fins = [] if dossier == APPLI else ["-c", "core.autocrlf=false"]  # ce qui part doit être identique, octet pour octet, à ce qui est signé
    r = subprocess.run(["git", "-C", str(dossier), *fins, "-c", "core.quotepath=false", "-c", "user.name=Jarvis", "-c", "user.email=jarvis@localhost", *a], capture_output=True, input=entree)
    if r.returncode:
        raise Arret(f"Git a refusé ({' '.join(a[:2])}) :\n{r.stderr.decode('utf-8', 'replace').strip()[:900]}")
    return r.stdout


def tester() -> None:
    dire("Je lance tous les tests…")
    noms = sorted(p.stem for p in (APPLI / "tests").glob("test_*.py"))
    lances = [(n, subprocess.Popen([sys.executable, "-X", "utf8", "-m", "unittest", f"tests.{n}"], cwd=APPLI, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)) for n in noms]
    total = 0
    for n, p in lances:
        try:
            s = p.communicate(timeout=240)[0].decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            p.kill()
            raise Arret(f"Les tests « {n} » ne finissent pas. Rien n'est publié.") from None
        m = re.search(r"^Ran (\d+) tests?", s, re.M)
        if p.returncode or not m:
            raise Arret(f"Un test échoue dans « {n} ». Rien n'est publié. Montrez ceci à Claude :\n{s.strip()[-1500:]}")
        total += int(m[1])
    dire(f"Les {total} tests ont réussi.")


def prives(donnees: Path) -> list[bytes]:
    """Ce qui ne doit jamais sortir de ce PC."""
    try:
        r = json.loads((donnees / "reglages.json").read_text("utf-8"))
    except (OSError, ValueError):
        r = {}
    mail = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True, text=True).stdout.strip()
    nom = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, text=True).stdout.strip()
    try:
        jeton = json.loads((donnees / "jeton.json").read_text("utf-8"))
    except (OSError, ValueError):
        jeton = ""
    return [x.encode() for x in {os.environ.get("USERNAME", ""), os.environ.get("COMPUTERNAME", ""), r.get("prenom", ""), mail, nom, jeton if isinstance(jeton, str) else ""} if len(x) > 2]


def fouiller(fichiers: dict[str, bytes], secrets_: list[bytes], permis: tuple = ()) -> None:
    trouves = []
    for n, octets in fichiers.items():
        if n.endswith(".safetensors"):
            continue
        for x in secrets_:
            if x.decode() not in permis and re.search(rb"(?<!\w)" + re.escape(x) + rb"(?!\w)", octets, re.I):
                trouves.append(f"{n} contient « {x.decode()[:3]}… »")
        if m := CLES.search(octets):
            trouves.append(f"{n} contient ce qui ressemble à une clé : {m[0][:6].decode()}…")
    if trouves:
        raise Arret("Des informations personnelles se trouvent dans le programme. Rien n'est publié :\n- " + "\n- ".join(trouves[:10]))


def programme() -> dict[str, bytes]:
    """Les fichiers suivis par Git, dans leur dernière version enregistrée. Ni les essais non enregistrés, ni vos données."""
    if modifies := git(APPLI, "status", "--porcelain").decode("utf-8", "replace").strip():
        dire("Ces changements ne sont pas encore enregistrés :\n" + modifies)
        if demander("Les inclure dans la version de vos amis ? [o/N]").lower() != "o":
            raise Arret("Rien n'est publié.")
        git(APPLI, "add", "-A")
        git(APPLI, "commit", "-q", "-m", f"Changements du {date.today():%d/%m/%Y}")
    noms = [n for n in git(APPLI, "ls-files", "-z").decode().split("\0") if n]
    return {n: git(APPLI, "show", f"HEAD:{n}") for n in noms if n not in (".gitattributes", ".gitignore", "partage/source.json")}


def fichier_installeur(depot: str, publique: str, f: dict[str, bytes]) -> bytes:
    """Un seul fichier, lisible au Bloc-notes : la partie .bat, puis les programmes qu'il range à côté de Python."""
    t = f["partage/installeur.bat"].decode().replace("\r\n", "\n").replace("@PYTHON_ADRESSE@", PYTHON[0]).replace("@PYTHON_SHA256@", PYTHON[1].upper())
    for nom, texte in (("source.json", json.dumps({"depot": depot, "cle": publique})), ("maj.py", f["noyau/maj.py"].decode()), ("installeur.py", f["partage/installeur.py"].decode())):
        assert "\n#=== " not in texte
        t += f"#=== {nom}\n" + texte.replace("\r\n", "\n").rstrip("\n") + "\n"
    return t.replace("\n", "\r\n").encode()


def graine(donnees: Path) -> bytes:
    """Votre clé de signature, chiffrée par Windows : seul votre compte, sur ce PC, peut s'en servir."""
    p = donnees / "cle-partage.txt"
    if p.exists():
        if not (g := coffre.ouvrir(p.read_text("utf-8"))):
            raise Arret("Votre clé de signature ne peut pas être relue sur ce PC. Pour repartir, il faut en créer une autre et renvoyer l'installateur à vos amis.")
        return bytes.fromhex(g)
    g = secrets.token_bytes(32)
    p.write_text(coffre.fermer(g.hex()), "utf-8")
    return g


def reprendre(dossier: Path, depot: str, publiee: int) -> int:
    """Repart de ce qui est vraiment en ligne : un envoi abandonné, ou coupé au milieu, ne laisse pas de trace. Rend la dernière version publiée."""
    marque = dossier / ".git" / "jarvis-partage"
    if dossier.exists() and any(dossier.iterdir()) and not marque.exists():
        raise Arret(f"Le dossier {dossier} contient autre chose. Renommez-le, puis relancez.")
    en_ligne = ""
    if not depot.startswith("http"):
        try:
            en_ligne = (git(dossier.parent, "ls-remote", f"https://github.com/{depot}.git", "refs/heads/main").decode().split() or [""])[0]
        except Arret as e:
            raise Arret(f"Je ne trouve pas https://github.com/{depot}. Rien n'est publié.\n"
                        f"Vérifiez que vous avez Internet, que le dépôt est créé et « Public », et que l'adresse est bien recopiée. Puis relancez.\n\nPour Claude, le détail :\n{e}") from None
        if marque.exists() and en_ligne and git(dossier, "rev-parse", "HEAD").decode().strip() == en_ligne:
            return json.loads(json.loads((dossier / "version.json").read_text("utf-8"))["contenu"])["version"]
        if en_ligne and not (publiee and marque.exists() and git(dossier, "rev-parse", f"v{publiee}^{{commit}}").decode().strip() == en_ligne):
            raise Arret("Ce dépôt GitHub contient déjà autre chose. Il en faut un vide, réservé à Jarvis.")
    if publiee and marque.exists() and (en_ligne or depot.startswith("http")):
        git(dossier, "reset", "-q", "--hard", f"v{publiee}")
        return publiee
    if dossier.exists():
        shutil.rmtree(dossier, onexc=lambda f, c, e: (os.chmod(c, 0o700), f(c)))
    dossier.mkdir(parents=True)
    git(dossier, "init", "-q", "-b", "main")
    marque.write_text("Dossier créé et géré par partage/publier.py")
    return 0


def ranger(dossier: Path, fichiers: dict[str, bytes]) -> None:
    """Le dossier contient exactement ces fichiers, plus son historique."""
    for p in dossier.iterdir():
        if p.name != ".git":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    for n, octets in fichiers.items():
        (dossier / n).parent.mkdir(parents=True, exist_ok=True)
        (dossier / n).write_bytes(octets)


class SourceLocale(maj.Source):
    """Ce que GitHub enverra, demandé à Git : la vérification se fait avant l'envoi."""
    def __init__(self, dossier: Path, publique: str):
        super().__init__("a/b", publique)
        self.dossier = dossier

    def telecharger(self, quoi, patience, avancer=lambda n: None, limite=0):
        return (self.dossier / quoi).read_bytes() if quoi == "version.json" else git(self.dossier, "archive", "--format=zip", "--prefix=jarvis/", quoi)


def preparer(racine: Path, depot: str, nouveautes: str, publiee: int = 0) -> tuple[int, Path]:
    donnees, dossier = racine / "donnees", racine / "partage"
    f = programme()
    g = graine(donnees)
    publique = maj.cle_publique(g).hex()
    f["partage/source.json"] = json.dumps({"depot": depot, "cle": publique}, indent=1).encode()
    voix = {f"voix-francaises/{p.name}": p.read_bytes() for p in sorted((APPLI / "voix-francaises").glob("*")) if p.is_file()}
    fouiller({**f, **voix}, prives(donnees), (depot.split("/")[0],))
    ancienne = {}
    if reprendre(dossier, depot, publiee):
        ancienne = maj.ouvrir_version((dossier / "version.json").read_bytes(), bytes.fromhex(publique))
    n = ancienne.get("version", 0) + 1
    empreintes = lambda x: {k: [hashlib.sha256(o).hexdigest(), len(o)] for k, o in x.items()}  # noqa: E731
    e_voix = empreintes(voix)
    archive_voix = ancienne.get("archive_voix") if ancienne.get("voix") == e_voix else f"voix-{n}"
    v = {"version": n, "date": date.today().isoformat(), "nouveautes": [nouveautes[:300]] if nouveautes else [], "fichiers": empreintes(f), "voix": e_voix, "archive_voix": archive_voix}
    if archive_voix == f"voix-{n}":  # les voix sont lourdes : une branche à part, envoyée seulement quand elles changent
        with tempfile.TemporaryDirectory(dir=racine, ignore_cleanup_errors=True) as t:
            index = {**os.environ, "GIT_INDEX_FILE": str(Path(t) / "index")}
            for k, o in voix.items():
                b = git(dossier, "hash-object", "-w", "--stdin", entree=o).decode().strip()
                subprocess.run(["git", "-C", str(dossier), "update-index", "--add", "--cacheinfo", f"100644,{b},{k}"], env=index, check=True, capture_output=True)
            arbre = subprocess.run(["git", "-C", str(dossier), "write-tree"], env=index, check=True, capture_output=True).stdout.decode().strip()
            git(dossier, "tag", "-f", archive_voix, git(dossier, "commit-tree", arbre, "-m", f"Voix {n}").decode().strip())
    pages = {"version.json": maj.emballer_version(v, g), INSTALLEUR: fichier_installeur(depot, publique, f), GUIDE: f[f"partage/{GUIDE}"], "README.md": f["partage/ACCUEIL.md"].replace(b"@DEPOT@", depot.encode()), ".gitattributes": b"* -text\n"}
    ranger(dossier, {**f, **pages})
    git(dossier, "add", "-A", "-f")
    git(dossier, "commit", "-q", "--allow-empty", "-m", f"Version {n}" + (f" : {nouveautes[:120]}" if nouveautes else ""))
    git(dossier, "tag", "-f", f"v{n}")
    dire("Je vérifie la version comme le ferait le PC d'un ami…")
    s = SourceLocale(dossier, publique)
    with tempfile.TemporaryDirectory(dir=racine, ignore_cleanup_errors=True) as t:
        maj.preparer(s, s.derniere(), Path(t) / "jarvis-pc")
        maj.essayer(Path(t) / "jarvis-pc")
    return n, dossier


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--racine", type=Path, default=APPLI.parent)
    p.add_argument("--depot", default="")
    p.add_argument("--nouveautes")
    p.add_argument("--ne-pas-envoyer", action="store_true")
    o = p.parse_args()
    reglage = o.racine / "donnees" / "partage.json"
    try:
        garde = json.loads(reglage.read_text("utf-8")) if reglage.exists() else {}
        depot = o.depot or garde.get("depot", "")
        if not depot:
            dire("Première fois : il faut un dépôt public et vide sur GitHub (https://github.com/new).\nNe cochez rien d'autre que « Public », puis copiez son adresse ici.")
            m = re.search(r"github\.com[/:]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", demander("Adresse du dépôt :"))
            if not m:
                raise Arret("Cette adresse ne ressemble pas à https://github.com/compte/nom. Rien n'est publié.")
            depot = f"{m[1]}/{m[2]}"
        maj.Source(depot, "00" * 32)
        tester()
        nouveautes = o.nouveautes if o.nouveautes is not None else demander("Qu'est-ce qui change, en une phrase ? (vos amis la verront) :")
        n, dossier = preparer(o.racine, depot, nouveautes, garde.get("publiee", 0))
        envoyer = o.racine / "À envoyer à mes amis"
        envoyer.mkdir(exist_ok=True)
        for x in (INSTALLEUR, GUIDE):
            shutil.copy2(dossier / x, envoyer / x)
        dire(f"\nVersion {n} prête : {len(git(dossier, 'ls-tree', '-r', '--name-only', f'v{n}').splitlines())} fichiers, vérifiés et signés.")
        if o.ne_pas_envoyer:
            if depot.startswith("http"):  # essai sur ce PC : cette version compte comme publiée
                reglage.write_text(json.dumps({"depot": depot, "publiee": n}), "utf-8")
            dire("Rien n'a été envoyé.")
            return 0
        dire(f"Elle sera visible par tout le monde sur https://github.com/{depot}. Vos données n'y sont pas.")
        if demander("Tapez OUI pour la publier :") != "OUI":
            raise Arret("Rien n'est publié.")
        v = maj.ouvrir_version((dossier / "version.json").read_bytes(), maj.cle_publique(graine(o.racine / "donnees")))
        dire("Envoi en cours. La première fois, une fenêtre de GitHub vous demande de vous connecter.")
        etiquettes = [f"refs/tags/v{n}", *([f"refs/tags/{v['archive_voix']}"] if v["archive_voix"] == f"voix-{n}" else [])]
        r = subprocess.run(["git", "-C", str(dossier), "push", "--atomic", "--progress", f"https://github.com/{depot}.git", "main", *etiquettes])
        if r.returncode:
            raise Arret("L'envoi n'a pas abouti. Vos amis gardent leur version. Relancez pour réessayer.")
        reglage.write_text(json.dumps({"depot": depot, "publiee": n}), "utf-8")
        dire(f"\nC'est en ligne. Vos amis recevront la version {n} à la prochaine ouverture de leur Jarvis (comptez quelques minutes)." + (
            f"\nPremière fois : envoyez-leur les deux fichiers du dossier « {envoyer.name} »." if n == 1 else ""))
        return 0
    except (Arret, maj.MajImpossible, OSError) as e:
        dire(f"\n{e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
