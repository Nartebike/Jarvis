"""Voix naturelles : le moteur Pocket TTS (Kyutai) tourne sur ce PC, sans clé ni Internet une fois installé."""
from __future__ import annotations

import array
import collections
import hashlib
import io
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from .diction import preparer
from .maj import certificats

APPLI = Path(__file__).resolve().parent.parent
ARCHIVE = ("https://github.com/kyutai-labs/pocket-tts/releases/download/v4.0.1/pocket-tts-3.3.0-x86_64-pc-windows-msvc.zip",
           "98753041f2e65744b989776f87bccb93f1f574a08afe1890c5427ec94cd6309c")
# identifiant : (nom, groupe dans les réglages, description, gain pour que toutes les voix aient le même volume)
VOIX = {
    "charles": ("Charles", "h", "Très grave, calme", 1.4), "paul": ("Paul", "h", "Grave, distingué", 1.0),
    "george": ("George", "h", "Médium, net", 1.1), "michael": ("Michael", "h", "Très grave, vif", 1.3),
    "peter_yearsley": ("Peter", "h", "Très grave, conteur", 2.8), "javert": ("Javert", "h", "Très grave, lent", 2.4),
    "daan": ("Daan", "h", "Très grave, lent", 2.1), "juergen": ("Jürgen", "h", "Grave, vif", 3.6),
    "marius": ("Marius", "h", "Grave, vif", 3.4), "giovanni": ("Giovanni", "h", "Grave, régulier", 2.1),
    "bill_boerst": ("Bill", "h", "Médium, posé", 2.4), "stuart_bell": ("Stuart", "h", "Médium, posé", 4.2),
    "rafael": ("Rafael", "h", "Clair, régulier", 2.4),
    "estelle": ("Estelle", "f", "Claire, vive", 0.95), "alba": ("Alba", "f", "Grave, posée", 0.85),
    "eponine": ("Éponine", "f", "Grave, posée", 0.95), "caro_davy": ("Caro", "f", "Grave, lente", 1.9),
    "vera": ("Vera", "f", "Médium, régulière", 1.0), "anna": ("Anna", "f", "Médium, régulière", 0.9),
    "mary": ("Mary", "f", "Médium, régulière", 0.85), "fantine": ("Fantine", "f", "Claire, vive", 1.0),
    "azelma": ("Azelma", "f", "Claire, posée", 1.0), "eve": ("Eve", "f", "Claire, régulière", 1.1),
    "lola": ("Lola", "f", "Claire, lente", 1.2), "jane": ("Jane", "f", "Très claire", 1.2),
}
# Voix françaises : un fichier chacune dans « voix-francaises », et leur propre version du modèle (francais.yaml).
# Une voix n'apparaît que si son fichier est là.
FRANCAISES = {
    "edmond": ("Edmond", "film", "Grave, distingué", 0.95), "alfred": ("Alfred", "film", "Grave, chaleureux", 0.95),
    "victor": ("Victor", "film", "Grave, net", 0.87), "henri": ("Henri", "film", "Grave, expressif", 0.95),
    "armand": ("Armand", "film", "Très grave, calme", 1.05),
    "gustave": ("Gustave", "fr", "Très grave, posé", 1.25), "bernard": ("Bernard", "fr", "Très grave, régulier", 1.4),
    "laurent": ("Laurent", "fr", "Très grave, lent", 1.1), "remi": ("Rémi", "fr", "Grave, vif", 0.9),
    "etienne": ("Étienne", "fr", "Grave, expressif", 1.15), "fred": ("Fred", "fr", "Grave, régulier", 1.1),
    "lucien": ("Lucien", "fr", "Médium, régulier", 1.0), "philippe": ("Philippe", "fr", "Médium, posé", 1.15),
    "olivier": ("Olivier", "fr", "Médium, régulier", 0.9), "julien": ("Julien", "fr", "Médium, vif", 0.9),
    "fabien": ("Fabien", "fr", "Médium, vivant", 1.55), "simon": ("Simon", "fr", "Clair, posé", 1.0),
    "hugo": ("Hugo", "fr", "Clair, jeune", 1.35),
}
# Vitesse normale de chaque voix française, en secondes par caractère : sert à repérer une phrase ratée.
DEBITS = {"edmond": .0384, "alfred": .0377, "victor": .0384, "henri": .0366, "armand": .0365, "gustave": .0406,
          "bernard": .0362, "laurent": .058, "remi": .0352, "etienne": .0367, "fred": .0396, "lucien": .0427,
          "philippe": .0519, "olivier": .0466, "julien": .0375, "fabien": .0392, "simon": .0497, "hugo": .0419}
VOIX = {**FRANCAISES, **VOIX}
DEFAUT = "edmond"


class VoixIndisponible(Exception):
    pass


def _adresse(voix: str) -> str:
    """Comment nommer une voix auprès du moteur. « .invalid » n'existe pas : rien n'est cherché en ligne."""
    return f"http://jarvis.invalid/{voix}.safetensors" if voix in FRANCAISES else voix


def _signe(f: Path) -> tuple[int, int]:
    return f.stat().st_size, f.stat().st_mtime_ns


def dossier() -> Path:
    if os.environ.get("JARVIS_VOIX"):
        return Path(os.environ["JARVIS_VOIX"])
    a_cote = APPLI.parent / "voix"
    return a_cote if a_cote.is_dir() or (APPLI.parent / "donnees").is_dir() else APPLI / "voix"


def _lier(p: subprocess.Popen):
    """Sous Windows, attache le moteur à Jarvis : il s'arrête avec lui, même si la fenêtre est fermée d'un coup."""
    import ctypes
    from ctypes import wintypes as w

    class Base(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("options", w.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class Limites(ctypes.Structure):
        _fields_ = [("base", Base), ("es", ctypes.c_uint64 * 6), ("memoire", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    groupe, lim = k.CreateJobObjectW(None, None), Limites()
    lim.base.options = 0x2000  # tout arrêter quand le groupe se ferme
    k.SetInformationJobObject(groupe, 9, ctypes.byref(lim), ctypes.sizeof(lim))
    k.AssignProcessToJobObject(groupe, int(p._handle))
    return groupe


class SansBlancs:
    """Laisse passer le son au fil de l'eau, mais raccourcit les blancs (silence ou souffle) à un tiers de seconde."""
    BLOC, GARDE = 480, 33  # 10 ms de son, et le nombre de blocs gardés dans un blanc

    def __init__(self, flux, gain: float = 1.0):
        self.flux, self.reste, self.muets = flux, b"", 0
        self.parole = 0.0  # secondes où l'on entend vraiment quelqu'un
        self.seuil = 900 / gain  # sous ce niveau, c'est un blanc ; il faut le double pour en sortir
        self.elan = collections.deque(maxlen=6)  # 0,06 s d'avance, pour ne pas manger le début du mot suivant

    def read1(self, n: int = 16384) -> bytes:
        while recu := self.flux.read1(n):
            son = self.reste + recu
            fin = len(son) - len(son) % self.BLOC
            self.reste, garde = son[fin:], bytearray()
            for i in range(0, fin, self.BLOC):
                bloc = son[i:i + self.BLOC]
                a = array.array("h", bloc)
                niveau = max(max(a), -min(a))
                if niveau < self.seuil or (self.muets > self.GARDE and niveau < 2 * self.seuil):
                    self.muets += 1
                else:
                    self.muets = 0
                self.parole += 0.01 * (not self.muets)
                if self.muets > self.GARDE:
                    self.elan.append(bloc)
                else:
                    garde += b"".join(self.elan) + bloc
                    self.elan.clear()
            if garde:
                return bytes(garde)
        return b""

    def read(self) -> bytes:
        return b"".join(iter(self.read1, b""))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.flux.close()


def phrases(texte: str) -> list[str]:
    """Découpe en phrases ; les plus courtes restent avec la suivante, car la voix rate plus souvent les mots isolés."""
    res: list[str] = []
    for p in re.findall(r"[^.!?…\n]+[.!?…]*", texte):
        if p := p.strip():
            if res and len(res[-1]) < 25:
                res[-1] += " " + p
            else:
                res.append(p)
    return res or ["…"]


class Verifiees:
    """Le modèle des voix françaises rate environ une phrase sur trente (coupée, ou suivie de bruits) :
    chaque phrase est calculée en entier, sa durée contrôlée, et refaite si besoin avant d'être jouée."""

    def __init__(self, dire, texte: str, debit: float):
        self.dire, self.reste, self.debit = dire, phrases(texte), debit  # débit : secondes par caractère

    def _une(self, phrase: str) -> bytes:
        prevu, essais = self.debit * len(phrase), []
        for _ in range(3):
            son, parole = bytearray(), 0.0
            with self.dire(phrase) as flux:
                while morceau := flux.read1():
                    son += morceau
                    if len(son) > (1.7 * prevu + 1.5) * 48000:
                        break  # la voix divague : inutile d'attendre la fin
                parole = flux.parole
            if 0.7 * prevu - 0.1 < parole < 1.5 * prevu + 0.4:
                return bytes(son)
            essais.append((abs(parole - prevu), bytes(son)))
        return min(essais)[1]

    def read1(self, _n: int = 0) -> bytes:
        return self._une(self.reste.pop(0)) if self.reste else b""

    def read(self) -> bytes:
        return b"".join(iter(self.read1, b""))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.reste.clear()


class Moteur:
    def __init__(self, base: Path | None = None):
        self.base = base or dossier()
        self.exe = self.base / "moteur" / "pocket-tts.exe"
        self.francaises = APPLI / "voix-francaises"
        self.verrou = threading.Lock()
        self.p: subprocess.Popen | None = None
        self.francais = False  # quelle version du modèle tourne
        self.port = 0

    def disponibles(self) -> list[str]:
        """Les voix du catalogue, sans les voix françaises dont le fichier n'est pas sur ce PC."""
        return [v for v in VOIX if v not in FRANCAISES or self.fichier(v).is_file()]

    def fichier(self, voix: str) -> Path:
        return self.francaises / f"{voix}.safetensors"

    def retenue(self, voix: str) -> str:
        """La voix demandée, sinon celle par défaut, sinon la première présente."""
        d = self.disponibles()
        return next((v for v in (voix, DEFAUT, *FRANCAISES, "charles") if v in d), d[0])

    def _ranger(self) -> None:
        """Le moteur ne lit nos voix que dans sa réserve, sous un nom calculé : on les y accroche sans les copier."""
        reserve = self.base / ".cache" / "pocket_tts"
        reserve.mkdir(parents=True, exist_ok=True)
        for v in FRANCAISES:
            f, cible = self.fichier(v), reserve / (hashlib.sha256(_adresse(v).encode()).hexdigest() + ".safetensors")
            if not f.is_file():
                continue
            if cible.exists() and _signe(cible) == _signe(f):
                continue
            try:
                cible.unlink(missing_ok=True)
                try:
                    os.link(f, cible)
                except OSError:  # l'appli et les voix sont sur deux disques
                    shutil.copy2(f, cible)
            except OSError:
                pass  # un autre Jarvis ouvert s'en sert : la voix y est déjà

    def present(self) -> bool:
        return os.name == "nt" and self.exe.is_file()

    def demarrer(self, voix: str = DEFAUT, patience: float = 60) -> None:
        """Lance le moteur avec la version qui convient à la voix (3 secondes), sauf si elle tourne déjà."""
        if not self.present():
            raise VoixIndisponible("Les voix naturelles ne sont pas installées.")
        voix = self.retenue(voix)
        francais = voix in FRANCAISES
        with self.verrou:
            if self.p and self.p.poll() is None:
                if self.francais == francais:
                    return
                self.p.kill()
                self.p.wait()
            self.francais = francais
            self._ranger()
            with socket.socket() as s:  # un port libre, différent à chaque fois
                s.bind(("127.0.0.1", 0))
                self.port = s.getsockname()[1]
            self.p = subprocess.Popen(
                [str(self.exe), "serve", "--host", "127.0.0.1", "--port", str(self.port), "--quantize",
                 *(["--config", str(APPLI / "noyau" / "francais.yaml")] if francais else ["--language", "french_24l"]),
                 "--default-voice", _adresse(voix)],
                env={**os.environ, "HF_HOME": str(self.base / "modeles"), "USERPROFILE": str(self.base)},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._groupe = _lier(self.p)
            fin = time.monotonic() + patience
            while time.monotonic() < fin and self.p.poll() is None:
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2).close()
                    return
                except OSError:
                    time.sleep(0.2)
            self.p.kill()
            raise VoixIndisponible("Le moteur de voix ne démarre pas.")

    def lire(self, texte: str, voix: str):
        """Renvoie un flux de son brut (24 000 Hz, 16 bits, mono) qui arrive au fur et à mesure."""
        voix, texte = self.retenue(voix), preparer(texte) or "…"
        self.demarrer(voix)
        if voix in DEBITS:
            return Verifiees(lambda p: self._lire(p, voix), texte, DEBITS[voix])
        return self._lire(texte, voix)

    def _lire(self, texte: str, voix: str) -> SansBlancs:
        corps = urllib.parse.urlencode({"text": texte, "voice_url": _adresse(voix)})
        try:
            r = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/tts", corps.encode(), timeout=60)
            entete = r.read(44)
        except OSError as e:
            raise VoixIndisponible("Le moteur de voix ne répond pas.") from e
        if entete[:4] != b"RIFF" or entete[36:40] != b"data":
            r.close()
            raise VoixIndisponible("Le moteur de voix a renvoyé un son illisible.")
        return SansBlancs(r, VOIX[voix][3])


def installer(base: Path | None = None) -> None:
    """Télécharge le moteur, puis les voix. Environ 3 Go une fois installé."""
    if os.name != "nt":
        raise VoixIndisponible("Les voix naturelles s'installent sous Windows seulement.")
    m = Moteur(base)
    m.base.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(m.base).free < 4 * 10**9:
        raise VoixIndisponible(f"Il faut 4 Go libres dans {m.base}.")
    if not m.present():
        print("Téléchargement du moteur…", flush=True)
        octets = urllib.request.urlopen(ARCHIVE[0], timeout=60, context=certificats()).read()
        if hashlib.sha256(octets).hexdigest() != ARCHIVE[1]:
            raise VoixIndisponible("Le fichier reçu n'est pas le bon : installation arrêtée.")
        m.exe.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(octets)) as z:
            for nom in z.namelist():
                if nom.endswith(("/pocket-tts.exe", "/LICENSE")):
                    (m.exe.parent / nom.rsplit("/", 1)[1]).write_bytes(z.read(nom))
    print("Téléchargement des voix (deux fois 700 Mo, puis 25 Mo par voix)…", flush=True)
    for i, cle in enumerate(m.disponibles(), 1):
        m.demarrer(cle, patience=1800)
        with m.lire("Bonjour.", cle) as r:
            r.read()
        print(f"  {i}/{len(m.disponibles())} {VOIX[cle][0]}", flush=True)
    m.p.kill()
    m.p.wait()
    print("Les voix sont prêtes. Relancez Jarvis.")
