"""Ce que Windows dit lui-même de chaque fenêtre : ses boutons, ses champs, ses menus, avec leur nom et leur place exacte.

C'est ce qu'utilisent les lecteurs d'écran pour les personnes aveugles (« UI Automation »). Bien plus sûr que de deviner sur une image, et presque immédiat.
"""
from __future__ import annotations

import ctypes as c
import re
import threading
import time
from ctypes import byref, wintypes as w
from dataclasses import dataclass

from .image import _Guid
from .web import simple

P = c.c_void_p
GENRES = {50000: "bouton", 50002: "case", 50003: "liste", 50004: "champ", 50005: "lien", 50006: "image", 50007: "élément", 50011: "menu", 50013: "choix", 50015: "réglette", 50016: "nombre",
          50019: "onglet", 50020: "texte", 50024: "élément", 50025: "zone", 50026: "zone", 50029: "élément", 50030: "document", 50031: "bouton"}
_PASSIFS = {"texte", "zone", "image", "document"}
_PROPRIETES = (30001, 30003, 30005, 30010, 30019, 30022, 30079, 30086)  # place, genre, nom, utilisable, mot de passe, hors de vue, choisi, coché
_ETATS = {"case": (30086, ("non cochée", "cochée", "en partie cochée")), "bouton": (30086, ("", "enfoncé", "")), "choix": (30079, ("non choisi", "choisi")), "onglet": (30079, ("", "ouvert"))}

ETATS = tuple(m for _, mots in _ETATS.values() for m in mots if m)


@dataclass(frozen=True)
class Bouton:
    genre: str
    nom: str
    zone: tuple[int, int, int, int]
    secret: bool = False
    fenetre: int = 0
    etat: str = ""  # « cochée », « choisi »… : ce que Windows en dit, pas ce qu'on croit voir

    @property
    def centre(self) -> tuple[int, int]:
        return (self.zone[0] + self.zone[2]) // 2, (self.zone[1] + self.zone[3]) // 2

    def __str__(self) -> str:
        return (f"{self.genre} « {self.nom[:80]} »" if self.nom else self.genre) + (f", {self.etat}" if self.etat else "")


def _m(p, rang: int, *args, types=()):
    """Appelle la fonction n° rang d'un objet de Windows."""
    return c.WINFUNCTYPE(c.HRESULT, P, *types)(c.cast(p, c.POINTER(c.POINTER(P)))[0][rang])(p, *args)


def _rendre(p) -> None:
    if p:
        c.WINFUNCTYPE(c.c_ulong, P)(c.cast(p, c.POINTER(c.POINTER(P)))[0][2])(p)


class _Lecteur:
    def __init__(self):
        ole = c.OleDLL("ole32")
        ole.CoCreateInstance.argtypes = [P, P, w.DWORD, P, P]
        c.WinDLL("ole32").CoInitializeEx(None, 0)
        self.texte = c.WinDLL("oleaut32")
        self.texte.SysStringLen.argtypes = self.texte.SysFreeString.argtypes = [P]
        c.WinDLL("user32").SetThreadDpiAwarenessContext(w.HANDLE(-4))
        self.u, self.cache, self.tout = P(), P(), P()
        ole.CoCreateInstance(byref(_Guid.lire("ff48dba4-60ef-4201-aa87-54103eef594e")), None, 1, byref(_Guid.lire("30cbe57d-d9d0-452a-ab13-7ac5ac4825ee")), byref(self.u))
        _m(self.u, 20, byref(self.cache), types=[P])
        for i in _PROPRIETES:
            _m(self.cache, 3, i, types=[c.c_int])
        _m(self.u, 18, byref(self.tout), types=[P])

    def _un(self, e, fenetre: int) -> tuple[Bouton, bool]:
        genre, actif, secret, loin, nom, z = c.c_int(), w.BOOL(), w.BOOL(), w.BOOL(), P(), w.RECT()
        for rang, ou in ((53, genre), (55, nom), (60, actif), (67, secret), (70, loin), (75, z)):
            _m(e, rang, byref(ou), types=[P])
        dit = c.wstring_at(nom, self.texte.SysStringLen(nom)) if nom else ""
        self.texte.SysFreeString(nom)
        g = GENRES.get(genre.value, "")
        return Bouton(g, " ".join(dit.split())[:200], (z.left, z.top, z.right, z.bottom), bool(secret.value), fenetre, self._etat(e, g) if g in _ETATS else ""), bool(actif.value and not loin.value)

    def _etat(self, e, genre: str) -> str:
        propriete, mots = _ETATS[genre]
        v = (c.c_ubyte * 24)()  # une « VARIANT » de Windows : son genre au début, sa valeur au 8e octet
        _m(e, 13, propriete, True, byref(v), types=[c.c_int, w.BOOL, P])  # rien, si cet élément n'a pas d'état
        sorte = int.from_bytes(bytes(v[:2]), "little")
        if sorte == 13:  # « sans objet » : Windows prête un objet, à rendre
            _rendre(P.from_buffer(v, 8))
        n = int.from_bytes(bytes(v[8:12]), "little") if sorte == 3 else int(any(v[8:10])) if sorte == 11 else -1
        return mots[n] if 0 <= n < len(mots) else ""

    def lire(self, fenetre: int) -> list[Bouton]:
        e, liste, n, res = P(), P(), c.c_int(), []
        _m(self.u, 6, fenetre, byref(e), types=[w.HWND, P])
        try:
            _m(e, 8, 4, self.tout, self.cache, byref(liste), types=[c.c_int, P, P, P])
            _m(liste, 3, byref(n), types=[P])
            for k in range(min(n.value, 6000)):
                x = P()
                _m(liste, 4, k, byref(x), types=[c.c_int, P])
                try:
                    b, ici = self._un(x, fenetre)
                finally:
                    _rendre(x)
                if ici and b.genre and b.zone[2] - b.zone[0] > 3 and b.zone[3] - b.zone[1] > 3:
                    res.append(b)
        finally:
            _rendre(liste)
            _rendre(e)
        return res

    def choisi(self) -> Bouton:
        """Ce qui recevrait le clavier en ce moment."""
        e = P()
        _m(self.u, 12, self.cache, byref(e), types=[P, P])
        try:
            return self._un(e, 0)[0]
        finally:
            _rendre(e)

    def sous(self, x: int, y: int) -> Bouton:
        e = P()
        _m(self.u, 11, w.POINT(x, y), self.cache, byref(e), types=[w.POINT, P, P])
        try:
            return self._un(e, 0)[0]
        finally:
            _rendre(e)

    def contenu(self) -> str:
        """Le texte du champ sélectionné, pour relire ce qu'on vient d'écrire. Jamais celui d'un mot de passe."""
        e, v = P(), (c.c_ubyte * 24)()  # une « VARIANT » de Windows : son genre au début, sa valeur au 8e octet
        _m(self.u, 12, self.cache, byref(e), types=[P, P])
        try:
            if self._un(e, 0)[0].secret:
                return ""
            _m(e, 10, 30045, byref(v), types=[c.c_int, P])
            texte = P.from_buffer(v, 8)
            if int.from_bytes(bytes(v[:2]), "little") != 8 or not texte:
                return ""
            dit = c.wstring_at(texte, min(self.texte.SysStringLen(texte), 20000))
            self.texte.SysFreeString(texte)
            return dit
        finally:
            _rendre(e)

    def fermer(self) -> None:
        for p in (self.tout, self.cache, self.u):
            _rendre(p)
        c.WinDLL("ole32").CoUninitialize()


def _avec(quoi, defaut, delai: float = 4.0):
    """Dans un fil à part : un logiciel bloqué ne doit pas bloquer Jarvis."""
    res = [defaut]

    def travail():
        try:
            l = _Lecteur()
            try:
                res[0] = quoi(l)
            finally:
                l.fermer()
        except OSError:
            pass  # la fenêtre vient de se fermer, ou ne se décrit pas
    t = threading.Thread(target=travail, daemon=True)
    t.start()
    t.join(delai)
    return res[0]


def lire(fenetres: list[int], web: bool = False, patience: float = 1.6) -> list[Bouton]:
    """web : les navigateurs et les logiciels comme Discord ne décrivent leur contenu qu'à la deuxième demande."""
    def travail(l: _Lecteur) -> list[Bouton]:
        fin = time.monotonic() + patience
        while True:
            res = [b for f in fenetres for b in l.lire(f)]
            if not web or time.monotonic() > fin or any(b.genre == "document" for b in res) and sum(b.genre not in _PASSIFS for b in res) > 4:
                return res
            time.sleep(.2)
    vus, res = set(), []
    for b in _avec(travail, [], 4 + patience):
        if (b.nom or b.genre == "champ") and (b.genre, b.nom, b.zone) not in vus:
            vus.add((b.genre, b.nom, b.zone))
            res.append(b)
    return res


def choisi() -> Bouton | None:
    return _avec(lambda l: l.choisi(), None, 1.5)


def contenu() -> str:
    return _avec(lambda l: l.contenu(), "", 1.5)


def sous(x: int, y: int) -> Bouton | None:
    return _avec(lambda l: l.sous(x, y), None, 1.5)


# --- retrouver ce que vous avez dit
_MOTS_GENRE = {"bouton": ("bouton",), "case": ("case", "choix"), "champ": ("champ", "liste"), "barre": ("champ",), "zone": ("champ", "zone"), "lien": ("lien",), "onglet": ("onglet",),
               "menu": ("menu", "bouton", "liste"), "icone": ("bouton", "image", "élément"), "liste": ("liste", "élément"), "image": ("image",), "photo": ("image",)}
_VIDES = set("le la les l un une des du de d sur mon ma mes ton cette ce cet celui celle qui est il a au aux en dans avec pour dit ecrit marque nomme appele petit petite grand grande gros grosse".split())
_LIEUX = {"haut": (1, -1), "bas": (1, 1), "gauche": (0, -1), "droite": (0, 1), "milieu": (2, 0), "centre": (2, 0)}
_DE_LA_FENETRE = {"fermer", "reduire", "agrandir", "restaurer", "niveau superieur", "niveau inferieur", "close", "minimize", "maximize", "restore", "systeme", "system"}


def comprendre(cible: str) -> tuple[list[str], set[str], set[str]]:
    """« le bouton Paramètres en haut à droite » → les mots du nom, le genre, la place."""
    mots = re.findall(r"[a-z0-9]+", simple(cible))
    lieux = {m for i, m in enumerate(mots) if m in _LIEUX and i and mots[i - 1] in ("en", "a", "au", "de", "la", "tout", "du")}
    genres = {g for m in mots for g in _MOTS_GENRE.get(m, ())}
    return [m for m in mots if m not in _VIDES and m not in lieux and m not in _MOTS_GENRE and m != "tout"], genres, lieux


def _place(b: Bouton, lieux: set[str], cadre: tuple[int, int, int, int]) -> float:
    """De 0 (à l'opposé) à 1 (exactement là)."""
    if not lieux:
        return 1
    x, y = (b.centre[0] - cadre[0]) / max(1, cadre[2] - cadre[0]), (b.centre[1] - cadre[1]) / max(1, cadre[3] - cadre[1])
    notes = []
    for m in lieux:
        axe, sens = _LIEUX[m]
        notes.append(1 - 2 * max(abs(x - .5), abs(y - .5)) if axe == 2 else (y if axe else x) if sens > 0 else 1 - (y if axe else x))
    return max(0, min(notes))


def trouver(liste: list[Bouton], cible: str, cadre: tuple[int, int, int, int]) -> list[Bouton]:
    """Le meilleur, ou plusieurs s'ils se valent : Jarvis demande alors lequel. Vide : rien qui ressemble vraiment."""
    mots, genres, lieux = comprendre(cible)
    if not mots:  # « le menu » : d'abord ce qui s'appelle vraiment « Menu »
        propres = [m for m in re.findall(r"[a-z0-9]+", simple(cible)) if m in _MOTS_GENRE]
        if propres and (nommes := _classer(liste, propres, set(), lieux, cadre)):
            return nommes
    return _classer(liste, mots, genres, lieux, cadre)


def _classer(liste: list[Bouton], mots: list[str], genres: set[str], lieux: set[str], cadre: tuple[int, int, int, int]) -> list[Bouton]:
    if not mots and not (genres and lieux) and "champ" not in genres:
        return []
    notes = []
    for b in liste:
        nom = re.findall(r"[a-z0-9]+", simple(b.nom))
        if mots:
            racines, dits = {m[:5] for m in nom}, [m[:5] for m in mots]
            communs = sum(m in racines for m in dits)
            if communs < len(dits) if len(dits) < 3 else communs < .75 * len(dits):
                continue
            utiles = [m for m in nom if m not in _VIDES]
            n = 60 * communs / len(dits) + 40 * min(1, len(dits) / max(1, len(utiles)))
            n += 12 if utiles == mots else 0
        else:
            if b.genre in _PASSIFS or b.genre not in genres or " ".join(nom) in _DE_LA_FENETRE:
                continue
            n = 60
        n += (14 if b.genre in genres else 0) - (25 if b.genre in _PASSIFS else 0)
        if lieux:
            p = _place(b, lieux, cadre)
            if p < .5:
                continue
            n += 40 * p
        notes.append((n, b))
    if not notes:
        return []
    notes.sort(key=lambda x: -x[0])
    haut, res = notes[0][0], []
    for n, b in notes:  # la même chose décrite deux fois au même endroit ne compte qu'une fois
        if n > haut - 4 and not any(r.zone[0] <= b.centre[0] <= r.zone[2] and r.zone[1] <= b.centre[1] <= r.zone[3] or b.zone[0] <= r.centre[0] <= b.zone[2] and b.zone[1] <= r.centre[1] <= b.zone[3] for r in res):
            res.append(b)
    return res[:5]


def situer(b: Bouton, cadre: tuple[int, int, int, int]) -> str:
    """« en haut à droite », pour vous dire lequel."""
    x, y = (b.centre[0] - cadre[0]) / max(1, cadre[2] - cadre[0]), (b.centre[1] - cadre[1]) / max(1, cadre[3] - cadre[1])
    h, l = "en haut" if y < .33 else "en bas" if y > .67 else "au milieu", " à gauche" if x < .33 else " à droite" if x > .67 else ""
    return h + l
