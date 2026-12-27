"""Ouvrir, mesurer, retoucher et enregistrer une image avec GDI+, fourni avec Windows : aucune bibliothèque à installer.

Une image vit en mémoire ; seul le gardien écrit sur le disque.
"""
from __future__ import annotations

import ctypes
import struct
import sys
import threading
from ctypes import byref, c_float, c_int, c_uint, c_uint32, c_void_p

MAX_PIXELS = 150_000_000
FORMATS = (".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff")


class ImageIllisible(Exception):
    """Message prêt à être dit."""


class Vu(str):
    """Le résultat d'une action, accompagné d'images pour l'IA. resume : ce qui en reste dans la conversation."""
    images: list[bytes] = []
    resume = ""

    @classmethod
    def avec(cls, texte: str, images: list[bytes], resume: str) -> "Vu":
        v = cls(texte)
        v.images, v.resume = images, resume
        return v


class _Guid(ctypes.Structure):
    _fields_ = [("a", c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def lire(cls, t: str) -> "_Guid":
        p = t.split("-")
        return cls(int(p[0], 16), int(p[1], 16), int(p[2], 16), (ctypes.c_ubyte * 8)(*bytes.fromhex(p[3] + p[4])))


class _Info(ctypes.Structure):
    _fields_ = [("id", c_uint32), ("taille", c_uint32), ("type", ctypes.c_uint16), ("valeur", c_void_p)]


class _Option(ctypes.Structure):
    _fields_ = [("nombre", c_uint32), ("genre", _Guid), ("n", c_uint32), ("type", c_uint32), ("valeur", c_void_p)]


class _Verrou(ctypes.Structure):
    _fields_ = [("l", c_uint), ("h", c_uint), ("pas", c_int), ("format", c_int), ("debut", c_void_p), ("r", c_void_p)]


class _Flou(ctypes.Structure):
    _fields_ = [("rayon", c_float), ("bords", c_int)]


_ENCODEURS = {"jpeg": "557CF401-1A04-11D3-9A73-0000F81EF32E", "png": "557CF406-1A04-11D3-9A73-0000F81EF32E", "tiff": "557CF405-1A04-11D3-9A73-0000F81EF32E"}
_QUALITE, _EFFETS = "1D5BE4B5-FA4A-452D-9CDD-5DB35105E7EB", {
    "flou": "633C80A4-1843-482B-9EF2-BE2834C5FDD4", "nettete": "63CBF3EE-C526-402C-8F71-62C540BF5142",
    "melange": "718F2615-7933-40E3-A511-5F68FE14DD74", "courbes": "A7CE72A9-0F7F-40D7-B3CC-D0C02D5C3212"}
_COULEURS24, _COULEURS32 = 0x21808, 0x26200A  # 24 bits, et 32 bits avec transparence
_ROTATIONS = {2: 4, 3: 2, 4: 6, 5: 5, 6: 1, 7: 7, 8: 3}  # sens noté par l'appareil → rotation à faire

_g = None
_debut = threading.Lock()


def _gdi():
    """Démarre GDI+ au premier besoin seulement."""
    global _g
    if sys.platform != "win32":
        raise ImageIllisible("Les images ne sont prises en charge que sous Windows.")
    with _debut:
        if _g is None:
            g = ctypes.WinDLL("gdiplus")
            entree = (ctypes.c_byte * 24)()
            entree[0] = 1
            if g.GdiplusStartup(byref(ctypes.c_size_t()), entree, None):
                raise ImageIllisible("Windows n'arrive pas à ouvrir les images.")
            g.GdipCreateEffect.argtypes = [_Guid, c_void_p]
            g.GdipRotateWorldTransform.argtypes = [c_void_p, c_float, c_int]
            g.GdipTranslateWorldTransform.argtypes = [c_void_p, c_float, c_float, c_int]
            for f in ("GdipDisposeImage", "GdipDeleteGraphics", "GdipDeleteEffect"):
                getattr(g, f).argtypes = [c_void_p]
            _g = g
    return _g


def _flux(octets: bytes | None = None):
    s = ctypes.WinDLL("shlwapi")
    s.SHCreateMemStream.restype, s.SHCreateMemStream.argtypes = c_void_p, [ctypes.c_char_p, c_uint]
    return s, c_void_p(s.SHCreateMemStream(octets, len(octets or b"")))


def _liberer(objet: c_void_p) -> None:
    if objet:  # IUnknown::Release
        table = ctypes.cast(ctypes.cast(objet, ctypes.POINTER(c_void_p))[0], ctypes.POINTER(c_void_p))
        ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(table[2])(objet)


class Image:
    """with Image.ouvrir(octets) as i: … Les méthodes de retouche rendent une nouvelle image ou changent celle-ci, jamais le fichier."""

    def __init__(self, p: c_void_p, flux: c_void_p | None = None):
        self.p, self.flux = p, flux

    # --- vie d'une image
    @classmethod
    def ouvrir(cls, octets: bytes) -> "Image":
        g, p = _gdi(), c_void_p()
        _, flux = _flux(octets)
        if g.GdipCreateBitmapFromStream(flux, byref(p)) or not p:
            _liberer(flux)
            raise ImageIllisible("Je ne sais pas lire cette image. Je lis les formats JPEG, PNG, BMP, GIF et TIFF.")
        i = cls(p, flux)
        l, h = i.taille
        if l * h > MAX_PIXELS:
            i.fermer()
            raise ImageIllisible("Cette image est trop grande pour être ouverte.")
        sens = i.infos().get("sens", 1)
        if sens in _ROTATIONS:  # photo prise de côté : on la redresse, comme le font les logiciels
            g.GdipImageRotateFlip(p, _ROTATIONS[sens])
            g.GdipRemovePropertyItem(p, 0x0112)
        return i

    @classmethod
    def de_windows(cls, hbitmap) -> "Image":
        p = c_void_p()
        if _gdi().GdipCreateBitmapFromHBITMAP(c_void_p(hbitmap), None, byref(p)):
            raise ImageIllisible("L'écran n'a pas pu être lu.")
        return cls(p)

    def fermer(self) -> None:
        if self.p:
            _g.GdipDisposeImage(self.p)
            _liberer(self.flux)
            self.p = self.flux = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.fermer()

    @property
    def taille(self) -> tuple[int, int]:
        l, h = c_uint(), c_uint()
        _g.GdipGetImageWidth(self.p, byref(l))
        _g.GdipGetImageHeight(self.p, byref(h))
        return l.value, h.value

    # --- ce que l'appareil photo a noté
    def _info(self, ident: int):
        n = c_uint()
        if _g.GdipGetPropertyItemSize(self.p, ident, byref(n)) or not n.value:
            return None
        tampon = ctypes.create_string_buffer(n.value)
        if _g.GdipGetPropertyItem(self.p, ident, n, tampon):
            return None
        i = _Info.from_buffer(tampon)
        brut = ctypes.string_at(i.valeur, i.taille) if i.valeur else b""
        try:
            if i.type == 2:
                return brut.split(b"\0")[0].decode("utf-8", "replace").strip()
            if i.type == 3:
                return struct.unpack_from("<H", brut)[0]
            if i.type in (5, 10):
                a, b = struct.unpack_from("<II" if i.type == 5 else "<ii", brut)
                return a / b if b else None
        except struct.error:
            pass
        return None

    def infos(self) -> dict:
        noms = {"sens": 0x0112, "appareil": 0x0110, "objectif": 0xA434, "date": 0x9003, "pose": 0x829A, "ouverture": 0x829D, "iso": 0x8827, "focale": 0x920A}
        return {k: v for k, i in noms.items() if (v := self._info(i))}

    def _reprendre_infos(self, source: "Image") -> None:
        """La copie garde la date, l'appareil et le profil de couleurs de l'original, mais pas le lieu (GPS)."""
        n = c_uint()
        if _g.GdipGetPropertyCount(source.p, byref(n)) or not n.value:
            return
        idents = (c_uint32 * n.value)()
        _g.GdipGetPropertyIdList(source.p, n, idents)
        for ident in idents:
            if ident <= 0x1F or ident in (0x0112, 0x8825) or 0x5010 <= ident <= 0x503B:  # GPS, sens, vignette
                continue
            t = c_uint()
            if not _g.GdipGetPropertyItemSize(source.p, ident, byref(t)) and t.value:
                tampon = ctypes.create_string_buffer(t.value)
                if not _g.GdipGetPropertyItem(source.p, ident, t, tampon):
                    _g.GdipSetPropertyItem(self.p, tampon)

    # --- géométrie
    def dessiner(self, l: int, h: int, zone: tuple[int, int, int, int] | None = None, angle: float = 0, zoom: float = 1) -> "Image":
        """Nouvelle image de l × h pixels, tirée de zone (x, y, largeur, hauteur)."""
        g, p, toile = _gdi(), c_void_p(), c_void_p()
        x, y, zl, zh = zone or (0, 0, *self.taille)
        l, h = max(1, round(l)), max(1, round(h))
        if g.GdipCreateBitmapFromScan0(l, h, 0, _COULEURS24, None, byref(p)):
            raise ImageIllisible("Pas assez de mémoire pour cette image.")
        neuve = Image(p)
        try:
            g.GdipGetImageGraphicsContext(p, byref(toile))
            g.GdipGraphicsClear(toile, 0xFFFFFFFF)
            g.GdipSetInterpolationMode(toile, 7)  # la meilleure qualité
            g.GdipSetPixelOffsetMode(toile, 4)
            if angle:
                g.GdipTranslateWorldTransform(toile, l / 2, h / 2, 0)
                g.GdipRotateWorldTransform(toile, angle, 0)
                dl, dh = round(l * zoom), round(h * zoom)
                cible = (-dl // 2, -dh // 2, dl, dh)
            else:
                cible = (0, 0, l, h)
            attributs = c_void_p()
            g.GdipCreateImageAttributes(byref(attributs))
            g.GdipSetImageAttributesWrapMode(attributs, 3, 0, 0)  # sans liseré sur les bords
            echec = g.GdipDrawImageRectRectI(toile, self.p, *cible, x, y, zl, zh, 2, attributs, None, None)
            g.GdipDisposeImageAttributes(attributs)
            if echec:
                raise ImageIllisible("Cette image est abîmée.")
        except BaseException:
            neuve.fermer()
            raise
        finally:
            if toile:
                g.GdipDeleteGraphics(toile)
        return neuve

    def reduire(self, cote: int) -> "Image":
        l, h = self.taille
        r = min(1, cote / max(l, h))
        return self.dessiner(l * r, h * r)

    # --- couleurs
    def _effet(self, nom: str, reglages) -> None:
        g, e = _gdi(), c_void_p()
        if g.GdipCreateEffect(_Guid.lire(_EFFETS[nom]), byref(e)):
            raise ImageIllisible("Cette retouche n'est pas possible sur ce PC.")
        try:
            if g.GdipSetEffectParameters(e, byref(reglages), ctypes.sizeof(reglages)) or g.GdipBitmapApplyEffect(self.p, e, None, 0, None, None):
                raise ImageIllisible("La retouche a échoué.")
        finally:
            g.GdipDeleteEffect(e)

    def courbes(self, rouge: list[int], vert: list[int], bleu: list[int]) -> None:
        """Une table de 256 valeurs par couleur."""
        self._effet("courbes", (ctypes.c_ubyte * 1024)(*bleu, *vert, *rouge, *range(256)))

    def saturer(self, s: float) -> None:
        """0 : noir et blanc ; 1 : inchangé."""
        r, v, b = ((1 - s) * k for k in (.2126, .7152, .0722))
        self._effet("melange", (c_float * 25)(r + s, r, r, 0, 0, v, v + s, v, 0, 0, b, b, b + s, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1))

    def accentuer(self, rayon: float, force: float) -> None:
        self._effet("nettete", (c_float * 2)(rayon, force))

    def flouter(self, rayon: float) -> None:
        self._effet("flou", _Flou(rayon, 0))

    def pixels(self) -> tuple[bytes, bytes, bytes]:
        """Rouge, vert, bleu. À n'appeler que sur une image réduite."""
        g, v = _gdi(), _Verrou()
        l, h = self.taille
        if g.GdipBitmapLockBits(self.p, (c_int * 4)(0, 0, l, h), 1, _COULEURS32, byref(v)):
            raise ImageIllisible("Cette image est abîmée.")
        try:
            brut = ctypes.string_at(v.debut, l * h * 4) if v.pas == l * 4 else b"".join(ctypes.string_at(v.debut + y * v.pas, l * 4) for y in range(h))
        finally:
            g.GdipBitmapUnlockBits(self.p, byref(v))
        return brut[2::4], brut[1::4], brut[0::4]

    # --- sortie
    def octets(self, format: str = "jpeg", qualite: int = 92) -> bytes:
        s, flux = _flux()
        q = ctypes.c_long(qualite)
        option = _Option(1, _Guid.lire(_QUALITE), 1, 4, ctypes.cast(ctypes.pointer(q), c_void_p)) if format == "jpeg" else None
        try:
            if _g.GdipSaveImageToStream(self.p, flux, byref(_Guid.lire(_ENCODEURS[format])), byref(option) if option else None):
                raise ImageIllisible("L'image n'a pas pu être enregistrée.")
            n = ctypes.c_uint64()
            s.IStream_Size(flux, byref(n))
            s.IStream_Reset(flux)
            sortie = ctypes.create_string_buffer(n.value)
            if s.IStream_Read(flux, sortie, c_uint(n.value)):
                raise ImageIllisible("L'image n'a pas pu être enregistrée.")
            return sortie.raw
        finally:
            _liberer(flux)
