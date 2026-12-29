"""Les mains de Jarvis : la souris, le clavier et les fenêtres, sur tous les écrans.

Ce module fait le geste et surveille l'arrêt. Il refuse de lui-même les endroits où Jarvis ne doit jamais toucher ; pour le reste, c'est le gardien qui décide.
Pour l'arrêter net : la touche Échap ou « arrête » ; et bouger la souris, mais seulement quand c'est lui qui s'en sert.
"""
from __future__ import annotations

import ctypes
import re
import threading
import time
from ctypes import byref, wintypes as w

from . import ecran
from .ecran import Fenetre

# Jarvis n'y clique et n'y écrit jamais : il pourrait s'y donner lui-même un accord, lancer une commande ou toucher à vos secrets.
_JAMAIS = re.compile(r"^(consent|credentialuibroker|logonui|lockapp|securityhealth\w*|taskmgr|regedit|mmc|cmd|powershell\w*|pwsh|windowsterminal\w*|openconsole|conhost|wsl\w*|ubuntu\w*|"
                     r"mintty|git-bash|bash|putty|1password|bitwarden|keepass\w*|lastpass|dashlane|proton ?pass|nordpass|enpass|roboform)$", re.I)
_TITRES = re.compile(r"^(jarvis( [-–—] .*)?|exécuter|run|contrôle de compte.*|sécurité windows|windows security|éditeur du registre|invite de commandes.*)$", re.I)

TOUCHES = {"entree": 13, "enter": 13, "echap": 27, "echappement": 27, "escape": 27, "tab": 9, "tabulation": 9, "espace": 32, "retour": 8, "retour arriere": 8, "suppr": 46, "supprimer": 46,
           "haut": 38, "bas": 40, "gauche": 37, "droite": 39, "debut": 36, "origine": 36, "fin": 35, "page haut": 33, "page precedente": 33, "page bas": 34, "page suivante": 34,
           "ctrl": 17, "controle": 17, "control": 17, "maj": 16, "majuscule": 16, "shift": 16, "alt": 18, "windows": 91, "win": 91, **{f"f{n}": 111 + n for n in range(1, 13)}}
_ETENDUES = {33, 34, 35, 36, 37, 38, 39, 40, 46, 91}
# Celles qui commandent Windows ou ferment sans prévenir : pas par le clavier.
_INTERDITES = {(91, ord("R")), (91, ord("X")), (91, ord("L")), (16, 17, 27), (17, 18, 46), (18, 115)}


# Ce que vous pouvez tenir enfoncé en jouant : souris, lettres, chiffres, flèches, Maj, Ctrl, Espace…
_TENUES = (1, 2, 4, 5, 6, 8, 9, 13, 16, 17, 18, 27, 32, *range(33, 41), 45, 46, *range(48, 58), *range(65, 91), *range(96, 112), *range(186, 193), *range(219, 223), 226)
_PAS_UN_JEU = re.compile(r"^(explorer|applicationframehost|textinputhost|searchhost|shellexperiencehost|startmenuexperiencehost|discord\w*|chrome|msedge|firefox|opera|brave|vivaldi|arc|vlc|powerpnt|epicgameslauncher|steam\w*)$", re.I)
_MOTEURS = re.compile(r"^(grcWindow|sgaWindow|GLFW30|LWJGL|SDL_app|UnityWndClass|UnrealWindow|Valve001|CryENGINE|RiotWindowClass|WINDOWSCLIENT)$", re.I)  # la marque de fabrique des jeux, même dans une petite fenêtre
CALME = .25  # le temps sans toucher à rien avant de quitter le jeu
PATIENCE = 4  # au bout de combien de secondes il vous demande de lâcher les touches
PAS = .01  # entre deux positions de la souris ; les essais le raccourcissent


class GesteImpossible(Exception):
    """Message prêt à être dit."""


class _Souris(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("molette", w.DWORD), ("quoi", w.DWORD), ("quand", w.DWORD), ("signe", ctypes.c_size_t)]


class _Clavier(ctypes.Structure):
    _fields_ = [("touche", w.WORD), ("code", w.WORD), ("quoi", w.DWORD), ("quand", w.DWORD), ("signe", ctypes.c_size_t)]


class _Un(ctypes.Union):
    _fields_ = [("s", _Souris), ("k", _Clavier)]


class _Entree(ctypes.Structure):
    _fields_ = [("genre", w.DWORD), ("un", _Un)]


class _Moniteur(ctypes.Structure):
    _fields_ = [("taille", w.DWORD), ("zone", w.RECT), ("libre", w.RECT), ("quoi", w.DWORD)]


def _u():
    u = ecran._bibliotheques()[0]
    if not getattr(_u, "pret", False):
        u.SendInput.argtypes, u.GetAsyncKeyState.argtypes, u.GetAsyncKeyState.restype = [w.UINT, ctypes.c_void_p, ctypes.c_int], [ctypes.c_int], ctypes.c_short
        u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [w.POINT], w.HWND
        u.GetAncestor.argtypes, u.GetAncestor.restype = [w.HWND, w.UINT], w.HWND
        u.MonitorFromPoint.argtypes, u.MonitorFromPoint.restype = [w.POINT, w.DWORD], w.HANDLE
        _u.pret = True
    for f, a in (("SetWindowPos", [w.HWND, w.HWND, *[ctypes.c_int] * 4, w.UINT]), ("PostMessageW", [w.HWND, w.UINT, w.WPARAM, w.LPARAM]), ("ShowWindowAsync", [w.HWND, ctypes.c_int]),
                 ("SetForegroundWindow", [w.HWND]), ("IsZoomed", [w.HWND]), ("IsWindow", [w.HWND]), ("GetWindowRect", [w.HWND, ctypes.c_void_p]), ("GetMonitorInfoW", [w.HANDLE, ctypes.c_void_p])):
        getattr(u, f).argtypes = a
    return u


def vers_absolu(x: int, y: int, bureau: tuple[int, int, int, int]) -> tuple[int, int]:
    """Position sur l'ensemble des écrans, dans l'unité de Windows : de 0 à 65535, en arrondissant du bon côté."""
    gauche, haut, l, h = bureau
    return -(-(x - gauche) * 65536 // l), -(-(y - haut) * 65536 // h)


def borner(x: float, y: float, postes: list[tuple]) -> tuple[int, int]:
    """Le point visible le plus proche : entre deux écrans de tailles différentes, il y a des trous."""
    candidats = [(min(max(round(x), g), d - 1), min(max(round(y), t), b - 1)) for g, t, d, b in postes]
    return min(candidats, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)


def trajet(depart: tuple[int, int], but: tuple[int, int], postes: list[tuple], cadence: int = 100) -> list[tuple[int, int]]:
    """Le chemin de la souris : elle part doucement, accélère, ralentit, avec une légère courbe. Plus c'est loin, plus c'est long, sans dépasser 0,7 s."""
    dx, dy = but[0] - depart[0], but[1] - depart[1]
    loin = (dx * dx + dy * dy) ** .5
    n = max(2, round(cadence * min(.18 + loin / 4200, .7)))
    courbe, points = min(loin * .05, 45), []
    for k in range(1, n + 1):
        t = k / n
        a = t * t * t * (10 + t * (6 * t - 15))
        c = 4 * a * (1 - a) * courbe / (loin or 1)
        points.append(borner(depart[0] + dx * a - dy * c, depart[1] + dy * a + dx * c, postes))
    points[-1] = borner(*but, postes)
    return points


def lire_touches(texte: str) -> tuple[int, ...]:
    """« ctrl + l » → les numéros des touches, les touches spéciales d'abord."""
    from .web import simple
    noms = [m.strip() for m in re.split(r"\s*\+\s*|\s+plus\s+", re.sub(r"\b(la touche|touches?|fleche)\b", "", simple(texte)).strip()) if m.strip()]
    if len(noms) == 1 and noms[0] not in TOUCHES:
        noms = noms[0].split()  # « contrôle C », dit à voix haute
    codes = [TOUCHES.get(n) or (ord(n.upper()) if len(n) == 1 and n.isalnum() else 0) for n in noms]
    if not codes or 0 in codes or len(codes) > 4:
        raise GesteImpossible(f"Je ne connais pas la touche « {texte[:40]} ».")
    codes.sort(key=lambda c: (c not in (16, 17, 18, 91), c))
    if tuple(codes) in _INTERDITES:
        raise GesteImpossible("Ce raccourci commande Windows : je ne l'utilise pas.")
    return tuple(codes)


class Mains:
    """Le temps d'une demande. À utiliser avec « with » : la surveillance de l'arrêt s'éteint à la fin."""
    def __init__(self, arret):
        self.arret, self.bouge, self.laisse, self.fini = arret, False, None, threading.Event()
        self.souris = False  # il se sert de votre souris : la bouger veut alors dire « stop ». Pour lire, corriger, traduire ou écrire, elle est à vous
        self.jeu = False     # vous jouez
        self.fond = False    # vous jouez et il n'a encore touché à rien : Échap est pour votre jeu. « Arrête » l'arrête toujours

    def __enter__(self):
        _u().GetAsyncKeyState(27)  # oublie un ancien appui
        self.laisse = self.position()
        threading.Thread(target=self._veiller, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.fini.set()

    # --- l'arrêt
    def _veiller(self) -> None:
        """Pendant que Jarvis réfléchit entre deux gestes, vous pouvez toujours reprendre la main."""
        u = _u()
        while not self.fini.wait(.025):
            if u.GetAsyncKeyState(27) and not self.bouge and not self.fond:
                return self.lacher("Vous avez appuyé sur Échap : je m'arrête.")
            x, y = self.position()
            if self.souris and not self.bouge and self.laisse and abs(x - self.laisse[0]) + abs(y - self.laisse[1]) > 60 and not self.bouge:
                return self.lacher("Vous avez repris la souris : je vous laisse la main.")

    def surveiller(self) -> None:
        """Il va se servir de la souris : la bouger devient un ordre d'arrêt, même en jeu."""
        if not self.souris:
            self.laisse, self.souris, self.jeu, self.fond = self.position(), True, False, False

    def lacher(self, raison: str) -> None:
        self.arret.raison = raison
        self.arret.arreter()

    def pause(self, duree: float) -> None:
        fin = time.monotonic() + duree
        while (reste := fin - time.monotonic()) > 0:
            self.arret.verifier()
            time.sleep(min(.03, reste))

    # --- au plus près de Windows : c'est ce que les essais remplacent
    def _envoyer(self, *entrees: _Entree) -> None:
        self.arret.verifier()
        t = (_Entree * len(entrees))(*entrees)
        if _u().SendInput(len(t), t, ctypes.sizeof(_Entree)) != len(t):
            raise GesteImpossible("Windows a refusé le geste.")

    @staticmethod
    def position() -> tuple[int, int]:
        p = w.POINT()
        _u().GetCursorPos(byref(p))
        return p.x, p.y

    @staticmethod
    def sous(x: int, y: int) -> Fenetre | None:
        """La fenêtre qui recevrait un clic à cet endroit."""
        u = _u()
        h = u.GetAncestor(u.WindowFromPoint(w.POINT(x, y)), 2)
        return Mains.decrire(h) if h else None

    @staticmethod
    def devant() -> Fenetre | None:
        """La fenêtre qui recevrait le clavier."""
        h = _u().GetForegroundWindow()
        return Mains.decrire(h) if h else None

    @staticmethod
    def decrire(h: int) -> Fenetre:
        u = _u()
        titre, classe, r = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(100), w.RECT()
        u.GetWindowTextW(w.HWND(h), titre, 300)
        u.GetClassNameW(w.HWND(h), classe, 100)
        u.GetWindowRect(h, byref(r))
        return Fenetre(h, titre.value.strip(), ecran._programme(u, h), (r.left, r.top, r.right, r.bottom), titre.value == "Jarvis" and classe.value.startswith("Chrome_WidgetWin"))

    # --- ce qui est toujours refusé
    @staticmethod
    def interdite(f: Fenetre | None) -> str:
        """Pourquoi Jarvis ne touche pas à cette fenêtre ; vide s'il peut."""
        if not f:
            return "Je ne vois pas quelle fenêtre recevrait ce geste."
        if f.jarvis or re.match(r"^jarvis( [-–—] .*)?$", f.titre, re.I):
            return "C'est ma propre fenêtre : les boutons et les accords, c'est vous seul."
        if _JAMAIS.match(f.programme) or _TITRES.match(f.titre):
            return f"Je n'utilise ni la souris ni le clavier dans « {f.titre or f.programme} » : cette fenêtre peut commander le PC ou contenir des secrets."
        if not f.programme:
            return "Cette fenêtre a plus de droits que moi : Windows me la refuse, et c'est très bien ainsi."
        return ""

    def _permise(self, f: Fenetre | None) -> Fenetre:
        if raison := self.interdite(f):
            raise GesteImpossible(raison)
        return f

    # --- la souris
    def aller(self, x: int, y: int) -> None:
        u, postes = _u(), ecran.ecrans()
        bureau = tuple(u.GetSystemMetrics(k) for k in (76, 77, 78, 79))
        self.bouge = True
        try:
            avant = self.position()
            for k, (px, py) in enumerate(chemin := trajet(avant, (x, y), postes)):
                ax, ay = vers_absolu(px, py, bureau)
                self._envoyer(_Entree(0, _Un(s=_Souris(ax, ay, 0, 0xC001))))  # déplacement, position absolue, tous les écrans
                time.sleep(PAS)
                ici = self.position()
                if abs(ici[0] - px) + abs(ici[1] - py) > 25 and k < len(chemin) - 1:  # quelqu'un d'autre la bouge : c'est vous
                    self.lacher("Vous avez repris la souris : je vous laisse la main.")
                if u.GetAsyncKeyState(27) & 0x8000:
                    self.lacher("Vous avez appuyé sur Échap : je m'arrête.")
                self.arret.verifier()
            self.laisse = self.position()
            if abs(self.laisse[0] - chemin[-1][0]) + abs(self.laisse[1] - chemin[-1][1]) > 3:
                raise GesteImpossible("La souris n'est pas arrivée où je voulais : je ne clique pas.")
        finally:
            self.bouge = False

    def cliquer(self, geste: str = "cliquer", attendue: int = 0) -> Fenetre:
        """Clique là où se trouve la souris. attendue : si une autre fenêtre est venue devant entre-temps, il ne clique pas."""
        f = self._permise(self.sous(*self.position()))
        if attendue and f.poignee != attendue:
            raise GesteImpossible(f"Une autre fenêtre, « {f.titre or f.programme} », est passée devant : je n'ai pas cliqué.")
        bas, haut = (8, 16) if geste == "clic_droit" else (2, 4)
        self.bouge = True
        try:
            for k in range(2 if geste == "double_clic" else 1):
                if k:
                    self.pause(.07)
                self._envoyer(_Entree(0, _Un(s=_Souris(quoi=bas))))
                time.sleep(.04)  # un vrai clic dure un peu ; on relâche toujours, même en cas d'arrêt
                t = (_Entree * 1)(_Entree(0, _Un(s=_Souris(quoi=haut))))
                _u().SendInput(1, t, ctypes.sizeof(_Entree))
        finally:
            self.laisse, self.bouge = self.position(), False
        return f

    def defiler(self, crans: int) -> None:
        """Positif : vers le bas."""
        self._permise(self.sous(*self.position()))
        for _ in range(min(abs(crans), 60)):
            self._envoyer(_Entree(0, _Un(s=_Souris(molette=(-120 if crans > 0 else 120) & 0xFFFFFFFF, quoi=0x800))))
            self.pause(.03)

    # --- le clavier
    def _touche(self, code: int, bas: bool) -> _Entree:
        return _Entree(1, _Un(k=_Clavier(code, 0, (0 if bas else 2) | (1 if code in _ETENDUES else 0))))

    def touches(self, codes: tuple[int, ...]) -> Fenetre:
        f = self._permise(self.devant())
        self.bouge = True  # il peut avoir à appuyer lui-même sur Échap
        try:
            self._envoyer(*[self._touche(c, True) for c in codes], *[self._touche(c, False) for c in reversed(codes)])
            time.sleep(.05)
            _u().GetAsyncKeyState(27)
        finally:
            self.bouge = False
        return f

    def ecrire(self, texte: str) -> Fenetre:
        """Lettre par lettre ; par petits paquets quand un jeu attend. S'arrête si vous changez de fenêtre : la suite n'ira pas ailleurs."""
        f, texte = self._permise(self.devant()), texte.replace("\r", "")
        pas = 20 if self.jeu else 1  # un paquet part d'un bloc : rien ne peut s'y glisser
        for i in range(0, len(texte), pas):
            d, gestes = self.devant(), []
            if not d or d.poignee != f.poignee:
                raise GesteImpossible("La fenêtre a changé pendant que j'écrivais : je me suis arrêté.")
            for lettre in texte[i:i + pas]:
                if lettre == "\n":  # à la ligne, sans jamais envoyer un message par accident
                    gestes += [self._touche(16, True), self._touche(13, True), self._touche(13, False), self._touche(16, False)]
                    continue
                b = lettre.encode("utf-16-le")
                for k in range(0, len(b), 2):
                    c = int.from_bytes(b[k:k + 2], "little")
                    gestes += [_Entree(1, _Un(k=_Clavier(0, c, 4))), _Entree(1, _Un(k=_Clavier(0, c, 6)))]
            self._envoyer(*gestes)
            self.pause(.012)
        return f

    # --- pendant un jeu
    @staticmethod
    def en_jeu(f: Fenetre | None) -> bool:
        """Un jeu couvre tout un écran, sans bord ni barre des tâches ; ou il est en fenêtre, et Windows le dit."""
        if not f or f.jarvis or not f.programme or _PAS_UN_JEU.match(f.programme):
            return False
        u, m, (g, t, d, b) = _u(), _Moniteur(ctypes.sizeof(_Moniteur)), f.zone
        classe, c = ctypes.create_unicode_buffer(100), w.RECT()
        u.GetClassNameW(w.HWND(f.poignee), classe, 100)
        if _MOTEURS.match(classe.value):
            return True
        if u.GetClipCursor(byref(c)) and g - 9 <= c.left < c.right <= d + 9 and t - 9 <= c.top < c.bottom <= b + 9 and (c.right - c.left, c.bottom - c.top) != (u.GetSystemMetrics(78), u.GetSystemMetrics(79)):
            return True  # il garde votre souris enfermée chez lui : seul un jeu fait cela
        u.GetMonitorInfoW(u.MonitorFromPoint(w.POINT((g + d) // 2, (t + b) // 2), 2), byref(m))
        z = m.zone
        return z.right > z.left and g <= z.left and t <= z.top and d >= z.right and b >= z.bottom and not u.IsZoomed(f.poignee)

    def calme(self, prevenir=lambda: None, patience: float = 45) -> None:
        """Attend que vous ne teniez plus aucune touche : sinon elles s'écriraient dans votre message, et vos clics iraient dans Discord.
        prevenir : appelé une fois si l'attente dure ; en plein jeu, vous ne voyez pas ma fenêtre."""
        u, debut, dit = _u(), time.monotonic(), False
        depuis = debut
        while (ici := time.monotonic()) - depuis < CALME:
            self.arret.verifier()
            if any(u.GetAsyncKeyState(k) & 0x8000 for k in _TENUES):
                depuis = time.monotonic()
            if ici - debut > PATIENCE and not dit:
                dit = True
                prevenir()
            if ici - debut > patience:
                raise GesteImpossible("Vous teniez toujours des touches, alors je n'ai rien écrit. Lâchez-les une seconde, puis redemandez-moi.")
            time.sleep(.02)

    def rendre(self, f: Fenetre) -> bool:
        """Vous remet dans votre jeu, même si vous venez de m'arrêter."""
        u, vide = _u(), (_Entree * 1)(_Entree(0, _Un(s=_Souris())))
        if u.IsIconic(f.poignee):
            u.ShowWindowAsync(f.poignee, 9)
        for _ in range(15):
            if u.GetForegroundWindow() == f.poignee:
                return True
            u.SendInput(1, vide, ctypes.sizeof(_Entree))
            u.SetForegroundWindow(f.poignee)
            time.sleep(.04)
        return False

    # --- les fenêtres
    def activer(self, f: Fenetre) -> None:
        u = _u()
        if u.IsIconic(f.poignee):
            u.ShowWindowAsync(f.poignee, 9)
        for _ in range(12):
            if u.GetForegroundWindow() == f.poignee and not u.IsIconic(f.poignee):
                return
            self._envoyer(_Entree(0, _Un(s=_Souris())))  # un geste vide : Windows accepte alors qu'on change de fenêtre
            u.SetForegroundWindow(f.poignee)
            self.pause(.05)
        raise GesteImpossible(f"Windows ne m'a pas laissé mettre « {f.titre} » devant.")

    def espace(self, x: int, y: int) -> tuple[int, int, int, int]:
        """La place libre d'un écran, sans la barre des tâches."""
        u, m = _u(), _Moniteur(ctypes.sizeof(_Moniteur))
        u.GetMonitorInfoW(u.MonitorFromPoint(w.POINT(x, y), 2), byref(m))
        return m.libre.left, m.libre.top, m.libre.right, m.libre.bottom

    def deplacer(self, f: Fenetre, poste: tuple[int, int, int, int]) -> None:
        """Fait glisser une fenêtre vers un autre écran, à la même place et à la même taille si elle tient."""
        self._permise(f)
        u, r = _u(), w.RECT()
        grande = u.IsZoomed(f.poignee)
        if grande or u.IsIconic(f.poignee):
            u.ShowWindowAsync(f.poignee, 9)
            self.pause(.2)
        u.GetWindowRect(f.poignee, byref(r))
        g, t, d, b = self.espace((poste[0] + poste[2]) // 2, (poste[1] + poste[3]) // 2)
        l, h = min(r.right - r.left, d - g), min(r.bottom - r.top, b - t)
        ici = max(ecran.ecrans(), key=lambda z: ecran.commun(z, (r.left, r.top, r.right, r.bottom)))
        x = min(max(g + r.left - ici[0], g), d - l)
        y = min(max(t + r.top - ici[1], t), b - h)
        for k in range(1, 16):
            a = (k / 15) ** 2 * (3 - 2 * k / 15)
            self.arret.verifier()
            u.SetWindowPos(f.poignee, None, round(r.left + (x - r.left) * a), round(r.top + (y - r.top) * a), l, h, 0x4014)  # sans changer l'ordre ni attendre une fenêtre bloquée
            time.sleep(.012)
        if grande:
            self.pause(.1)
            u.ShowWindowAsync(f.poignee, 3)

    def ranger(self, f: Fenetre, action: str) -> None:
        """« reduire », « agrandir », « restaurer » ou « fermer »."""
        self._permise(f)
        self.arret.verifier()
        if action == "fermer":
            _u().PostMessageW(f.poignee, 0x10, 0, 0)  # comme la croix : le logiciel peut encore demander d'enregistrer
        else:
            _u().ShowWindowAsync(f.poignee, {"reduire": 6, "agrandir": 3, "restaurer": 9}[action])

    @staticmethod
    def existe(f: Fenetre) -> bool:
        return bool(_u().IsWindow(f.poignee) and _u().IsWindowVisible(f.poignee))
