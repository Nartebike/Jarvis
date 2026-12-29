"""Le gardien : aucune action de Jarvis ne se fait sans passer ici.

permissions → votre accord si l'action est sensible → copie de sauvegarde → action → journal

Même si l'IA se trompe ou lit un texte piégé, elle ne peut pas sauter une étape : c'est ce code qui décide, pas elle.
"""
from __future__ import annotations

import filecmp
import json
import os
import re
import secrets
import shutil
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

NIVEAUX_DOSSIER = ("interdit", "lecture", "modification")  # sans réglage : interdit
NIVEAUX_APPLI = ("demander", "toujours", "jamais")         # sans réglage : demander
NIVEAUX_INTERNET = ("toujours", "demander", "jamais")      # sans réglage : toujours (chercher et lire seulement)
NIVEAUX_ECRAN = ("toujours", "demander", "jamais")         # « toujours » = chaque fois que VOUS le demandez, jamais de lui-même
NIVEAUX_CODE = ("demander", "jamais")                      # lancer du code : votre accord à chaque fois, ou jamais
NIVEAUX_MAINS = ("toujours", "demander", "jamais")         # souris et clavier : « toujours » = quand VOUS le demandez ; un geste sensible demande votre accord de toute façon
NIVEAUX_MESSAGES = ("demander", "permanent")               # « permanent » : écrire, corriger et envoyer VOS messages sans question ; rien d'autre
GENERALES = {"internet": NIVEAUX_INTERNET, "ecran": NIVEAUX_ECRAN, "mains": NIVEAUX_MAINS, "messages": NIVEAUX_MESSAGES, "code": NIVEAUX_CODE}  # la première valeur est celle sans réglage
# Toujours soumis à votre accord, quels que soient les réglages.
SENSIBLES = {"supprimer": "Supprimer", "publier": "Publier", "acheter": "Acheter", "envoyer": "Envoyer"}

APPLI = Path(__file__).resolve().parent.parent
MAX_COPIE, MAX_COPIES, MAX_TOTAL = 500 * 2**20, 300, 3 * 2**30  # une copie, leur nombre, leur poids total
_SECRETS = re.compile(r"^(\.env(\..*)?|.*\.(pem|key|pfx|p12|kdbx|ppk)|id_(rsa|dsa|ecdsa|ed25519).*|wallet\.dat|"
                      r"login data|cookies|\.git-credentials|\.netrc)$", re.I)
_RESERVES = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.I)
# Ces applications commandent le PC : elles peuvent être ouvertes avec votre accord, jamais « toujours ».
_PUISSANTES = re.compile(r"power ?shell|invite de commandes|command prompt|\bcmd\b|terminal|registre|regedit|git bash|wsl|ubuntu", re.I)

COMMANDES_REFUSEES = {
    "efface ou formate un disque": r"\b(format(\.com)?\s+[a-z]:|format-volume|diskpart|clear-disk|initialize-disk|mkfs|cipher\s+/w|dd\s+.*of=)",
    "supprime en masse": r"\brm\s+(-\w+\s+)*-\w*[rf]|\b(del|erase|rd|rmdir)\b.*\s/s|\bremove-item\b.*-rec|\b(ri|rm|rd)\b.*\s-r(ec\w*)?\b",
    "détruit les sauvegardes de Windows": r"\bvssadmin\b.*\bdelete|\bwbadmin\b.*\bdelete|shadowcopy\b.*delete|\bbcdedit\b|\breagentc\b",
    "modifie le cœur de Windows": r"\breg(\.exe)?\s+(add|delete|import)|\b(set|new|remove)-itemproperty\b.*hk(lm|cu)|\bregedit\b|\bsc(\.exe)?\s+(delete|config|create)|\btakeown\b|\bicacls\b",
    "affaiblit les protections": r"set-mppreference|add-mppreference|set-executionpolicy|\bnetsh\b.*(firewall|advfirewall)|set-netfirewall|disable-\w*(defender|firewall)|\buac\b",
    "touche aux comptes ou se relance seule": r"\bnet1?\s+(user|localgroup)|new-localuser|\bschtasks\b.*/create|register-scheduledtask|\brunas\b|-verb\s+runas",
    "lance un programme venu d'Internet": r"\b(iex|invoke-expression)\b|\b(curl|wget|irm|iwr|invoke-(web|rest)\w+)\b.*\|\s*(ba|z|power)?sh|-e(nc|ncodedcommand)?\s+[a-z0-9+/=]{20,}|\bmshta\b|\bcertutil\b.*-urlcache|\bbitsadmin\b",
    "éteint ou bloque le PC": r"\b(shutdown|stop-computer|restart-computer|logoff)\b|:\(\)\s*\{",
    "écrase un historique de code": r"\bgit\b.*\b(push\b.*(--force|-f\b)|reset\b.*--hard|clean\b.*-\w*f)",
}


class Refus(Exception):
    """L'action n'aura pas lieu ; le message est prêt à être dit."""


@dataclass(frozen=True)
class Cible:
    """Ce que l'action va réellement toucher, trouvé avant de vous poser la question."""
    nom: str = ""
    question: str = ""
    demander: bool = False                 # poser cette question même si l'action n'est pas sensible
    message: bool = False                  # il s'agit d'un de vos messages : l'accès permanent peut suffire
    application: str = ""
    donnees: str = ""                      # souvenirs, projet, rappels ou conversation à copier avant
    lignes: object = None                  # la partie à copier ; sinon tout
    extra: dict = field(default_factory=dict)


@dataclass
class Demande:
    """Votre demande en cours, et ce que Jarvis a lu pour y répondre."""
    texte: str = ""
    arret: object = None
    annoncer: Callable[[str], None] = lambda t: None  # ce que Jarvis fait, affiché pendant l'attente
    dire: Callable[[str], None] = lambda t: None      # le dit à voix haute tout de suite, avant la réponse
    web: bool = False      # un texte écrit par quelqu'un d'autre a été lu : à partir de là, toute action demande votre accord
    origine: str = "lu des pages web"
    recherches: int = 0
    pieges: int = 0        # faux ordres trouvés dans les pages, et retirés
    sources: list[dict] = field(default_factory=list)
    adresses: set[str] = field(default_factory=set)  # les seules pages que Jarvis peut lire ou ouvrir sans demander
    guide: bool = False    # il vous guidait à l'écran juste avant : « et maintenant ? » suffit pour qu'il regarde encore
    voyant: Callable[[bool], None] = lambda allume: None  # « Jarvis regarde votre écran »
    montrer: Callable[..., None] = lambda *a, **k: None   # affiche une image dans la conversation
    photos: list[dict] = field(default_factory=list)      # celles que vous avez déposées dans la fenêtre
    main: Callable[[bool], None] = lambda actif: None     # « Jarvis se sert de votre PC »
    local: str = ""        # l'IA de ce PC qui sait voir ; vide si elle n'est pas installée
    corriger: Callable[[str, str], str] | None = None  # corrige un texte, ou le réécrit selon une consigne
    correcteur: str = ""   # l'IA en ligne qui le ferait ; vide si c'est celle de ce PC
    voir: Callable | None = None  # IA en ligne : décrit les images sur ce PC, pour qu'elles ne partent pas

    def lire_ailleurs(self, origine: str) -> None:
        """À appeler dès qu'un texte qui n'est pas de vous entre dans la conversation."""
        if not self.web:
            self.web, self.origine = True, origine


def masquer(texte: str) -> str:
    """Retire du journal ce qui ressemble à un secret : clé, mot de passe, numéro de carte."""
    texte = re.sub(r"\b(sk-|AIza|gh[pousr]_|xox\w-|eyJ)[\w.-]{8,}", "•••", texte)
    texte = re.sub(r"\b(?:\d[ -]?){13,19}\b", "•••", texte)
    return re.sub(r"(?i)(mots? de passe|password|mdp|code (?:pin|secret|de carte))(\W.{0,40}?(?:\best\b|:|=)|\s*[:=])\s*\S+", r"\1 •••", texte)


def commande_refusee(commande: str) -> str | None:
    """La raison pour laquelle cette commande n'est jamais lancée, même avec votre accord ; None si elle n'est pas dans la liste."""
    simple = re.sub(r"[`^\"']", "", commande)  # caractères servant à déguiser une commande
    return next((raison for raison, motif in COMMANDES_REFUSEES.items() if re.search(motif, simple, re.I)), None)


class Gardien:
    def __init__(self, st, confirmer: Callable[..., bool]):
        self.st, self.confirmer = st, confirmer
        self.demande = Demande()
        self.dernier = ""  # comment s'est finie la dernière action
        self._horloge, self._copie_a = threading.Lock(), datetime.min
        self.lignes = 0  # change à chaque ligne du journal : la page sait qu'il y a du nouveau
        self.copies, self.carnet = st.dossier / "sauvegardes", st.dossier / "journal.jsonl"
        maison, e = Path.home(), os.environ.get
        self.interdits = [self._norme(p) for p in (
            e("SystemRoot"), e("ProgramFiles"), e("ProgramFiles(x86)"), e("ProgramData"), e("APPDATA"), e("LOCALAPPDATA"),
            maison / ".ssh", maison / ".gnupg", maison / ".aws", st.dossier, APPLI) if p]

    # --- permissions
    def permissions(self) -> dict:
        return {"dossiers": {}, "applications": {}, **{k: n[0] for k, n in GENERALES.items()}, **self.st.lire("permissions", {})}

    @property
    def permanent(self) -> bool:
        """Votre bouton « Accès permanent » est-il allumé ? Couper la souris et le clavier le coupe aussi."""
        p = self.permissions()
        return p["messages"] == "permanent" and p["mains"] != "jamais"

    def permettre(self, genre: str, nom: str, niveau: str) -> None:
        """Votre réglage. Un niveau vide le retire."""
        with self.st.verrou:
            p, nom = self.permissions(), nom.strip()[:400]
            if genre == "dossier":
                cle, connus = nom, NIVEAUX_DOSSIER
                if niveau:
                    chemin = self._reel(nom)
                    if not chemin.is_dir():
                        raise Refus("Ce dossier n'existe pas.")
                    if chemin == Path(chemin.anchor):
                        raise Refus("Choisissez un dossier précis, pas un disque entier.")
                    if niveau != "interdit" and self._protege(chemin):
                        raise Refus("Ce dossier est toujours interdit : il contient Windows, des programmes ou des secrets.")
                    cle = str(chemin)
            elif genre == "application" and nom:
                cle, connus = nom.lower(), NIVEAUX_APPLI
                if niveau == "toujours" and _PUISSANTES.search(cle):
                    raise Refus("Cette application peut commander tout le PC : Jarvis demandera à chaque fois.")
            elif genre in GENERALES:
                cle, connus = {"internet": "Internet", "ecran": "Écran", "mains": "Souris et clavier", "messages": "Accès permanent aux messages", "code": "Lancer du code"}[genre], GENERALES[genre]
            else:
                raise ValueError("permission inconnue")
            if niveau and niveau not in connus:
                raise ValueError("niveau inconnu")
            if genre in GENERALES:
                p[genre] = niveau or connus[0]
            else:
                p[genre + "s"].pop(cle, None)
                if niveau:
                    p[genre + "s"][cle] = niveau
            self.st.ecrire("permissions", p)
        self.noter("Permission changée", f"{cle} : {niveau or 'réglage retiré'}", "fait", par="vous")

    @staticmethod
    def _norme(p) -> str:
        return os.path.normcase(os.path.realpath(p)).rstrip("\\/")

    @staticmethod
    def _reel(chemin: str | Path) -> Path:
        """Le vrai emplacement : les raccourcis de dossiers et les « .. » ne trompent pas le gardien."""
        brut = str(chemin)
        if brut.startswith(("\\\\", "//")) or not Path(brut).is_absolute():
            raise Refus("Donnez un emplacement complet sur ce PC, par exemple D:\\Photos.")
        reel = Path(os.path.realpath(brut))
        if str(reel).startswith("\\\\") or (os.name == "nt" and (
                ":" in str(reel)[2:] or any(_RESERVES.match(x) or x != x.rstrip(" .") for x in reel.parts[1:]))):
            raise Refus("Cet emplacement n'est pas permis.")
        return reel

    def _dans(self, chemin: Path, dossier: str) -> bool:
        c = os.path.normcase(str(chemin))
        return c == dossier or c.startswith(dossier + os.sep)

    def _protege(self, chemin: Path) -> bool:
        return bool(_SECRETS.match(chemin.name)) or any(self._dans(chemin, d) for d in self.interdits)

    def niveau(self, chemin: str | Path) -> str:
        """Le réglage du dossier le plus proche l'emporte."""
        reel = self._reel(chemin)
        if self._protege(reel):
            return "interdit"
        poses = [(len(d), n) for d, n in self.permissions()["dossiers"].items() if self._dans(reel, self._norme(d))]
        return max(poses)[1] if poses else "interdit"

    # --- accord
    def _demander(self, question: str, application: str = "") -> str:
        """Pose la question à l'écran. Sans réponse, c'est non."""
        if not self.confirmer(question, application):
            raise Refus("L'utilisateur a refusé. N'insiste pas.")
        return "accordé"

    def _accord(self, outil, c: Cible, detail: str) -> str:
        nature = outil.nature
        if outil.internet:
            n = self.permissions()["internet"]
            if n == "jamais":
                raise Refus("C'est l'utilisateur qui a coupé la recherche sur Internet. Réponds seulement : « La recherche sur Internet est coupée. Vous pouvez la rallumer dans Permissions. »")
            return self._demander(f"Chercher sur Internet : « {detail} » ?") if n == "demander" else "permis"
        if outil.ecran:
            n = self.permissions()["ecran"]
            if n == "jamais":
                raise Refus("C'est l'utilisateur qui a coupé l'accès à l'écran. Réponds seulement : « L'accès à l'écran est coupé. Vous pouvez le rallumer dans Permissions. »")
            if n == "demander" or c.demander or self.demande.web:
                return self._demander("Jarvis veut regarder votre écran maintenant. D'accord ?")
            return "permis"  # vous venez de le demander
        if outil.mains:
            n = self.permissions()["mains"]
            if n == "jamais":
                raise Refus("C'est l'utilisateur qui a coupé la souris et le clavier. Réponds seulement : « Vous m'avez coupé la souris et le clavier. Vous pouvez les rallumer dans Permissions. »")
            if n == "demander" and not (c.message and self.permanent) or c.demander:
                lu = f"Après avoir {self.demande.origine}, " if self.demande.web else ""
                return self._demander(c.question or f"{lu}Jarvis veut se servir de votre souris et de votre clavier : « {detail} ». D'accord ?")
            return "permis"  # vous venez de le demander ; les gestes sensibles redemandent, un par un
        if self.demande.web and not outil.sans_risque:
            # L'IA vient de lire des textes écrits par des inconnus : même « toujours » ne suffit plus.
            return self._demander(f"Après avoir {self.demande.origine}, Jarvis veut faire ceci. "
                                  + (c.question or (f"Lancer l'application « {c.nom} » ?" if c.application else f"{outil.titre} : « {detail} »")))
        if c.application:
            n = self.permissions()["applications"].get(c.application.lower(), "demander")
            if n == "jamais":
                raise Refus(f"L'utilisateur a interdit d'ouvrir {c.nom}. Il peut changer cela dans Permissions.")
            if n == "toujours" and nature not in SENSIBLES and not _PUISSANTES.search(c.application):
                return "permis"
            return self._demander(c.question or f"Lancer l'application « {c.nom} » ?",
                                  "" if _PUISSANTES.search(c.application) else c.application)
        if nature in SENSIBLES or c.demander:
            return self._demander(c.question or f"{SENSIBLES[nature]} « {c.nom} » ?")
        return "permis"

    # --- passage d'une action de l'IA
    def passer(self, outil, args: dict) -> str:
        c, copie, etat = Cible(), None, "fait"
        detail = " ".join(" ; ".join(map(str, v)) if isinstance(v, list) else str(v) for v in args.values())
        plus = {**({"demande": self.demande} if outil.contexte else {}), **({"gardien": self} if outil.fichiers else {})}
        try:
            if outil.cible:
                c = outil.cible(self.st, **args, **plus)
            accord = self._accord(outil, c, detail[:400])
            if c.donnees:
                copie = self.copier_donnees(c.donnees, c.lignes)
            res = outil.fonction(self.st, **{**args, **plus, **c.extra})
            if res.startswith("Erreur"):
                etat = "échec"
            elif accord == "accordé":
                etat = "fait avec votre accord"
        except Refus as e:
            res, etat = str(e), "refusé"
        except Exception as e:  # l'IA doit pouvoir expliquer l'échec, pas planter
            res, etat = f"Erreur : {type(e).__name__}: {e}", "échec"
            if (a := self.demande.arret) and a.demande.is_set():
                res, etat = "Arrêté.", "arrêté"
        self.dernier = etat
        self.noter(outil.titre, c.nom or detail, etat, copie)
        return res

    # --- fichiers : la seule porte des compétences vers vos dossiers
    def lire(self, chemin: str | Path, discret: bool = False) -> bytes:
        """discret : pas de ligne au journal pour ce fichier, quand le dossier entier y est déjà noté."""
        p = self._ouvrable(chemin, ("lecture", "modification"), "Fichier lu")
        octets = p.read_bytes()
        if not discret:
            self.noter("Fichier lu", str(p), "fait")
        return octets

    def dossier(self, chemin: str | Path, titre: str, modifier: bool = False) -> Path:
        """Un dossier que vous avez permis, avec une seule ligne au journal pour tout ce qui y sera lu."""
        p = self._ouvrable(chemin, ("modification",) if modifier else ("lecture", "modification"), titre)
        if not p.is_dir():
            raise Refus(f"Le dossier {p} n'existe pas.")
        self.noter(titre, str(p), "fait")
        return p

    def dossiers_permis(self) -> list[tuple[str, str]]:
        return [(d, n) for d, n in sorted(self.permissions()["dossiers"].items()) if n != "interdit" and self.niveau(d) != "interdit"]

    def ecrire(self, chemin: str | Path, octets: bytes) -> str:
        """Copie d'abord l'ancienne version ; rend le numéro de la copie."""
        p = self._ouvrable(chemin, ("modification",), "Fichier modifié")
        copie = self.copier(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.{secrets.token_hex(3)}.tmp")
        try:
            tmp.write_bytes(octets)
            os.replace(tmp, p)  # jamais de fichier à moitié écrit
        finally:
            tmp.unlink(missing_ok=True)
        self.noter("Fichier modifié", str(p), "fait", copie)
        return copie

    def ranger_copies(self, source: Path, cible: Path, noms: list[str]) -> None:
        """Copie des fichiers d'un dossier vers un de ses sous-dossiers, sans jamais remplacer un fichier."""
        cible = self._ouvrable(cible, ("modification",), "Fichiers copiés")
        cible.mkdir(exist_ok=True)
        for n in noms:
            f = self._ouvrable(source / n, ("modification",), "Fichiers copiés")
            if not (cible / f.name).exists():
                shutil.copy2(f, cible / f.name)
        self.noter("Fichiers copiés", f"{len(noms)} dans {cible}", "fait avec votre accord")

    def supprimer(self, chemin: str | Path) -> str:
        p = self._ouvrable(chemin, ("modification",), "Suppression")
        if not p.exists():
            raise Refus("Ce fichier n'existe pas.")
        try:
            if p.is_dir():  # un dossier entier : rien de protégé ne doit se trouver dedans
                ici = os.path.normcase(str(p))
                autres = [d for d, n in self.permissions()["dossiers"].items() if n != "modification"]
                if any(self._dans(Path(d), ici) for d in [*self.interdits, *map(self._norme, autres)]):
                    raise Refus("Ce dossier contient un dossier protégé : je ne le supprime pas.")
            self._demander(f"Supprimer « {p.name} » du dossier {p.parent} ?")
        except Refus:
            self.noter("Suppression", str(p), "refusé")
            raise
        copie = self.copier(p)
        shutil.rmtree(p) if p.is_dir() else p.unlink()
        self.noter("Suppression", str(p), "fait avec votre accord", copie)
        return copie

    def commande(self, commande: str) -> None:
        """À appeler avant de lancer une commande : liste noire, puis votre accord, à chaque fois."""
        try:
            if raison := commande_refusee(commande):
                raise Refus(f"Commande toujours refusée : elle {raison}.")
            self._demander(f"Lancer la commande « {commande[:300]} » ?")
        except Refus:
            self.noter("Commande", commande, "refusé")
            raise
        self.noter("Commande", commande, "fait avec votre accord")

    def _ouvrable(self, chemin, permis: tuple, titre: str) -> Path:
        try:
            p = self._reel(chemin)
            if self.niveau(p) not in permis:
                raise Refus(f"Je n'ai pas la permission pour {p}. Elle se donne dans Permissions.")
            return p
        except Refus:
            self.noter(titre, str(chemin), "refusé")
            raise

    # --- copies et restauration
    def _nouvelle_copie(self, fiche: dict, taille: int = 0) -> tuple[str, Path]:
        self.copies.mkdir(exist_ok=True)
        if taille > MAX_COPIE or shutil.disk_usage(self.copies).free < taille + 2**30:
            raise Refus("Trop gros pour être copié avant : je n'y touche pas.")
        with self._horloge:  # deux copies au même instant : sans cela, leur ordre serait au hasard, et la plus récente pourrait partir en premier
            self._copie_a = max(datetime.now(), self._copie_a + timedelta(microseconds=1))
            ident = self._copie_a.strftime("%Y%m%d-%H%M%S-%f-") + secrets.token_hex(2)
        d = self.copies / ident
        d.mkdir()
        (d / "fiche.json").write_text(json.dumps({**fiche, "taille": taille}, ensure_ascii=False), "utf-8")
        return ident, d / "contenu"

    def copier(self, p: Path) -> str:
        if p.is_dir():
            taille = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            ident, c = self._nouvelle_copie({"genre": "dossier", "origine": str(p)}, taille)
            shutil.copytree(p, c)
        elif p.exists():
            ident, c = self._nouvelle_copie({"genre": "fichier", "origine": str(p)}, p.stat().st_size)
            shutil.copy2(p, c)
            if not filecmp.cmp(p, c, shallow=False):
                raise Refus("La copie de sauvegarde n'est pas fidèle : je n'y touche pas.")
        else:
            ident, _ = self._nouvelle_copie({"genre": "absent", "origine": str(p)})
        self._elaguer()
        return ident

    def copier_donnees(self, nom: str, lignes=None) -> str:
        ident, c = self._nouvelle_copie({"genre": "donnees", "origine": nom})
        c.write_text(json.dumps(self.st.lire(nom, []) if lignes is None else lignes, ensure_ascii=False), "utf-8")
        self._elaguer()
        return ident

    def _elaguer(self) -> None:
        """Les copies les plus anciennes laissent la place aux nouvelles."""
        total = 0
        for i, d in enumerate(sorted(self.copies.iterdir(), reverse=True)):
            try:
                total += json.loads((d / "fiche.json").read_text("utf-8"))["taille"]
            except (OSError, ValueError, KeyError):
                continue
            if i and (i >= MAX_COPIES or total > MAX_TOTAL):
                shutil.rmtree(d, ignore_errors=True)

    def restaurer(self, ident: str) -> str:
        """Votre clic sur « Restaurer ». L'état actuel est copié avant : une restauration s'annule aussi."""
        d = self.copies / ident
        if not re.fullmatch(r"[\d-]+-[0-9a-f]{4}", ident) or not d.is_dir():
            raise Refus("Cette copie n'existe plus.")
        fiche, c = json.loads((d / "fiche.json").read_text("utf-8")), d / "contenu"
        if fiche["genre"] == "donnees":
            nom = fiche["origine"]
            with self.st.verrou:
                perdus = json.loads(c.read_text("utf-8"))
                memoire = nom in ("memoire", "projet")
                copie = self.copier_donnees(nom, self.st.memoire.etat_actuel(perdus) if nom == "memoire" else [] if memoire else None)
                n = self.st.memoire.remettre(perdus) if nom == "memoire" else (
                    self.st.remettre_projet(perdus) if nom == "projet" else self.st.remettre(nom, perdus))
            detail = {"memoire": "mémoire", "projet": "projet", "rappels": "rappels"}.get(nom, "conversation")
            res = f"{n} élément{'s' if n > 1 else ''} de retour ({detail})." if n else "Rien à remettre : tout est déjà là, ou l'heure est passée."
        else:
            p = Path(fiche["origine"])
            copie, detail = self.copier(p), str(p)
            if fiche["genre"] == "absent":
                p.unlink(missing_ok=True)
            elif fiche["genre"] == "dossier":
                shutil.copytree(c, p, dirs_exist_ok=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(c, p)
            res = f"{p.name} est revenu à son état d'avant."
        self.noter("Restauration", detail, "fait", copie, par="vous")
        return res

    # --- journal
    def noter(self, action: str, detail: str, etat: str, copie: str | None = None, par: str = "Jarvis") -> None:
        ligne = {"quand": datetime.now().isoformat(timespec="seconds"), "par": par, "action": action,
                 "detail": masquer(detail)[:300], "etat": etat, **({"copie": copie} if copie else {})}
        with self.st.verrou:
            if self.carnet.exists() and self.carnet.stat().st_size > 400_000:
                self.carnet.write_text("\n".join(self.carnet.read_text("utf-8").splitlines()[-1000:]) + "\n", "utf-8")
            with self.carnet.open("a", encoding="utf-8") as f:
                f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
            self.lignes += 1
        self.st.prevenir()

    def journal(self, n: int = 100) -> list[dict]:
        """Les dernières lignes, la plus récente d'abord ; « copie » seulement si elle peut encore servir."""
        if not self.carnet.exists():
            return []
        res = []
        for l in reversed(self.carnet.read_text("utf-8").splitlines()[-n:]):
            try:
                x = json.loads(l)
            except ValueError:
                continue
            if x.get("copie") and not (self.copies / x["copie"]).is_dir():
                x.pop("copie")
            res.append(x)
        return res

    def tableau(self) -> dict:
        p = self.permissions()
        return {"dossiers": [{"nom": k, "niveau": v} for k, v in sorted(p["dossiers"].items())],
                "applications": [{"nom": k, "niveau": v} for k, v in sorted(p["applications"].items())], **{k: p[k] for k in GENERALES},
                "refusees": list(COMMANDES_REFUSEES), "journal": self.journal()}
