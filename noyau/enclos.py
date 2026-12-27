"""L'enclos : le code écrit par Jarvis s'exécute à part, sans Internet et sans accès à vos fichiers.

Windows sait enfermer un programme (« AppContainer », la méthode de Chrome). Rien n'est inscrit dans Windows et aucun
compte n'est créé : l'enclos n'existe que le temps du programme. Il ne voit que son dossier de travail et une copie des outils.
S'il ne peut pas être mis en place, rien n'est lancé.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
from ctypes import wintypes as w
from dataclasses import dataclass
from pathlib import Path

NOM = "Jarvis.Atelier"
MEMOIRE, PROCESSUS, DUREE, SORTIE = 2 * 2**30, 40, 60, 60_000  # octets, nombre, secondes, caractères gardés


class EnclosIndisponible(Exception):
    """L'enclos ne peut pas être mis en place : le programme n'est pas lancé."""


@dataclass
class Resultat:
    code: int | None       # code de sortie du programme ; None s'il a été coupé
    sortie: str
    duree: float
    coupe: str = ""        # « temps » ou « stop »


class _Demarrage(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("bureau", w.LPWSTR), ("titre", w.LPWSTR), ("x", w.DWORD), ("y", w.DWORD), ("dx", w.DWORD),
                ("dy", w.DWORD), ("cx", w.DWORD), ("cy", w.DWORD), ("fond", w.DWORD), ("drapeaux", w.DWORD), ("montrer", w.WORD), ("r2", w.WORD),
                ("r3", ctypes.c_void_p), ("entree", w.HANDLE), ("sortie", w.HANDLE), ("erreur", w.HANDLE), ("attributs", ctypes.c_void_p)]


class _Processus(ctypes.Structure):
    _fields_ = [("processus", w.HANDLE), ("fil", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class _Limites(ctypes.Structure):
    _fields_ = [("t1", ctypes.c_int64), ("t2", ctypes.c_int64), ("drapeaux", w.DWORD), ("min", ctypes.c_size_t), ("max", ctypes.c_size_t),
                ("processus", w.DWORD), ("affinite", ctypes.c_size_t), ("priorite", w.DWORD), ("ordre", w.DWORD), ("io", ctypes.c_uint64 * 6),
                ("m1", ctypes.c_size_t), ("memoire", ctypes.c_size_t), ("m3", ctypes.c_size_t), ("m4", ctypes.c_size_t)]


def disponible() -> bool:
    return sys.platform == "win32"


def _verifier(ok, quoi: str):
    if not ok:
        raise EnclosIndisponible(f"{quoi} : {ctypes.WinError(ctypes.get_last_error()).strerror}")
    return ok


def _sid() -> tuple[int, str]:
    """L'identité de l'enclos : elle se calcule à partir de son nom, rien n'est enregistré dans Windows."""
    userenv, advapi, k = (ctypes.WinDLL(x, use_last_error=True) for x in ("userenv", "advapi32", "kernel32"))
    sid, texte = ctypes.c_void_p(), w.LPWSTR()
    if userenv.DeriveAppContainerSidFromAppContainerName(ctypes.c_wchar_p(NOM), ctypes.byref(sid)):
        raise EnclosIndisponible("Windows refuse de créer l'enclos.")
    _verifier(advapi.ConvertSidToStringSidW(sid, ctypes.byref(texte)), "Identité de l'enclos")
    valeur = texte.value
    k.LocalFree(ctypes.cast(texte, ctypes.c_void_p))
    return sid.value, valeur


def ouvrir_a_l_enclos(dossier: Path, ecrire: bool) -> None:
    """Donne à l'enclos le droit de lire, ou d'écrire, dans un dossier créé par Jarvis. Jamais appelé sur vos dossiers."""
    r = subprocess.run(["icacls", str(dossier), "/grant", f"*{_sid()[1]}:(OI)(CI){'M' if ecrire else 'RX'}", "/Q"],
                       capture_output=True, creationflags=0x08000000, timeout=60)
    if r.returncode:
        raise EnclosIndisponible("Le dossier de travail n'a pas pu être ouvert à l'enclos.")


def _pret(dossier: Path) -> bool:
    """La copie est-elle complète, et toujours à l'endroit où l'enclos a reçu le droit de la lire ? Un dossier recopié ailleurs perd ce droit."""
    marque = dossier / "pret"
    if not marque.exists():
        return False
    if marque.read_text("utf-8") != str(dossier):
        ouvrir_a_l_enclos(dossier, False)
        marque.write_text(str(dossier), "utf-8")
    return True


def trousse(racine: Path) -> dict[str, Path]:
    """Copie de Python et de Node pour l'enclos, qui n'a pas accès à ceux du PC. Faite une seule fois."""
    outils, python = {}, racine / f"python-{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}"
    base = Path(sys.base_prefix)
    if not _pret(python):
        shutil.rmtree(python, ignore_errors=True)
        python.mkdir(parents=True)
        for f in base.iterdir():
            if f.is_file() and f.suffix.lower() in (".exe", ".dll"):
                shutil.copy2(f, python)
        shutil.copytree(base / "DLLs", python / "DLLs")
        shutil.copytree(base / "Lib", python / "Lib", ignore=shutil.ignore_patterns(
            "test", "tests", "__pycache__", "site-packages", "idlelib", "tkinter", "turtledemo", "ensurepip"))
        ouvrir_a_l_enclos(python, False)
        (python / "pret").write_text(str(python), "utf-8")
    outils["python"] = python / "python.exe"
    if node := shutil.which("node"):
        d = racine / f"node-{int(os.path.getmtime(node))}"
        if not _pret(d):
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True)
            shutil.copy2(node, d / "node.exe")
            ouvrir_a_l_enclos(d, False)
            (d / "pret").write_text(str(d), "utf-8")
        outils["node"] = d / "node.exe"
    return outils


def _environnement(commande: list, dossier: Path, temporaire: Path) -> str:
    """Un environnement neuf : aucune de vos variables (clés, chemins, nom) n'est transmise."""
    windows = os.environ.get("SystemRoot", r"C:\Windows")
    env = {"SystemRoot": windows, "windir": windows, "SystemDrive": windows[:2], "ComSpec": windows + r"\System32\cmd.exe",
           "PATHEXT": ".COM;.EXE;.BAT;.CMD", "PATH": os.pathsep.join([str(Path(commande[0]).parent), windows + r"\System32", windows]),
           "TEMP": str(temporaire), "TMP": str(temporaire), "APPDATA": str(temporaire), "LOCALAPPDATA": str(temporaire),
           "USERPROFILE": str(dossier), "HOME": str(dossier),
           "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", "NO_COLOR": "1", "CI": "1"}
    return "\0".join(f"{a}={b}" for a, b in sorted(env.items(), key=lambda x: x[0].upper())) + "\0\0"


def _jeton() -> w.HANDLE:
    """Une identité restreinte, tirée de la vôtre : elle n'a plus aucun droit sur vos fichiers ni sur le réseau."""
    k, nt, advapi = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ntdll"), ctypes.WinDLL("advapi32", use_last_error=True)
    k.GetCurrentProcess.restype = w.HANDLE
    advapi.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    nt.NtCreateLowBoxToken.argtypes = [ctypes.POINTER(w.HANDLE), w.HANDLE, w.DWORD, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
    mien, neuf = w.HANDLE(), w.HANDLE()
    _verifier(advapi.OpenProcessToken(k.GetCurrentProcess(), 0x2 | 0x8 | 0x1 | 0x80, ctypes.byref(mien)), "Identité de l'enclos")
    try:
        if nt.NtCreateLowBoxToken(ctypes.byref(neuf), mien, 0xF01FF, None, _sid()[0], 0, None, 0, None):
            raise EnclosIndisponible("Windows refuse de créer l'enclos.")
    finally:
        k.CloseHandle(mien)
    return neuf


def _windows():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k.TerminateJobObject.argtypes = k.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
    k.ResumeThread.argtypes = k.CloseHandle.argtypes = [w.HANDLE]
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    k.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    k.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
    k.CreateProcessAsUserW = ctypes.WinDLL("advapi32", use_last_error=True).CreateProcessAsUserW
    k.CreateProcessAsUserW.argtypes = [w.HANDLE, w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD, ctypes.c_void_p, w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]
    return k


def lancer(commande: list, dossier: Path, duree: float = DUREE, arret=None, saisie: str = "") -> Resultat:
    """Lance un programme dans l'enclos et attend sa fin. arret : l'objet de cerveaux.py qui porte votre « stop ».
    saisie : ce que le programme lira comme si on le tapait au clavier."""
    if not disponible():
        raise EnclosIndisponible("L'enclos n'existe que sous Windows.")
    import msvcrt
    k = _windows()
    temporaire = dossier / ".tmp"
    temporaire.mkdir(exist_ok=True)
    lire, ecrire = os.pipe()
    if saisie:
        (temporaire / "saisie").write_bytes(saisie.encode())
    rien = os.open(temporaire / "saisie" if saisie else os.devnull, os.O_RDONLY | os.O_BINARY)
    for f in (ecrire, rien):
        os.set_inheritable(f, True)
    travail = jeton = None
    try:
        # 1. L'enclos n'a aucune permission (ni Internet, ni vos fichiers), et seuls ces deux tuyaux le traversent.
        jeton = _jeton()
        taille = ctypes.c_size_t()
        k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(taille))
        attributs = ctypes.create_string_buffer(taille.value)
        _verifier(k.InitializeProcThreadAttributeList(attributs, 1, 0, ctypes.byref(taille)), "Préparation de l'enclos")
        tuyaux = (w.HANDLE * 2)(msvcrt.get_osfhandle(rien), msvcrt.get_osfhandle(ecrire))
        _verifier(k.UpdateProcThreadAttribute(attributs, 0, 0x20002, tuyaux, ctypes.sizeof(tuyaux), None, None), "Tuyaux de l'enclos")
        d = _Demarrage(cb=ctypes.sizeof(_Demarrage), drapeaux=0x100, entree=tuyaux[0], sortie=tuyaux[1], erreur=tuyaux[1], attributs=ctypes.addressof(attributs))
        # 2. Des limites : mémoire, nombre de programmes, et tout s'arrête avec Jarvis.
        travail = _verifier(k.CreateJobObjectW(None, None), "Limites de l'enclos")
        limites = _Limites(drapeaux=0x2000 | 0x8 | 0x200 | 0x400, processus=PROCESSUS, memoire=MEMOIRE)
        _verifier(k.SetInformationJobObject(travail, 9, ctypes.byref(limites), ctypes.sizeof(limites)), "Limites de l'enclos")
        interdits = w.DWORD(0xFF)  # presse-papiers, fenêtres des autres programmes, réglages d'écran, fermeture de session
        _verifier(k.SetInformationJobObject(travail, 4, ctypes.byref(interdits), 4), "Limites de l'enclos")
        # 3. Créé à l'arrêt, sans fenêtre ; il ne démarre qu'une fois les limites posées.
        env = ctypes.create_unicode_buffer(_environnement(commande, dossier, temporaire))
        ligne = ctypes.create_unicode_buffer(subprocess.list2cmdline(map(str, commande)))
        p, debut = _Processus(), time.monotonic()
        _verifier(k.CreateProcessAsUserW(jeton, str(commande[0]), ligne, None, None, True, 0x4 | 0x08000000 | 0x400 | 0x80000 | 0x4000,
                                   env, str(dossier), ctypes.byref(d), ctypes.byref(p)), "Lancement dans l'enclos")
        os.close(ecrire)
        ecrire = -1
        try:
            if not k.AssignProcessToJobObject(travail, p.processus):
                k.TerminateProcess(p.processus, 1)
                raise EnclosIndisponible("Les limites n'ont pas pu être posées.")
            morceaux: list[bytes] = []

            def suivre():
                garde = 0
                while x := os.read(lire, 65536):
                    if garde < 4 * SORTIE:  # la suite est lue pour ne pas bloquer le programme, mais pas gardée
                        morceaux.append(x)
                        garde += len(x)
            fil = threading.Thread(target=suivre, daemon=True)
            fil.start()
            k.ResumeThread(p.fil)
            coupe = ""
            while not coupe and k.WaitForSingleObject(p.processus, 100):
                coupe = "stop" if arret and arret.demande.is_set() else "temps" if time.monotonic() - debut > duree else ""
            code = w.DWORD()
            k.GetExitCodeProcess(p.processus, ctypes.byref(code))
            k.TerminateJobObject(travail, 1)  # rien ne survit, même un programme lancé par le programme
            k.WaitForSingleObject(p.processus, 2000)
            fil.join(2)
        finally:
            k.CloseHandle(p.fil)
            k.CloseHandle(p.processus)
        if not coupe and code.value in (0xC0000022, 0xC0000135, 0xC0000142):  # Windows n'a pas pu démarrer le programme : ce n'est pas un échec du code
            raise EnclosIndisponible("Le programme n'a pas pu démarrer dans l'enclos.")
        texte = b"".join(morceaux).decode("utf-8", "replace").replace("\r\n", "\n")
        if len(texte) > SORTIE:
            texte = texte[:SORTIE // 4] + "\n[…]\n" + texte[-3 * SORTIE // 4:]
        return Resultat(None if coupe else ctypes.c_int32(code.value).value, texte, time.monotonic() - debut, coupe)
    finally:
        for x in filter(None, (travail, jeton)):
            k.CloseHandle(x)
        for f in (lire, rien, ecrire):
            if f >= 0:
                os.close(f)
