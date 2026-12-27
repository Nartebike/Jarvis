"""Chiffre les clés avec la protection intégrée à Windows (DPAPI) : seul votre compte, sur ce PC, peut les relire."""
from __future__ import annotations

import base64
import os

MARQUE = "dpapi:"
_SEL = b"jarvis-pc"


def _dpapi(octets: bytes, chiffrer: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Bloc(ctypes.Structure):
        _fields_ = [("taille", wintypes.DWORD), ("donnees", ctypes.c_void_p)]

    def bloc(b: bytes) -> Bloc:
        return Bloc(len(b), ctypes.cast(ctypes.c_char_p(b), ctypes.c_void_p))

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    liberer = ctypes.WinDLL("kernel32").LocalFree
    liberer.argtypes, liberer.restype = [ctypes.c_void_p], ctypes.c_void_p
    f = crypt.CryptProtectData if chiffrer else crypt.CryptUnprotectData
    f.argtypes = [ctypes.POINTER(Bloc), ctypes.c_void_p, ctypes.POINTER(Bloc), ctypes.c_void_p, ctypes.c_void_p,
                  wintypes.DWORD, ctypes.POINTER(Bloc)]
    f.restype = wintypes.BOOL
    sortie = Bloc()
    if not f(ctypes.byref(bloc(octets)), None, ctypes.byref(bloc(_SEL)), None, None, 1, ctypes.byref(sortie)):  # 1 : sans fenêtre
        raise OSError(ctypes.get_last_error(), "protection de Windows indisponible")
    try:
        return ctypes.string_at(sortie.donnees, sortie.taille)
    finally:
        liberer(sortie.donnees)


def fermer(secret: str) -> str:
    """Texte à enregistrer. Hors de Windows, il reste tel quel (le fichier n'est lisible que par votre compte)."""
    if os.name != "nt" or not secret or secret.startswith(MARQUE):
        return secret
    return MARQUE + base64.b64encode(_dpapi(secret.encode(), True)).decode()


def ouvrir(texte: str) -> str:
    """Rend le secret, ou une chaîne vide s'il vient d'un autre PC ou d'un autre compte."""
    if not texte.startswith(MARQUE):
        return texte
    try:
        return _dpapi(base64.b64decode(texte[len(MARQUE):]), False).decode()
    except (OSError, ValueError, AttributeError):
        return ""
