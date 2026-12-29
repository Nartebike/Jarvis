"""Le dictionnaire français déjà présent dans Windows. Lecture seule : Jarvis n'y ajoute jamais de mot."""
from __future__ import annotations

import ctypes as c
import sys
import threading
from functools import lru_cache

_fil = threading.local()


def _verificateur():
    if not hasattr(_fil, "v"):
        _fil.v = None
        try:
            from .boutons import _Guid, _m
            c.WinDLL("ole32").CoInitializeEx(None, 0)
            usine, oui, v = c.c_void_p(), c.c_int(), c.c_void_p()
            c.OleDLL("ole32").CoCreateInstance(c.byref(_Guid.lire("7ab36653-1796-484b-bdfa-e74f1db7c1dc")), None, 1, c.byref(_Guid.lire("8e018a9d-2415-4677-bf08-794ea61f94bb")), c.byref(usine))
            _m(usine, 4, "fr-FR", c.byref(oui), types=[c.c_wchar_p, c.c_void_p])
            if oui.value:
                _m(usine, 5, "fr-FR", c.byref(v), types=[c.c_wchar_p, c.c_void_p])
                _fil.v = v
        except (OSError, ImportError, AttributeError, ValueError):
            pass  # pas de dictionnaire français sur ce PC : on fait sans
    return _fil.v


@lru_cache(1024)
def proposer(mot: str) -> tuple[str, ...]:
    """Les mots français les plus proches, d'après Windows."""
    if sys.platform != "win32" or not (v := _verificateur()):
        return ()
    from .boutons import _m, _rendre
    liste, trouves = c.c_void_p(), []
    try:
        _m(v, 5, mot, c.byref(liste), types=[c.c_wchar_p, c.c_void_p])
        while len(trouves) < 12:
            p, n = c.c_void_p(), c.c_ulong()
            _m(liste, 3, 1, c.byref(p), c.byref(n), types=[c.c_ulong, c.c_void_p, c.c_void_p])
            if not n.value:
                break
            trouves.append(c.wstring_at(p))
            c.windll.ole32.CoTaskMemFree(p)
    except OSError:
        pass
    finally:
        _rendre(liste)
    return tuple(trouves)


@lru_cache(4096)
def connu(mot: str) -> bool:
    """Ce mot est-il français ? Oui aussi quand on ne peut pas le savoir."""
    mot = mot.strip("'’").lower()
    if not mot or sys.platform != "win32" or not (v := _verificateur()):
        return True
    from .boutons import _m, _rendre
    fautes, faute = c.c_void_p(), c.c_void_p()
    try:
        _m(v, 4, mot, c.byref(fautes), types=[c.c_wchar_p, c.c_void_p])
        _m(fautes, 3, c.byref(faute), types=[c.c_void_p])
        return not faute
    except OSError:
        return True
    finally:
        _rendre(faute)
        _rendre(fautes)
