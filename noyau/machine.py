"""État du PC : processeur, mémoire, disque et carte graphique. Rien ne quitte l'ordinateur."""
from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path

_verrou = threading.Lock()
_avant: tuple[int, int] | None = None
_garde: tuple[float, dict] = (0.0, {})
_nvidia: tuple | None = None  # (bibliothèque du pilote, carte) ; vide si ce PC n'a pas de carte NVIDIA


def _processeur() -> int | None:
    global _avant
    import ctypes
    t = [ctypes.c_uint64() for _ in range(3)]
    ctypes.WinDLL("kernel32").GetSystemTimes(*map(ctypes.byref, t))
    libre, total = t[0].value, t[1].value + t[2].value  # le temps « noyau » contient déjà le temps libre
    avant, _avant = _avant, (libre, total)
    if not avant or total <= avant[1]:
        return None
    return round(100 * (1 - (libre - avant[0]) / (total - avant[1])))


def _memoire() -> int:
    import ctypes

    class Etat(ctypes.Structure):
        _fields_ = [("taille", ctypes.c_ulong), ("part", ctypes.c_ulong), ("reste", ctypes.c_uint64 * 7)]

    e = Etat()
    e.taille = ctypes.sizeof(e)
    ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(e))
    return e.part


def _ouvrir_nvidia() -> tuple:
    import ctypes
    try:
        n, carte = ctypes.CDLL("nvml.dll" if os.name == "nt" else "libnvidia-ml.so.1"), ctypes.c_void_p()
        return (n, carte) if not n.nvmlInit_v2() and not n.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(carte)) else ()
    except (OSError, AttributeError):
        return ()


def _graphique() -> dict:
    """Demande directement au pilote : 1 ms, contre 140 pour lancer le programme nvidia-smi."""
    global _nvidia
    import ctypes
    if _nvidia is None:
        _nvidia = _ouvrir_nvidia()
    if not _nvidia:
        return {}
    n, carte = _nvidia
    parts, degres = (ctypes.c_uint * 2)(), ctypes.c_uint()  # activité du calcul, puis de la mémoire
    if n.nvmlDeviceGetUtilizationRates(carte, parts) or n.nvmlDeviceGetTemperature(carte, 0, ctypes.byref(degres)):
        return {}
    return {"graphique": parts[0], "degres": degres.value}


def etat() -> dict:
    """Seules les mesures disponibles sur ce PC sont renvoyées."""
    global _garde
    with _verrou:
        if time.monotonic() - _garde[0] < 1.5:
            return _garde[1]
        d = shutil.disk_usage(Path(__file__).anchor or "/")
        r = {"disque": round(100 * d.used / d.total), "libre": round(d.free / 1e9)}
        if os.name == "nt":
            p = _processeur()
            r |= {"memoire": _memoire()} | ({} if p is None else {"processeur": p})
        r |= _graphique()
        _garde = (time.monotonic(), r)
        return r
