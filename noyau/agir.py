"""Se servir du PC à votre place : trouver ce que vous nommez, faire le geste, puis vérifier que l'écran a vraiment changé.

D'abord ce que Windows décrit lui-même (boutons.py), exact et presque immédiat ; la vision seulement en secours. Rien n'est cliqué au hasard :
si Jarvis ne trouve pas, ou hésite entre deux boutons, il vous le dit. Les gestes sensibles demandent votre accord ; mots de passe et paiements, jamais.
"""
from __future__ import annotations

import re
import time
from dataclasses import replace
from typing import Callable

from . import boutons, cerveaux, ecran
from .boutons import Bouton
from .ecran import EcranIndisponible, Fenetre
from .gardien import Demande, Refus, masquer
from .image import ImageIllisible
from .mains import GesteImpossible, Mains, lire_touches
from .web import mots, simple

# Votre accord à chaque fois, même si vous l'avez demandé : ce qui part, disparaît, s'installe ou engage.
_SENSIBLE = re.compile(r"\b(supprimer\w*|effacer|delete|remove|retirer|vider|formater|reinitialis\w*|reset|envoyer|envoi|send|publier|publish|poster|post|tweet\w*|partager|share|confirm\w*|valider|submit|"
                       r"soumettre|s ?abonner|subscribe|resilier|unsubscribe|se desabonner|desinstall\w*|uninstall|install(?:er)?|mettre a jour|update|telecharger|download|accepter\w*|accept|autoriser|allow|agree|"
                       r"oui|yes|deconnecter|deconnexion|log ?out|sign ?out|quitter|leave|bloquer|block|bannir|ban|expulser|kick|appeler|call|appel (?:vocal|video)|transferer|rembourser|refund|signer|remplacer|"
                       r"ecraser|overwrite|redemarrer|restart|eteindre|shut ?down|tout (?:fermer|supprimer)|ne pas enregistrer|don'?t save)\b")
_PAYER = re.compile(r"\b(payer|payez|pay(?: now)?|checkout|acheter|achetez|buy(?: now)?|commander|(?:passer|valider|confirmer|finaliser) (?:la |ma |votre |mon |l ?'?)?(?:commande|achat|paiement|panier)|"
                    r"place (?:your )?order|faire un don|donate|encherir|miser|trade|virement)\b")
_CARTE = re.compile(r"\b(carte (?:bancaire|de credit)|numero de carte|card number|cvv|cvc|cryptogramme|iban|code (?:pin|secret|de verification))\b")
_RECHERCHE = re.compile(r"recherch|search|adresse|address|url|filtr|trouver|find|cherch|quick switcher")
_OPTION = re.compile(r"\b(?:active[rz]?|desactive[rz]?|coche[rz]?|decoche[rz]?|allume[rz]?|coupe[rz]?|choisi[srt]*|selectionne[rz]?|(?:mets?|passe)\b.*\b(?:mode|theme|option|reglage))\b")
_LANCEURS = re.compile(r"^(searchhost|startmenuexperiencehost|shellexperiencehost|searchapp)$", re.I)  # y écrire, c'est lancer un programme
NAVIGATEURS = ("chrome", "msedge", "firefox", "opera", "brave", "vivaldi", "arc")
MAX_GESTES, MAX_DUREE = 14, 240
class Dite(str):
    """Un compte rendu à dire tel quel : l'IA pourrait l'embellir."""


PATIENCE = 1.0  # les essais la raccourcissent
ACTIONS = ("cliquer", "double_clic", "clic_droit", "ecrire", "ecrire_et_valider", "touche", "defiler_bas", "defiler_haut", "ouvrir_application", "ouvrir_site", "changer_de_fenetre", "attendre", "fini", "bloque")

# Où Jarvis en était : la souris, la fenêtre de devant et celle dont il s'occupait. Si vous n'avez rien touché depuis, « cette fenêtre » est encore celle-là.
_laisse: tuple[tuple[int, int], int, int] | None = None


def dit_par_vous(demande: Demande, texte: str) -> bool:
    """Tous les mots importants sont-ils dans votre phrase ? Sinon, l'idée vient de l'IA, ou d'un texte qu'elle a lu."""
    votre = {m[:5] for m in re.findall(r"[a-z0-9]+", simple(demande.texte))}
    return all(m[:5] in votre for m in re.findall(r"[a-z0-9]+", simple(texte)) if len(m) > 2 or m.isdigit())


def choisir_ecran(nom: str, postes: list[tuple], reference: tuple[int, int]) -> tuple:
    """« droite », « principal », « deuxième », « autre »… Le principal est celui qui commence en (0, 0)."""
    n = simple(nom)
    n = re.sub(r"\b(?:tout )?en (?:haut|bas)\b.*$|\bau (?:centre|milieu)$", "", n).strip() or n  # « à droite, en haut à gauche » : le coin n'est pas l'écran
    if len(postes) < 2:
        raise GesteImpossible("Je ne vois qu'un seul écran.")
    rang = sorted(postes, key=lambda z: (z[0], z[1]))
    ici = next((z for z in postes if z[0] <= reference[0] < z[2] and z[1] <= reference[1] < z[3]), postes[0])
    if re.search(r"princip|premier|\b1\b|\bun\b", n):
        return postes[0]
    if "gauch" in n:
        return rang[0]
    if "droit" in n:
        return rang[-1]
    if "autre" in n:
        return next(z for z in postes if z != ici)
    if re.search(r"secon|deuxieme|\b2\b|\bdeux\b", n):
        return postes[1]
    if re.search(r"troisieme|\b3\b|trois", n) and len(postes) > 2:
        return postes[2]
    if re.search(r"haut|dessus", n):
        return min(postes, key=lambda z: z[1])
    if re.search(r"\bbas\b|dessous", n):
        return max(postes, key=lambda z: z[1])
    raise GesteImpossible(f"Je ne sais pas quel écran est « {nom[:40]} ». Dites « gauche », « droite » ou « principal ».")


def choisir_fenetre(liste: list[Fenetre], nom: str) -> Fenetre | None:
    """La fenêtre que vous nommez : par son logiciel d'abord, puis par son titre."""
    dits = [m for m in re.findall(r"[a-z0-9]+", simple(nom)) if m not in ("la", "le", "les", "l", "fenetre", "de", "du", "d", "mon", "ma", "application", "logiciel", "page", "onglet")]
    if not dits:
        return None
    if dits[0].startswith("navigateur"):
        return next((f for f in liste if f.programme.lower() in NAVIGATEURS), None)
    alias = {"notepad": "bloc notes", "explorer": "explorateur fichiers dossier", "msedge": "edge", "code": "vscode visual studio code", "calculatorapp": "calculatrice"}
    for quoi in (lambda f: simple(f.programme) + " " + alias.get(f.programme.lower(), ""), lambda f: simple(f.titre)):
        for f in liste:
            m = re.findall(r"[a-z0-9]+", quoi(f))
            if all(d in m or (len(d) > 3 and any(x.startswith(d) for x in m)) for d in dits):
                return f
    return None


class Ordinateur:
    """Les gestes d'une demande. S'utilise avec « with »."""
    def __init__(self, gardien, demande: Demande):
        self.g, self.d = gardien, demande
        self.arret = demande.arret or cerveaux.Arret()
        self.mains = Mains(self.arret)
        self.sujet = 0  # la fenêtre dont il s'occupe
        self.enchaine = False  # une mission en plusieurs gestes

    def __enter__(self):
        self.mains.__enter__()
        self.d.main(True)
        return self

    def __exit__(self, *a):
        global _laisse
        self.mains.__exit__()
        d = self.mains.devant()
        _laisse = self.mains.position(), d.poignee if d else 0, self.sujet
        self.d.main(False)

    # --- votre accord
    def accorder(self, question: str, detail: str) -> None:
        """Pose la question. Bouger la souris pour y répondre ne compte pas comme « reprendre la main »."""
        self.mains.bouge = True
        try:
            self.g._demander(question)
            self.g.noter("Geste sensible", detail, "fait avec votre accord")
        except Refus:
            self.g.noter("Geste sensible", detail, "refusé")
            raise
        finally:
            self.arret.verifier()
            self.mains.laisse = self.mains.position()
            self.mains.bouge = False

    def juger(self, nom: str, f: Fenetre | None, secret: bool = False) -> None:
        """Avant un clic : faut-il votre accord, ou refuser tout net ?"""
        n = simple(nom)
        ou = f" dans « {f.titre[:60]} »" if f and f.titre else ""
        if _PAYER.search(n):
            raise Refus(f"« {nom[:60]} » engage de l'argent : je vous laisse cliquer vous-même.")
        if _SENSIBLE.search(n) or (f and f.programme.lower() in ("systemsettings", "applicationframehost") and re.search(r"parametres|settings", simple(f.titre))):
            self.accorder(f"Cliquer sur « {nom[:80]} »{ou} ?", f"{nom}{ou}")

    def nommee(self) -> str:
        """Le logiciel ouvert que votre phrase nomme : « écris bonjour dans Discord ». L'IA oublie parfois de le préciser."""
        liste = self.fenetres()
        for m in re.finditer(r"\b(?:dans|sur) (?:le |la |l ?'?|mon |ma )?([a-z0-9-]+(?: [a-z0-9]+)?)", simple(self.d.texte)):
            for nom in (m[1], m[1].split()[0]):
                if f := next((f for f in liste if choisir_fenetre([Fenetre(f.poignee, "", f.programme, f.zone, False)], nom)), None):
                    return f.programme
        return ""

    # --- où sommes-nous ?
    def fenetres(self) -> list[Fenetre]:
        return [f for f in ecran.fenetres(True) if not f.jarvis]

    def fenetre(self, nom: str = "") -> Fenetre:
        """Celle que vous nommez ; sinon celle où vous travaillez, jamais celle de Jarvis."""
        liste = self.fenetres()
        if nom and not re.fullmatch(r"\W*(?:la|cette|ma|celle|active|courante|fenetre|ci|en cours|devant|\W)*\W*", simple(nom)):
            if f := choisir_fenetre(liste, nom):
                return self._retenir(f)
            raise GesteImpossible(f"Je ne vois pas de fenêtre « {nom[:60]} » ouverte.")
        visibles = [f for f in liste if not f.reduite]
        devant = self.mains.devant()
        if self.sujet or (_laisse and self.mains.position() == _laisse[0] and devant and (devant.jarvis or devant.poignee == _laisse[1])):
            if f := next((f for f in visibles if f.poignee == (self.sujet or _laisse[2])), None):
                return self._retenir(f)
        f = next((f for f in visibles if devant and f.poignee == devant.poignee), None) or next(iter(visibles), None)
        if not f:
            raise GesteImpossible("Je ne vois aucune fenêtre ouverte, à part la mienne.")
        return self._retenir(f)

    def _retenir(self, f: Fenetre) -> Fenetre:
        self.sujet = f.poignee
        return f

    def boutons(self, f: Fenetre) -> list[Bouton]:
        res = []
        for b in boutons.lire([f.poignee, *ecran.volantes(f)], ecran.est_web(f.poignee)):
            if b.fenetre == f.poignee:  # seulement la partie visible, pour cliquer au bon endroit
                z = (max(b.zone[0], f.zone[0]), max(b.zone[1], f.zone[1]), min(b.zone[2], f.zone[2]), min(b.zone[3], f.zone[3]))
                if z[2] - z[0] < 4 or z[3] - z[1] < 4:
                    continue
                b = replace(b, zone=z)
            res.append(b)
        return res

    # --- trouver ce que vous nommez
    def viser(self, cible: str, f: Fenetre) -> Bouton:
        liste = self.boutons(f)
        trouves = boutons.trouver(liste, cible, f.zone)
        if not trouves and boutons.comprendre(cible)[0] and (barre := ecran.barre()):
            trouves = [b for b in boutons.trouver(boutons.lire([barre]), cible, f.zone) if b.genre == "bouton"]
        if len(trouves) == 1:
            return trouves[0]
        if trouves:
            raise GesteImpossible("J'en vois plusieurs : " + " ; ".join(f"« {b.nom[:50]} » {boutons.situer(b, f.zone)}" for b in trouves) + ". Lequel ?")
        return self.a_l_oeil(cible, f)

    def photographier(self, f: Fenetre) -> tuple[bytes, tuple]:
        """L'image de la fenêtre, telle qu'on la voit, menus compris. Elle reste en mémoire."""
        liste = ecran.fenetres()
        zone = next((x.zone for x in liste if x.poignee == f.poignee), f.zone)
        ecran._proteger(liste, zone, 0)
        with ecran._photographier(zone) as i:
            if ecran.vide(i):
                raise EcranIndisponible("L'image est toute noire : c'est le cas des jeux en plein écran et des vidéos protégées.")
            with i.reduire(1920) as r:
                return r.octets("jpeg", 88), zone

    def peut_voir(self, pourquoi: str) -> None:
        n = self.g.permissions()["ecran"]
        if n == "jamais":
            raise Refus(f"{pourquoi}, et vous m'avez coupé l'accès à l'écran. Vous pouvez le rallumer dans Permissions.")
        if not self.d.local:
            raise Refus(f"{pourquoi}, et l'IA de ce PC n'est pas installée pour regarder à ma place.")
        if n == "demander":
            self.accorder("Jarvis a besoin de regarder votre écran pour faire cela. D'accord ?", "Regarder l'écran")

    def a_l_oeil(self, cible: str, f: Fenetre) -> Bouton:
        """Windows ne connaît pas ce nom : l'IA de ce PC cherche sur l'image."""
        self.peut_voir(f"Je ne trouve pas « {cible[:60]} » par son nom")
        self.d.annoncer(f"Je cherche « {cible[:40]} » des yeux")
        self.mains.activer(f)
        self.d.voyant(True)
        try:
            image, zone = self.photographier(f)
        finally:
            self.d.voyant(False)
        point = cerveaux.pointer(image, cible, self.d.local, self.arret)
        if not point:
            raise GesteImpossible(f"Je ne vois pas « {cible[:60]} » dans « {f.titre[:60]} ». Je n'ai cliqué nulle part.")
        x, y = zone[0] + round(point[0] * (zone[2] - zone[0])), zone[1] + round(point[1] * (zone[3] - zone[1]))
        b = boutons.sous(x, y)
        petit = b and b.genre not in ("zone", "document", "") and b.zone[2] - b.zone[0] < .5 * (zone[2] - zone[0])
        return Bouton(b.genre if petit else "endroit", (b.nom if petit else "") or cible, (x - 1, y - 1, x + 1, y + 1), bool(b and b.secret))

    # --- vérifier
    def temoin(self, f: Fenetre) -> tuple:
        d = self.mains.devant()
        vignette = b""
        if self.g.permissions()["ecran"] != "jamais" and not f.reduite:
            try:
                with ecran._photographier(f.zone) as i, i.reduire(96) as r:
                    vignette = b"".join(r.pixels())
            except (EcranIndisponible, ImageIllisible, OSError):
                pass
        return (d.poignee, d.titre) if d else None, {x.poignee: x.titre for x in ecran.fenetres()}, {(b.genre, f"{b.nom}, {b.etat}" if b.etat else b.nom) for b in self.boutons(f)} if self.mains.existe(f) else set(), vignette

    def effet(self, avant: tuple, f: Fenetre, patience: float = 1.8) -> str:
        """Ce qui a changé après un geste. Vide : rien n'a bougé."""
        fin = time.monotonic() + patience * PATIENCE
        self.mains.bouge = not self.enchaine  # geste unique, déjà fait : vous pouvez reprendre votre souris, il n'y a plus rien à arrêter
        while True:
            self.mains.pause(.2 * PATIENCE)
            ici = self.temoin(f)
            if neuves := [t for h, t in ici[1].items() if h not in avant[1] and t]:
                return f"« {neuves[0][:80]} » s'est ouvert"
            if fermees := [t for h, t in avant[1].items() if h not in ici[1] and t]:
                return f"« {fermees[0][:80]} » s'est fermé"
            if ici[0] and avant[0] and ici[0] != avant[0]:
                return f"« {ici[0][1][:80]} » est maintenant devant"
            venus = [n for _, n in ici[2] - avant[2] if n]
            if len(venus) + len(avant[2] - ici[2]) > 0:
                return "l'affichage a changé" + (f" : je vois maintenant {', '.join(f'« {n[:40]} »' for n in sorted(venus, key=len)[:4])}" if venus else "")
            if time.monotonic() > fin:
                a, b = avant[3], ici[3]
                return "l'image a changé" if len(a) == len(b) and a and sum(abs(x - y) > 24 for x, y in zip(a, b)) > .004 * len(a) else ""

    # --- les gestes
    def souris(self, geste: str = "cliquer", cible: str = "", vers: str = "", beaucoup: bool = False, dans: str = "") -> str:
        if geste.startswith("defiler"):
            return self.defiler(geste.endswith("bas"), beaucoup)
        if geste == "deplacer":
            return self.deplacer(vers or cible)
        f = self.fenetre(dans)
        if cible:
            b = self.viser(cible, f)
        else:  # « clique ici »
            x, y = self.mains.position()
            f = self.mains.sous(x, y)
            if raison := self.mains.interdite(f):
                raise Refus(raison)
            b = boutons.sous(x, y) or Bouton("endroit", "", (x, y, x, y))
            b = Bouton(b.genre, b.nom, (x, y, x, y), b.secret, f.poignee)
        return self.cliquer(b, f, geste)

    def cliquer(self, b: Bouton, f: Fenetre, geste: str = "cliquer") -> str:
        if raison := self.mains.interdite(f):
            raise Refus(raison)
        self.juger(b.nom, f)
        nom = f"« {b.nom[:60]} »" if b.nom else "cet endroit"
        self.d.annoncer(f"Je clique sur {nom}")
        ailleurs = b.fenetre and b.fenetre != f.poignee  # menu ouvert, ou barre des tâches : ne pas remettre la fenêtre devant, cela le fermerait
        if not ailleurs:
            self.mains.activer(f)
        avant = self.temoin(f)
        self.mains.aller(*b.centre)
        self.mains.cliquer(geste, b.fenetre or f.poignee)
        fait = {"double_clic": "J'ai double-cliqué sur", "clic_droit": "J'ai fait un clic droit sur"}.get(geste, "J'ai cliqué sur")
        vu = self.effet(avant, f)
        return f"{fait} {nom} : {vu}." if vu else f"{fait} {nom}, mais je ne vois rien changer à l'écran."

    def defiler(self, bas: bool, beaucoup: bool = False) -> str:
        f = self.fenetre()
        x, y = self.mains.position()
        sous = self.mains.sous(x, y)
        if not sous or sous.poignee != f.poignee:
            self.mains.activer(f)
            self.mains.aller((f.zone[0] + f.zone[2]) // 2, (f.zone[1] + f.zone[3]) // 2)
        avant = self.temoin(f)
        self.mains.defiler((30 if beaucoup else 5) * (1 if bas else -1))
        sens = "vers le bas" if bas else "vers le haut"
        return f"J'ai fait défiler {sens}." if self.effet(avant, f, .5) else f"J'ai voulu défiler {sens}, mais rien n'a bougé : c'est peut-être déjà le bout."

    def deplacer(self, vers: str) -> str:
        poste = choisir_ecran(vers, ecran.ecrans(), self.mains.position())
        g, t, d, b = poste
        n = simple(vers)
        coin = boutons.comprendre(re.sub(r"^.*?\b(?=en (?:haut|bas))", "", n))[2] if re.search(r"\ben (haut|bas)\b", n) else set()
        x = g + round((d - g) * (.08 if "gauche" in coin else .92 if "droite" in coin else .5))
        y = t + round((b - t) * (.08 if "haut" in coin else .92 if "bas" in coin else .5))
        self.mains.aller(x, y)
        f = self.mains.sous(x, y)
        sur = next((v for v in self.fenetres() if f and v.poignee == f.poignee), None)  # ni le bureau, ni la barre des tâches
        self.sujet = sur.poignee if sur else 0
        return f"J'y suis{f' : je suis sur « {sur.titre[:60]} »' if sur else ''}."

    # --- le clavier
    def _champ(self, champ: str, f: Fenetre) -> Bouton:
        """Là où le texte ira. Jamais dans un mot de passe ni une carte bancaire."""
        if champ:
            b = self.viser(champ, f)
            if b.secret:
                raise Refus("C'est un champ secret : je n'y écris jamais. Je vous laisse le remplir.")
            self.cliquer(b, f)
        else:
            self.mains.activer(f)
        self.mains.pause(.1)
        ici = boutons.choisi()
        if champ and ici and not (ici.zone[0] - 9 <= b.centre[0] <= ici.zone[2] + 9 and ici.zone[1] - 9 <= b.centre[1] <= ici.zone[3] + 9):
            raise GesteImpossible(f"J'ai cliqué sur « {b.nom[:40]} », mais ce n'est pas lui qui recevrait le texte : je n'écris pas.")
        if not ici or (ici.genre not in ("champ", "document", "liste", "nombre") and not champ):
            raise GesteImpossible(f"Aucun champ de texte n'est sélectionné dans « {f.titre[:60]} ». Dites-moi dans quel champ écrire.")
        if ici.secret or _CARTE.search(simple(ici.nom)) or re.search(r"mot de passe|password", simple(ici.nom)):
            raise Refus("C'est un champ secret : je n'y écris jamais. Je vous laisse le remplir.")
        return ici

    def _entree_libre(self, ici: Bouton | None) -> bool:
        return bool(ici) and (ici.genre == "document" or bool(_RECHERCHE.search(simple(ici.nom))))

    def ecrire(self, texte: str, champ: str = "", valider: bool = False, f: Fenetre | None = None) -> str:
        if not texte.strip():
            raise GesteImpossible("Je n'ai pas compris quoi écrire.")
        if masquer(texte) != texte:
            raise Refus("Je n'écris ni mot de passe, ni clé, ni numéro de carte.")
        f = f or self.fenetre()
        if (raison := self.mains.interdite(f)) or _LANCEURS.match(f.programme):
            raise Refus(raison or "Je n'écris pas dans le menu Démarrer : demandez-moi plutôt d'ouvrir l'application.")
        ici = self._champ(champ, f)
        if valider and not self._entree_libre(ici) or valider and f.programme.lower() == "explorer":
            self.accorder(f"Écrire puis envoyer « {texte[:200]} » dans « {f.titre[:60]} » ?", f"{texte} dans {f.titre}")
        elif not dit_par_vous(self.d, texte):  # ces mots ne sont pas les vôtres
            self.accorder(f"Écrire « {texte[:300]} » dans « {f.titre[:60]} » ?", f"{texte} dans {f.titre}")
        self.mains.activer(f)
        avant = self.temoin(f)
        self.d.annoncer("J'écris")
        self.mains.ecrire(texte)
        ou = f"« {ici.nom[:40]} »" if ici.nom else f"« {f.titre[:40]} »"
        lu = boutons.contenu()
        sur = simple(" ".join(texte.split())) in simple(" ".join((lu or "").split()))
        if not valider:
            return f"J'ai écrit « {texte[:80]} » dans {ou}." if sur else f"J'ai écrit « {texte[:80]} » dans {ou}, mais je n'ai pas pu relire le champ : vérifiez."
        self.mains.touches((13,))
        vu = self.effet(avant, f, 3)
        return f"J'ai écrit « {texte[:80]} » et validé : {vu or 'mais je ne vois rien changer'}."

    def appuyer(self, touche: str, f: Fenetre | None = None) -> str:
        codes, f = lire_touches(touche), f or self.fenetre()
        if raison := self.mains.interdite(f):
            raise Refus(raison)
        self.mains.activer(f)
        self.mains.pause(.05)
        ici = boutons.choisi()
        if 32 in codes and ici and ici.genre not in ("champ", "document"):
            self.juger(ici.nom, f)  # la barre d'espace appuie sur le bouton sélectionné
        if (13 in codes and not self._entree_libre(ici)) or 46 in codes:
            self.accorder(f"Appuyer sur {touche.strip()} dans « {f.titre[:60]} » ?", f"{touche} dans {f.titre}")
            self.mains.activer(f)
        avant = self.temoin(f)
        self.mains.touches(codes)
        vu = self.effet(avant, f, .8)
        return f"J'ai appuyé sur {touche.strip()}" + (f" : {vu}." if vu else ".")

    # --- les fenêtres
    def ranger(self, action: str, nom: str = "", vers: str = "", f: Fenetre | None = None) -> str:
        f = f or self.fenetre(nom)
        if raison := self.mains.interdite(f):
            raise Refus(raison)
        qui = f"« {f.titre[:60]} »"
        if action == "deplacer":
            postes, centre = ecran.ecrans(), ((f.zone[0] + f.zone[2]) // 2, (f.zone[1] + f.zone[3]) // 2)
            poste = choisir_ecran(vers or "autre", postes, centre)
            self.mains.deplacer(f, poste)
            return f"{qui} est sur l'autre écran." if self._arrivee(f, poste) and "autre" in simple(vers or "autre") else f"{qui} y est." if self._arrivee(f, poste) else f"J'ai voulu déplacer {qui}, mais elle n'a pas suivi."
        if action == "afficher":
            self.mains.activer(f)
            self._suivre(f)
            return f"{qui} est devant vous."
        self.mains.ranger(f, action)
        fini = {"fermer": lambda: not self.mains.existe(f), "reduire": lambda: any(x.poignee == f.poignee and x.reduite for x in self.fenetres()),
                "agrandir": lambda: self._plein(f), "restaurer": lambda: not self._plein(f)}[action]
        for _ in range(12):
            if fini():
                return {"fermer": f"{qui} est fermée.", "reduire": f"{qui} est réduite.", "agrandir": f"{qui} est agrandie.", "restaurer": f"{qui} a repris sa taille."}[action]
            self.mains.pause(.15)
        return f"J'ai demandé à {qui} de se fermer, mais elle est encore là : elle attend sûrement une réponse, comme enregistrer ou non." if action == "fermer" else f"{qui} n'a pas voulu."

    def _plein(self, f: Fenetre) -> bool:
        from .mains import _u
        return bool(_u().IsZoomed(f.poignee))

    def _arrivee(self, f: Fenetre, poste: tuple) -> bool:
        for _ in range(8):
            ici = next((x for x in ecran.fenetres(True) if x.poignee == f.poignee), None)
            if ici and max(ecran.ecrans(), key=lambda z: ecran.commun(z, ici.zone)) == poste:
                return True
            self.mains.pause(.1)
        return False

    def _suivre(self, f: Fenetre) -> None:
        """Pose la souris sur la fenêtre qu'on vient d'afficher : on voit où Jarvis se trouve."""
        z = next((x.zone for x in ecran.fenetres() if x.poignee == f.poignee), None)
        if z:
            self.mains.aller((z[0] + z[2]) // 2, (z[1] + z[3]) // 2)

    def ouverte(self, nom: str, avant: set[int], patience: float = 12) -> Fenetre | None:
        """La fenêtre d'une application qu'on vient de lancer : une nouvelle, ou celle qui existait déjà et repasse devant."""
        fin = time.monotonic() + patience
        while time.monotonic() < fin:
            liste = self.fenetres()
            neuves = [f for f in liste if f.poignee not in avant and not f.reduite]
            if f := choisir_fenetre(neuves, nom):
                return f
            d = self.mains.devant()
            if d and (f := choisir_fenetre([x for x in liste if x.poignee == d.poignee], nom)):
                return f
            self.mains.pause(.25)
        return neuves[0] if len(neuves) == 1 else None

    # --- plusieurs gestes à la suite : voir, décider, agir, vérifier
    def mission(self, but: str, ouvrir: Callable[[str], str], site: Callable[[str], str]) -> str:
        self.peut_voir("Pour enchaîner plusieurs gestes, je dois voir l'écran")
        faits, verifies, debut, rates, self.enchaine = [], 0, time.monotonic(), 0, True
        self.d.voyant(True)
        try:
            for _ in range(MAX_GESTES):
                self.arret.verifier()
                if time.monotonic() - debut > MAX_DUREE:
                    return "Je m'arrête : cela prend trop de temps. " + self._bilan(faits)
                self.sujet = 0  # un geste a pu ouvrir une autre fenêtre : on repart de celle de devant
                f = self.fenetre()
                if raison := self.mains.interdite(f):
                    return f"Je m'arrête : {raison}"
                self.mains.activer(f)
                self.mains.pause(.15)
                liste = self.boutons(f)
                liste = sorted(liste, key=lambda b: b.genre in ("texte", "zone", "image"))[:90]
                image, _ = self.photographier(f)
                c = cerveaux.choisir_geste(image, self._question(but, f, liste, faits), ACTIONS, self.d.local, self.arret)
                action, texte = c.get("action"), str(c.get("texte") or "").strip()
                self.d.annoncer(str(c.get("constat") or "Je regarde")[:90])
                if action == "bloque":
                    return f"Je m'arrête là : {texte or c.get('constat') or 'je ne sais pas comment continuer'}. " + self._bilan(faits)
                if action == "fini":
                    reussi, vu = self.verdict(image, but, liste, f)
                    if reussi and not any(g != "vérification" and not r.startswith("Impossible") for g, r in faits):
                        return f"Je n'ai rien eu à faire : d'après ce que je vois, c'est déjà le cas. {vu[:1].upper()}{vu[1:]}"
                    if reussi:
                        return f"C'est fait. {vu[:1].upper()}{vu[1:]}"
                    verifies += 1
                    faits.append(("vérification", f"le but n'est pas encore atteint : {vu}"[:240]))
                    if verifies > 2:
                        return f"Je crois avoir fini, mais je n'en suis pas sûr : {vu} " + self._bilan(faits)
                    continue
                geste, res = self._un_geste(action, texte, int(c.get("element") or 0), liste, f, ouvrir, site)
                rates = rates + 1 if "rien changer" in res or "rien n'a bougé" in res else 0
                faits.append((geste, res))
                self.g.noter("Geste", geste, "fait")
                if rates > 2 or sum(g == geste for g, _ in faits) > 3:
                    return "Je m'arrête : mes gestes n'ont plus d'effet. " + self._bilan(faits)
            return "Je m'arrête : trop de gestes pour cette demande. " + self._bilan(faits)
        finally:
            self.d.voyant(False)

    def verdict(self, image: bytes, but: str, liste: list[Bouton], f: Fenetre) -> tuple[bool, str]:
        """Est-ce vraiment fait ? Pour une case ou un choix, le programme compare lui-même avec ce que dit Windows."""
        v = cerveaux.verifier_but(image, but, self._elements(liste, f), boutons.ETATS, self.d.local, self.arret)
        n, voulu, vu = int(v.get("option") or 0), str(v.get("etat_voulu") or ""), str(v.get("preuve") or "")[:240]
        b = liste[n - 1] if 0 < n <= len(liste) else None
        option = bool(_OPTION.search(simple(but)))
        if option and b and b.etat and voulu:
            return b.etat == voulu, f"« {b.nom[:80]} » est {b.etat}." if b.etat == voulu else f"« {b.nom[:80]} » est encore {b.etat}."
        if option and any(x.etat for x in liste):  # une option, mais pas celle-ci sous les yeux : rien ne le prouve
            return False, "je ne vois pas l'état de cette option à l'écran."
        return v.get("atteint") is True, vu

    @staticmethod
    def _bilan(faits: list[tuple[str, str]]) -> str:
        gestes = [r for g, r in faits if g != "vérification"]
        return f"Dernier geste : {gestes[-1]}" if gestes else "Je n'ai touché à rien."

    @staticmethod
    def _elements(liste: list[Bouton], f: Fenetre) -> str:
        return "\n".join(f"{n}. {b} {boutons.situer(b, f.zone)}" for n, b in enumerate(liste, 1)) or "aucun n'est décrit : sers-toi de l'image"

    def _question(self, but: str, f: Fenetre, liste: list[Bouton], faits: list) -> str:
        autres = " ; ".join(dict.fromkeys(x.nom[:60] for x in self.fenetres() if x.poignee != f.poignee))[:500]
        return (f"But donné par l'utilisateur : « {but[:500]} »\n\nFenêtre active, celle de l'image : {f.nom[:120]}\nAutres fenêtres : {autres or 'aucune'}\n\n"
                "Déjà fait :\n" + ("\n".join(f"{n}. {g} → {r[:220]}" for n, (g, r) in enumerate(faits[-8:], 1)) or "rien encore")
                + "\n\nÉléments de la fenêtre active :\n" + self._elements(liste, f))

    def _un_geste(self, action: str, texte: str, n: int, liste: list[Bouton], f: Fenetre, ouvrir: Callable[[str], str], site: Callable[[str], str]) -> tuple[str, str]:
        """Fait un geste de la mission. Une impossibilité est racontée à l'IA, qui cherche autrement ; votre refus, lui, arrête tout."""
        b = liste[n - 1] if 0 < n <= len(liste) else None
        nom = f"{action} {b or texte}".strip()
        try:
            if action in ("cliquer", "double_clic", "clic_droit"):
                return nom, self.cliquer(b or self.viser(texte, f), f, action)
            if action.startswith("ecrire"):
                if b:
                    if b.secret:
                        raise Refus("C'est un champ secret : je n'y écris jamais. Je vous laisse le remplir.")
                    self.cliquer(b, f)
                return nom, self.ecrire(texte, "", action.endswith("valider"), f)
            if action == "touche":
                return nom, self.appuyer(texte)
            if action.startswith("defiler"):
                return nom, self.defiler(action.endswith("bas"))
            if action == "ouvrir_application":
                avant = {x.poignee for x in self.fenetres()}
                self.mains.bouge = True  # la question peut s'afficher : bouger la souris pour répondre est normal
                try:
                    res = ouvrir(texte)
                finally:
                    self.mains.laisse, self.mains.bouge = self.mains.position(), False
                return nom, res.split(" Si c'est aussi un site")[0] + ("" if self.ouverte(texte, avant) else " Sa fenêtre n'est pas encore visible.")
            if action == "ouvrir_site":
                if not dit_par_vous(self.d, re.sub(r"^https?://|^www\.|\.(?:com|fr|org|net|tv|io|be|ch)\b.*$", "", texte.lower())):
                    self.accorder(f"Ouvrir le site {texte[:150]} ?", texte)
                return nom, site(texte)
            if action == "changer_de_fenetre":
                return nom, self.ranger("afficher", texte)
            self.mains.pause(1.5)
            return nom, "J'ai attendu un peu."
        except (GesteImpossible, EcranIndisponible) as e:
            return nom, f"Impossible : {e}"
