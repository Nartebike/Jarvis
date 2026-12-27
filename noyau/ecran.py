"""Regarder l'écran : une seule image, au moment où vous le demandez. Elle reste en mémoire, jamais sur le disque.

La décision de regarder appartient au gardien ; ce module ne fait que prendre l'image.
"""
from __future__ import annotations

import ctypes
import re
import sys
from ctypes import byref, wintypes as w
from dataclasses import dataclass

from .image import Image, ImageIllisible

# Ces programmes montrent des secrets : Jarvis ne les regarde pas, même sur demande.
_SECRETS = re.compile(r"\b(1password|bitwarden|keepass\w*|lastpass|dashlane|proton ?pass|nordpass|enpass|roboform|credentialuibroker)\b", re.I)


class EcranIndisponible(Exception):
    """Message prêt à être dit."""


@dataclass
class Fenetre:
    poignee: int
    titre: str
    programme: str
    zone: tuple[int, int, int, int]  # gauche, haut, droite, bas
    jarvis: bool
    reduite: bool = False

    @property
    def nom(self) -> str:
        return f"{self.titre} ({self.programme})" if self.programme else self.titre


@dataclass
class Vue:
    images: list[Image]
    titres: list[str]          # un par image
    fenetres: list[Fenetre]    # de la plus proche à la plus lointaine


_PRET = False


def _bibliotheques():
    global _PRET
    if sys.platform != "win32":
        raise EcranIndisponible("Regarder l'écran n'est possible que sous Windows.")
    u, g = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32", use_last_error=True)
    if not _PRET:
        for f in ("GetDC", "GetWindowDC", "MonitorFromWindow", "GetForegroundWindow"):
            getattr(u, f).restype = w.HANDLE
        for f in ("CreateCompatibleDC", "CreateCompatibleBitmap", "SelectObject"):
            getattr(g, f).restype = w.HANDLE
        u.GetDC.argtypes = u.IsWindowVisible.argtypes = u.IsIconic.argtypes = [w.HWND]
        u.ReleaseDC.argtypes = [w.HWND, w.HDC]
        u.PrintWindow.argtypes = [w.HWND, w.HDC, w.UINT]
        g.CreateCompatibleDC.argtypes = g.DeleteDC.argtypes = [w.HDC]
        g.CreateCompatibleBitmap.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int]
        g.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
        g.DeleteObject.argtypes = [w.HGDIOBJ]
        g.BitBlt.argtypes = [w.HDC, *[ctypes.c_int] * 4, w.HDC, ctypes.c_int, ctypes.c_int, w.DWORD]
        u.SetThreadDpiAwarenessContext.restype, u.SetThreadDpiAwarenessContext.argtypes = w.HANDLE, [w.HANDLE]
        _PRET = True
    u.SetThreadDpiAwarenessContext(w.HANDLE(-4))  # vraies dimensions, quel que soit le grossissement ; pour ce fil seulement
    return u, g


def _programme(u, poignee: int) -> str:
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    pid = w.DWORD()
    u.GetWindowThreadProcessId(w.HWND(poignee), byref(pid))
    p = k.OpenProcess(0x1000, False, pid.value)
    if not p:
        return ""
    try:
        nom, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        return nom.value.rsplit("\\", 1)[-1].removesuffix(".exe") if k.QueryFullProcessImageNameW(w.HANDLE(p), 0, nom, byref(n)) else ""
    finally:
        k.CloseHandle(p)


def fenetres(reduites: bool = False) -> list[Fenetre]:
    """Les fenêtres visibles, de la première à la dernière ; et celles rangées dans la barre des tâches, si on les demande."""
    u, _ = _bibliotheques()
    dwm, trouvees = ctypes.WinDLL("dwmapi"), []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def une(h, _):
        titre, classe, r, cachee = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(100), w.RECT(), w.DWORD()
        rangee = bool(u.IsIconic(h))
        if not u.IsWindowVisible(h) or (rangee and not reduites) or not u.GetWindowTextW(w.HWND(h), titre, 300):
            return True
        dwm.DwmGetWindowAttribute(w.HWND(h), 14, byref(cachee), 4)
        if cachee.value or u.GetWindowLongW(w.HWND(h), -20) & 0x80:
            return True  # fenêtre d'un autre bureau, ou petite fenêtre d'outil
        if dwm.DwmGetWindowAttribute(w.HWND(h), 9, byref(r), 16):  # sans l'ombre autour
            u.GetWindowRect(w.HWND(h), byref(r))
        if (r.right - r.left < 120 or r.bottom - r.top < 80) and not rangee:
            return True
        u.GetClassNameW(w.HWND(h), classe, 100)
        if classe.value in ("Progman", "WorkerW", "Windows.UI.Core.CoreWindow"):
            return True  # le bureau et les éléments de Windows
        trouvees.append(Fenetre(h, titre.value.strip(), _programme(u, h), (r.left, r.top, r.right, r.bottom),
                                titre.value == "Jarvis" and classe.value.startswith("Chrome_WidgetWin"), rangee))
        return True
    u.EnumWindows(une, 0)
    return trouvees


def est_web(poignee: int) -> bool:
    """Navigateurs et logiciels bâtis dessus, comme Discord."""
    u, _ = _bibliotheques()
    classe = ctypes.create_unicode_buffer(100)
    u.GetClassNameW(w.HWND(poignee), classe, 100)
    return classe.value.startswith(("Chrome_WidgetWin", "MozillaWindowClass"))


def barre() -> int:
    """La barre des tâches de l'écran principal."""
    u, _ = _bibliotheques()
    u.FindWindowW.restype = w.HWND
    return u.FindWindowW("Shell_TrayWnd", None) or 0


def volantes(f: Fenetre) -> list[int]:
    """Les menus et petites fenêtres ouverts par-dessus une fenêtre, par le même programme."""
    u, _ = _bibliotheques()
    dwm, trouvees, moi, sien = ctypes.WinDLL("dwmapi"), [], w.DWORD(), w.DWORD()
    u.GetWindowThreadProcessId(w.HWND(f.poignee), byref(moi))

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def une(h, _):
        if h == f.poignee:
            return False  # les suivantes sont en dessous
        r, cachee = w.RECT(), w.DWORD()
        u.GetWindowThreadProcessId(w.HWND(h), byref(sien))
        if sien.value == moi.value and u.IsWindowVisible(h) and not u.IsIconic(h):
            dwm.DwmGetWindowAttribute(w.HWND(h), 14, byref(cachee), 4)
            u.GetWindowRect(w.HWND(h), byref(r))
            if not cachee.value and r.right - r.left > 30 and r.bottom - r.top > 20:
                trouvees.append(h)
        return True
    u.EnumWindows(une, 0)
    return trouvees[:6]


def ecrans() -> list[tuple[int, int, int, int]]:
    """Les écrans, le principal d'abord, puis de gauche à droite."""
    u, _ = _bibliotheques()
    trouves = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
    def un(m, _, r, __):
        z = r.contents
        trouves.append((z.left, z.top, z.right, z.bottom))
        return True
    u.EnumDisplayMonitors(None, None, un, 0)
    return sorted(trouves, key=lambda z: (z[:2] != (0, 0), z))


def commun(a, b) -> int:
    """Surface partagée par deux zones."""
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def _photographier(zone, poignee: int = 0) -> Image:
    """Copie une zone de l'écran, ou une fenêtre même si une autre la recouvre."""
    u, g = _bibliotheques()
    l, h = zone[2] - zone[0], zone[3] - zone[1]
    ecran = u.GetDC(None)
    memoire = g.CreateCompatibleDC(ecran)
    image = g.CreateCompatibleBitmap(ecran, l, h)
    avant = g.SelectObject(memoire, image)
    try:
        if poignee:
            ok = u.PrintWindow(poignee, memoire, 2)
        else:
            ok = g.BitBlt(memoire, 0, 0, l, h, ecran, zone[0], zone[1], 0x40CC0020)
        g.SelectObject(memoire, avant)
        if not ok:
            raise EcranIndisponible("Windows n'a pas laissé lire l'écran.")
        return Image.de_windows(image)
    finally:
        g.DeleteObject(image)
        g.DeleteDC(memoire)
        u.ReleaseDC(None, ecran)


def vide(i: Image) -> bool:
    """Tout noir : jeu en plein écran, film protégé ou fenêtre qui refuse d'être copiée."""
    with i.reduire(64) as p:
        return max(map(max, p.pixels())) < 6


def choisir(liste: list[Fenetre], postes: list[tuple], quoi: str = "ecran") -> list[tuple[str, tuple, int]]:
    """Que faut-il prendre ? Des (titre, zone, fenêtre) ; fenêtre 0 = la zone telle qu'on la voit."""
    if quoi == "tous":
        return [(f"écran {n}", z, 0) for n, z in enumerate(postes, 1)]
    devant = next((f for f in liste if not f.jarvis), None)
    if not devant:
        return [("bureau", postes[0], 0)]
    poste = max(postes, key=lambda z: commun(z, devant.zone))
    # La fenêtre de Jarvis cache peut-être ce que vous voulez montrer : on prend alors la fenêtre du dessous.
    couverte = any(f.jarvis and commun(f.zone, devant.zone) > .1 * commun(devant.zone, poste) for f in liste[:liste.index(devant)])
    if quoi == "fenetre" or couverte:
        return [(devant.nom, devant.zone, devant.poignee)]
    return [(devant.nom, poste, 0)]


def _proteger(liste: list[Fenetre], zone, poignee: int) -> None:
    """Refuse avant toute capture si un gestionnaire de mots de passe serait sur l'image."""
    if any(_SECRETS.search(f.nom) and commun(f.zone, zone) and poignee in (0, f.poignee) for f in liste):
        raise EcranIndisponible("Un gestionnaire de mots de passe est à l'écran : je ne regarde pas. Fermez-le, puis redemandez-moi.")


def regarder(quoi: str = "ecran") -> Vue:
    liste, postes, images, titres = fenetres(), ecrans(), [], []
    choix = choisir(liste, postes, quoi)
    for _, zone, poignee in choix:
        _proteger(liste, zone, poignee)
    try:
        for titre, zone, poignee in choix:
            i = _photographier(zone, poignee)
            if poignee and vide(i):  # certaines fenêtres ne se copient pas : on prend ce qui est visible à leur place
                i.fermer()
                _proteger(liste, zone, 0)
                i = _photographier(zone)
            if vide(i):
                i.fermer()
                raise EcranIndisponible("L'image est toute noire : c'est le cas des jeux en plein écran et des vidéos protégées.")
            images.append(i)
            titres.append(titre)
    except BaseException as e:
        for i in images:
            i.fermer()
        if isinstance(e, ImageIllisible):
            raise EcranIndisponible(str(e)) from None
        raise
    return Vue(images, titres, liste)
