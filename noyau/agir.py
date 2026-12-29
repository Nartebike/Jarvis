"""Se servir du PC à votre place : trouver ce que vous nommez, faire le geste, puis vérifier que l'écran a vraiment changé.

D'abord ce que Windows décrit lui-même (boutons.py), exact et presque immédiat ; la vision seulement en secours. Rien n'est cliqué au hasard :
si Jarvis ne trouve pas, ou hésite entre deux boutons, il vous le dit. Les gestes sensibles demandent votre accord ; mots de passe et paiements, jamais.
"""
from __future__ import annotations

import re
import time
from dataclasses import replace
from typing import Callable

from . import boutons, cerveaux, ecran, ecrit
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
_DISCORD = re.compile(r"^discord", re.I)
_CHAMP_MESSAGE = re.compile(r"messag|envoyer|repond|reply|commentaire|comment|ecrire|write|publi|chat")
_CONVERSATIONS = re.compile(r"^(discord\w*|whatsapp\w*|telegram\w*|messenger|signal|slack|ms-?teams|teams)$", re.I)
_CHAMP_CONVERSATION = re.compile(r"\bmessages?\b|\bchat\b|\b(?:repondre|reply|envoyer|ecrire|write|send)\b.*(?:\ba\b|@|#|\bto\b)")
# Demandez-vous de l'envoyer ? « corrige mon message et envoie-le », « dis à Paul que… », mais pas « sans l'envoyer » ni « le message que j'envoie ».
_ENVOIE = re.compile(r"(?:^\W*(?:(?:ok|bon|allez|vas-y|jarvis)\W+)*(?:(?:est-ce que )?tu peux |peux[- ]tu |il faut que tu |je veux que tu )?|\b(?:et|puis|ensuite)\b\W*|,\s*)(?:tu )?(?:me )?(?:l['’]|le |la )?(?:envoi(?:e|es|s)?|envoy(?:er|ez)|poste[rz]?|balance)\b", re.I)
_DIS_A = re.compile(r"\b(?:dis|dit|dire|réponds?|répondre|écris|écrire|demande|préviens|annonce)(?:[- ](?:lui|leur|les)\b|\s+(?:à|a|au|aux)\b)"
                    r"|\b(?:dis|dit|dire|réponds?|répondre|annonce)\b(?: en \w+)? (?:sur|dans) \w+(?: en \w+)? (?:que\b|qu['’])", re.I)
_SANS_ENVOYER = re.compile(r"\b(?:sans|n['’e]|ne)\s*(?:l['’]|le |la )?envo\w+|\benvo\w+(?:[- ]l[ea])? (?:pas|rien|surtout pas)\b|\b(?:pas|avant de|avant que) (?:tu )?(?:l['’]|le |la )?envo\w+", re.I)
_A_QUI = re.compile(r"\b(?:dis|dit|dire|reponds?|repondre|ecris|ecrire|demande|envoie|envoyer|envoi|poste)(?:[- ](?:le|la|ca|un message|mon message|ce message))? (?:a|au|aux|dans|sur) (?:le |la |les |mes |l ?'?|salon |groupe |canal )*#?@?([\w-]+)")
_TOUS = frozenset("tous tout toute toutes lui leur eux tt discord potes pote amis copains copines gars autres groupe equipe team monde joueurs mecs bande".split())
NAVIGATEURS = ("chrome", "msedge", "firefox", "opera", "brave", "vivaldi", "arc")
MAX_GESTES, MAX_DUREE = 14, 240
class Dite(str):
    """Un compte rendu à dire tel quel : l'IA pourrait l'embellir."""


PATIENCE = 1.0  # les essais la raccourcissent
ACTIONS = ("cliquer", "double_clic", "clic_droit", "ecrire", "ecrire_et_valider", "touche", "defiler_bas", "defiler_haut", "ouvrir_application", "ouvrir_site", "changer_de_fenetre", "attendre", "fini", "bloque")

# Où Jarvis en était : la souris, la fenêtre de devant et celle dont il s'occupait. Si vous n'avez rien touché depuis, « cette fenêtre » est encore celle-là.
_laisse: tuple[tuple[int, int], int, int] | None = None
# Le dernier message corrigé : sa fenêtre, votre texte et le mien. En mémoire seulement, pour « remets comme avant ».
_corrige: tuple[int, str, str] | None = None


def dit_par_vous(demande: Demande, texte: str) -> bool:
    """Tous les mots importants sont-ils dans votre phrase ? Sinon, l'idée vient de l'IA, ou d'un texte qu'elle a lu."""
    votre = {m[:5] for m in re.findall(r"[a-z0-9]+", simple(demande.texte))}
    return all(m[:5] in votre for m in re.findall(r"[a-z0-9]+", simple(texte)) if len(m) > 2 or m.isdigit())


def veut_envoyer(phrase: str, dicte: bool = False) -> bool:
    """Votre phrase demande-t-elle l'envoi ? dicte : le texte vient de vous ou de l'IA, « dis à Paul que… » suffit alors."""
    return bool(_ENVOIE.search(phrase) or dicte and _DIS_A.search(phrase)) and not _SANS_ENVOYER.search(phrase)


def _langue(nom: str) -> str:
    """« neerlandais » : avec ses accents, pour vous le dire."""
    return {"neerlandais": "néerlandais", "suedois": "suédois", "coreen": "coréen", "francais": "français"}.get(nom, nom)


def _court(texte: str, place: int = 220) -> str:
    texte = " ".join(texte.replace(ecrit.OBJET, "").split())
    return texte if len(texte) <= place else texte[:place].rsplit(" ", 1)[0] + "…"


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
        self.jeu: Fenetre | None = None  # le jeu où vous êtes : on n'y touche pas, et on vous y ramène
        self.parti = False  # avons-nous quitté le jeu ?

    def __enter__(self):
        d = self.mains.devant()
        self.jeu = d if self.mains.en_jeu(d) else None
        self.mains.jeu = self.mains.fond = bool(self.jeu)
        self.mains.__enter__()
        self.d.main(True)
        return self

    def __exit__(self, *a):
        global _laisse
        self.mains.__exit__()
        d = self.mains.devant()
        if self.jeu and self.parti and (not d or d.poignee in (0, self.sujet) or d.jarvis):  # si vous êtes allé ailleurs vous-même, on vous y laisse
            self.mains.rendre(self.jeu)
            d = self.mains.devant()
        _laisse = self.mains.position(), d.poignee if d else 0, self.sujet
        self.d.main(False)

    # --- votre accord
    def accorder(self, question: str, detail: str, message: bool = False) -> None:
        """Pose la question. Bouger la souris pour y répondre ne compte pas comme « reprendre la main ».
        message : c'est un de vos messages, et vous l'avez demandé ; votre bouton « Accès permanent » vaut alors réponse."""
        if message and self.g.permanent:
            self.g.noter("Message", detail, "fait (accès permanent)")
            return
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
        self.mains.surveiller()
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

    def ecrire(self, texte: str, champ: str = "", valider: bool = False, f: Fenetre | None = None, langue: str = "") -> str:
        """langue : vos mots sont d'abord traduits ; c'est toujours vous qui les avez dits."""
        if not texte.strip():
            raise GesteImpossible("Je n'ai pas compris quoi écrire.")
        if masquer(texte) != texte:
            raise Refus("Je n'écris ni mot de passe, ni clé, ni numéro de carte.")
        f = f or self.fenetre()
        if (raison := self.mains.interdite(f)) or _LANCEURS.match(f.programme):
            raise Refus(raison or "Je n'écris pas dans le menu Démarrer : demandez-moi plutôt d'ouvrir l'application.")
        if self.jeu and f.poignee == self.jeu.poignee:
            raise GesteImpossible("Vous êtes en jeu, et je n'écris jamais dedans. Dites-moi où écrire, par exemple « dans Discord ».")
        siens = dit_par_vous(self.d, texte)
        if langue:
            self.d.annoncer("Je traduis")
            texte = self._correction(texte, f"traduis en {langue}")
        if self.jeu and not champ and self._discord(f):
            return self._ecrire_en_jeu(texte, valider, f, siens)
        ici = self._champ(champ, f)
        libre = self._libre(ici, f) and (siens or not self.d.web)
        if valider and not self._entree_libre(ici) or valider and f.programme.lower() == "explorer":
            self.accorder(f"Écrire puis envoyer « {texte[:200]} » dans « {f.titre[:60]} » ?", f"{texte} dans {f.titre}", libre and veut_envoyer(self.d.texte, True))
        elif not siens:  # ces mots ne sont pas les vôtres
            self.accorder(f"Écrire « {texte[:300]} » dans « {f.titre[:60]} » ?", f"{texte} dans {f.titre}", libre)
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

    # --- le message que vous êtes en train d'écrire
    @staticmethod
    def _discord(f: Fenetre) -> bool:
        return bool(_DISCORD.match(f.programme) or ecran.est_web(f.poignee) and re.search(r"\bdiscord\b", f.titre, re.I))

    def _prendre(self, f: Fenetre) -> None:
        """Passe sur la fenêtre du message. Depuis un jeu : quand vos mains sont au repos, et le temps d'écrire seulement."""
        if self.jeu and not self.parti:
            self.d.annoncer("J'attends que vous lâchiez les touches")
            self.mains.calme(lambda: self.d.dire("Lâchez les touches une seconde, et j'écris. "))
            self.mains.fond, self.parti = False, True
        self.mains.activer(f)

    def _ou_ecrire(self, nom: str = "") -> Fenetre:
        """La fenêtre de votre message. Jamais le jeu : si vous jouez, c'est Discord."""
        f = self.fenetre(nom or self.nommee())
        if self.jeu and f.poignee == self.jeu.poignee:
            f = next((x for x in self.fenetres() if self._discord(x)), None)
            if not f:
                raise GesteImpossible("Vous êtes en jeu et je ne vois pas Discord ouvert. Dites-moi dans quel logiciel est votre message.")
            self._retenir(f)
        if raison := self.mains.interdite(f):
            raise Refus(raison)
        return f

    def _libre(self, champ: Bouton, f: Fenetre) -> bool:
        """L'accès permanent vaut-il ici ? Seulement dans une conversation, et la bonne si vous avez dit à qui."""
        n, ou = simple(champ.nom), simple(f"{champ.nom} {f.titre}")
        if champ.secret or _RECHERCHE.search(n) or not (_CONVERSATIONS.match(f.programme) or self._discord(f) or _CHAMP_CONVERSATION.search(n)):
            return False
        qui = _A_QUI.search(simple(self.d.texte))
        return not qui or qui[1] in _TOUS or qui[1] in ou or qui[1] in simple(f.programme)

    @staticmethod
    def _salon(champ: Bouton, f: Fenetre) -> str:
        """« #général », « @Paul » : où le message part, pour vous le dire."""
        m = re.search(r"[#@][^\s,»]+(?: [^\s,»]+)?", champ.nom) or re.search(r"[#@][^\s,»|]+", f.titre)
        return m[0] if m else f"« {f.titre[:60]} »"

    def _message(self, f: Fenetre, discret: bool = False) -> boutons.Ecrit | None:
        """Le champ où vous écrivez ; sinon le seul champ rempli de la fenêtre qui ressemble à un message. None : rien d'écrit.
        discret : lit sans mettre la fenêtre devant, pour ne pas vous sortir de votre jeu."""
        web = ecran.est_web(f.poignee)

        def bon(e: boutons.Ecrit | None) -> bool:
            n = simple(e.champ.nom) if e else ""
            return bool(e) and not e.champ.secret and not _CARTE.search(n) and (e.champ.genre == "champ" or e.champ.genre == "document" and not web)
        rempli = lambda e: bon(e) and (t := ecrit.lire(e.texte).vu.strip()) and simple(t) != simple(e.champ.nom) and not (web and _RECHERCHE.search(simple(e.champ.nom)))
        if discret:
            if web:
                boutons.lire([f.poignee], True)
        else:
            self._prendre(f)
            self.mains.pause(.12)
            ici = boutons.ecrit()
            if web and not bon(ici):  # ces logiciels ne se décrivent qu'à la deuxième demande
                boutons.lire([f.poignee], True)
                ici = boutons.ecrit()
            if ici and ici.champ.secret:
                raise Refus("C'est un champ secret : je ne le lis jamais.")
            if rempli(ici):
                return ici
        if autres := [e for e in boutons.ecrits(f.poignee) if rempli(e)]:
            place = lambda e: (bool(_CHAMP_MESSAGE.search(simple(e.champ.nom))), (e.champ.zone[2] - e.champ.zone[0]) * (e.champ.zone[3] - e.champ.zone[1]))
            e = max(autres, key=place)
            if len(autres) > 1 and not place(e)[0]:
                raise GesteImpossible(f"Je vois plusieurs textes dans « {f.titre[:60]} ». Cliquez dans celui à corriger, puis redemandez-moi.")
            if discret:
                return e
            if boutons.viser(e.champ):
                self.mains.pause(.12)
                if (lu := boutons.ecrit()) and lu.texte == e.texte:
                    return lu
        return None

    def _deja_envoye(self, f: Fenetre) -> boutons.Ecrit:
        """Discord rouvre votre dernier message avec la flèche du haut, si le champ est vide."""
        ici = boutons.ecrit()
        if not ici or ici.champ.genre != "champ" or not _CHAMP_MESSAGE.search(simple(ici.champ.nom)):
            vide = next((e for e in boutons.ecrits(f.poignee) if re.search(r"messag", simple(e.champ.nom))), None)
            if not vide or not boutons.viser(vide.champ):
                raise GesteImpossible("Je ne trouve pas le champ où l'on écrit dans Discord. Cliquez dedans, puis redemandez-moi.")
            self.mains.pause(.12)
            ici = boutons.ecrit()
        self._devant(f)
        self.mains.touches((38,))
        fin = time.monotonic() + 2
        while time.monotonic() < fin:
            self.mains.pause(.1)
            e = boutons.ecrit()
            if e and e.champ.genre == "champ" and e.champ.zone != ici.champ.zone and ecrit.lire(e.texte).vu.strip():
                self.mains.pause(.15)
                return boutons.ecrit() or e
        raise GesteImpossible("Je n'ai pas réussi à rouvrir votre dernier message dans Discord.")

    def _devant(self, f: Fenetre) -> None:
        d = self.mains.devant()
        if not d or d.poignee != f.poignee:
            raise GesteImpossible("La fenêtre a changé : je me suis arrêté avant d'écrire.")

    def _retoucher(self, t: ecrit.Texte, gestes: list[tuple[int, int, str]], f: Fenetre, champ: Bouton) -> None:
        """Remplace seulement les mots qui changent, du dernier au premier. Chaque sélection est relue avant d'écrire dessus."""
        faits = 0
        for x, y, neuf in gestes:
            self.arret.verifier()
            vise = False
            for _ in range(4):  # si ces mots ne se laissent pas sélectionner seuls, avec celui d'avant
                if (mots_ := t.fragment(x, y)) and (vise := boutons.choisir(*mots_)):
                    break
                a = max(t.vu.rfind(" ", 0, max(x - 1, 0)) + 1, t.vu.rfind("\n", 0, x) + 1)
                if a >= x or any(p < x and a < q for p, q in t.fixes):
                    break
                x, neuf = a, t.vu[a:x] + neuf
            if not vise:
                break
            self._devant(f)
            self.mains.ecrire(neuf)
            faits += 1
        if faits == len(gestes):
            return
        if faits or champ.genre != "champ" or ecrit.OBJET in t.vu or "\ufeff" in t.brut.strip("\ufeff\n"):
            raise GesteImpossible("Je n'ai corrigé qu'une partie du message : je n'arrivais plus à y placer le curseur. Relisez-le." if faits else
                                  "Je n'arrive pas à placer le curseur dans ce champ : je n'ai rien changé.")
        self._devant(f)  # aucun mot n'a bougé et il n'y a ni mention ni emoji à perdre : tout le texte d'un coup
        self.mains.touches((17, 65))
        self.mains.pause(.05)
        self.mains.ecrire(ecrit.appliquer(t.vu, gestes))

    def _relu(self, attendu: str) -> bool:
        fin = time.monotonic() + 1
        while time.monotonic() < fin:
            if (e := boutons.ecrit()) and ecrit.lire(e.texte).vu.strip() == attendu.strip():
                return True
            self.mains.pause(.06)
        return False

    def _correction(self, texte: str, consigne: str) -> str:
        """La version corrigée, vérifiée par le programme. Si l'IA a changé autre chose que les fautes, ligne par ligne ; sinon, on n'y touche pas."""
        traduit = bool(ecrit.TRADUIRE.match(simple(consigne)))

        def une(morceau: str) -> str | None:
            if not re.search(r"[^\W\d_]", morceau):
                return morceau
            marque = "🔹" if "🔹" not in morceau else "🔸"
            try:
                pret = ecrit.preparer(morceau)
                rendu = self.d.corriger((ecrit.sans_sms(pret) if traduit else pret).replace(ecrit.OBJET, marque), consigne)
            except cerveaux.ErreurIA as x:
                raise GesteImpossible(f"Je n'ai rien changé : {x}") from None
            rendu = ecrit.replacer(rendu, morceau, traduit) if consigne else ecrit.finir(rendu, morceau)
            rendu = rendu.replace(marque, ecrit.OBJET) if ecrit.OBJET in morceau else rendu
            return rendu if ecrit.fidele(morceau, rendu, bool(consigne)) else None
        if (tout := une(texte)) is not None:
            return tout
        lignes = texte.split("\n")
        morceaux = [une(l) for l in lignes] if len(lignes) > 1 else [None]
        if all(m is None or m == l for m, l in zip(morceaux, lignes)):
            raise GesteImpossible("Je n'ai pas réussi à " + ("traduire" if traduit else "réécrire" if consigne else "corriger") + " ce message sans en changer le sens : je n'y ai pas touché.")
        return "\n".join(l if m is None else m for m, l in zip(morceaux, lignes))

    def corriger(self, nom: str = "", consigne: str = "", envoye: bool = False, envoyer: bool = False) -> str:
        """Lit le message que vous écrivez et corrige ses fautes. Il ne part que si vous l'avez demandé (envoyer)."""
        global _corrige
        if langue := ecrit.TRADUIRE.match(simple(consigne)):
            consigne = f"traduis en {langue[1]}"
        f = self._ou_ecrire(nom)
        self.d.annoncer("Je lis votre message")
        e, discord = self._message(f, bool(self.jeu)), self._discord(f)
        if not (e or nom or discord) and (autre := next((x for x in self.fenetres() if not x.reduite and self._discord(x)), None)):
            if ailleurs := self._message(autre):  # vous parlez depuis un jeu ou une autre fenêtre : votre message est resté dans Discord
                e, f, discord = ailleurs, self._retenir(autre), True
        if envoye and e and discord:
            raise GesteImpossible("Vous avez un autre message en cours d'écriture dans Discord. Envoyez-le ou effacez-le, et je pourrai corriger celui d'avant.")
        if deja := not e:
            if not discord:
                raise GesteImpossible(f"Je ne vois pas de texte en cours d'écriture dans « {f.titre[:60]} ». Cliquez dans le champ où vous écrivez, puis redemandez-moi.")
            if self.jeu and not envoye:  # vous n'avez pas parlé d'un ancien message : on ne va pas en fouiller un
                raise GesteImpossible("Je ne vois pas de message en cours d'écriture dans Discord. Cliquez dans le champ où vous écrivez, ou dites « corrige mon dernier message » pour celui que vous avez envoyé.")
            self._prendre(f)
            e = self._deja_envoye(f)
        try:
            t = ecrit.lire(e.texte)
            choisi = ecrit.lire(e.choisi).vu.strip()
            a = t.vu.find(choisi) if len(choisi) > 1 and t.vu.count(choisi) == 1 else -1
            a, b = (a, a + len(choisi)) if a >= 0 else (0, len(t.vu))
            if b - a > ecrit.MAX_TEXTE:
                raise GesteImpossible(f"Ce texte est long, {b - a} lettres. Sélectionnez la partie à corriger, puis redemandez-moi.")
            if self.d.correcteur:
                if masquer(t.vu[a:b]) != t.vu[a:b]:
                    raise Refus("Ce texte ressemble à un mot de passe ou à un numéro de carte : je ne l'envoie pas en ligne pour le corriger.")
                self.accorder(f"Envoyer ce message à {self.d.correcteur} pour le corriger : « {t.vu[a:b][:200]} » ?", f"texte envoyé à {self.d.correcteur}", True)
                if not self.jeu or self.parti:
                    self.mains.activer(f)
            self.d.annoncer("Je traduis" if langue else "Je corrige")
            juste = self._correction(t.vu[a:b], consigne)
            self.arret.verifier()
            attendu = t.vu[:a] + juste + t.vu[b:]
            if attendu == t.vu:
                if deja:
                    self._fermer_retouche(f)
                elif envoyer:
                    return self._faire_partir(f, e, attendu, "Pas de faute, et c'est envoyé")
                return f"Je ne vois pas de faute dans « {_court(t.vu[a:b])} »."
            gestes = ecrit.retouches(t, attendu)
            if gestes is None:
                raise GesteImpossible(f"Je n'ose pas toucher au message à cause de ses mentions ou de ses emojis. Voici la version corrigée : « {_court(juste, 400)} ».")
            if self.jeu and not self.parti:  # tout était prêt pendant que vous jouiez : on ne passe sur le message que pour l'écrire
                self._prendre(f)
                e = self._message(f)
                if not e or ecrit.lire(e.texte).vu != t.vu:
                    raise GesteImpossible("Votre message a changé pendant que je le corrigeais. Redemandez-moi.")
            self._devant(f)
            self._retoucher(t, gestes, f, e.champ)
            _corrige = f.poignee, t.vu, attendu
            if not self._relu(attendu):
                raise GesteImpossible("J'ai corrigé votre message, mais en le relisant je ne trouve pas exactement ce que j'attendais. Vérifiez-le avant de l'envoyer.")
            if deja:
                return self._enregistrer(f, juste)
        except (GesteImpossible, Refus):
            if deja and self.mains.devant() and self.mains.devant().poignee == f.poignee:
                self._fermer_retouche(f)
            raise
        fait = f"C'est traduit en {_langue(langue[1])}" if langue else "C'est réécrit" if consigne else "C'est corrigé"
        if envoyer:
            return self._faire_partir(f, e, attendu, f"{fait} et envoyé")
        return f"{fait} : « {_court(juste)} ». Je ne l'ai pas envoyé."

    def _faire_partir(self, f: Fenetre, e: boutons.Ecrit, texte: str, fait: str) -> str:
        """Envoie le message, seulement s'il est exactement celui attendu. Une touche tombée dedans par accident, et il ne part pas."""
        salon = self._salon(e.champ, f)
        self.accorder(f"Envoyer « {_court(texte, 300)} » dans {salon} ?", f"{_court(texte, 200)} dans {salon}", self._libre(e.champ, f) and veut_envoyer(self.d.texte))
        if self.jeu and not self.parti:
            self._prendre(f)
            self._message(f)
        self.mains.activer(f)
        if not self._relu(texte):
            raise GesteImpossible("Le message n'est plus exactement celui que j'attendais : je ne l'ai pas envoyé. Relisez-le.")
        return self._entree(f, texte, f"{fait} dans {salon} : « {_court(texte)} ».")

    def _entree(self, f: Fenetre, texte: str, fait: str) -> str:
        """Appuie sur Entrée, et ne dit « envoyé » que si le message a quitté le champ."""
        self._devant(f)
        self.mains.touches((13,))
        fin = time.monotonic() + 2
        while time.monotonic() < fin:
            if (ici := boutons.ecrit()) and ecrit.lire(ici.texte).vu.strip() != texte.strip():
                return fait
            self.mains.pause(.06)
        raise GesteImpossible("J'ai appuyé sur Entrée, mais le message est toujours là : il n'est peut-être pas parti.")

    def envoyer(self, nom: str = "") -> str:
        """« Envoie-le » : le message que vous avez écrit, tel quel."""
        f = self._ou_ecrire(nom)
        e = self._message(f, bool(self.jeu))
        if not (e or nom or self._discord(f)) and (autre := next((x for x in self.fenetres() if not x.reduite and self._discord(x)), None)):
            e, f = self._message(autre), self._retenir(autre)
        if not e:
            raise GesteImpossible(f"Je ne vois pas de message à envoyer dans « {f.titre[:60]} ».")
        return self._faire_partir(f, e, ecrit.lire(e.texte).vu, "C'est envoyé")

    def _ecrire_en_jeu(self, texte: str, valider: bool, f: Fenetre, siens: bool) -> str:
        """« Écris … dans Discord » pendant que vous jouez : tout est décidé avant de quitter le jeu, puis c'est écrit d'un bloc."""
        boutons.lire([f.poignee], True)
        e = next((e for e in boutons.ecrits(f.poignee) if re.search(r"messag", simple(e.champ.nom)) and not e.champ.secret), None)
        if not e:
            raise GesteImpossible("Je ne trouve pas où écrire dans Discord. Ouvrez-y la bonne conversation, puis redemandez-moi.")
        if (deja := ecrit.lire(e.texte).vu.strip()) and simple(deja) != simple(e.champ.nom):
            raise GesteImpossible(f"Il y a déjà un message en cours dans Discord : « {_court(deja, 80)} ». Dites « envoie-le », ou effacez-le.")
        salon = self._salon(e.champ, f)
        libre = self._libre(e.champ, f) and (siens or not self.d.web)
        if valider:
            self.accorder(f"Écrire puis envoyer « {texte[:200]} » dans {salon} ?", f"{texte} dans {salon}", libre and veut_envoyer(self.d.texte, True))
        elif not siens:
            self.accorder(f"Écrire « {texte[:300]} » dans {salon} ?", f"{texte} dans {salon}", libre)
        self._prendre(f)
        if not boutons.viser(e.champ):
            raise GesteImpossible("Je n'arrive pas à me placer dans le champ de Discord : je n'ai rien écrit.")
        self.mains.pause(.1)
        ici = boutons.ecrit()
        if not ici or ici.champ.secret or ici.champ.nom != e.champ.nom:
            raise GesteImpossible("La conversation a changé dans Discord : je n'ai rien écrit.")
        self._devant(f)
        self.mains.ecrire(texte)
        if not self._relu(texte):
            raise GesteImpossible("Une touche s'est mêlée au message, alors je ne l'ai pas envoyé. Il est resté dans Discord." if valider else "J'ai écrit dans Discord, mais relisez : ce n'est pas exactement ce que je voulais.")
        if not valider:
            return f"J'ai écrit « {_court(texte)} » dans {salon}. Dites « envoie-le » pour qu'il parte."
        return self._entree(f, texte, f"C'est envoyé dans {salon} : « {_court(texte)} ».")

    def _fermer_retouche(self, f: Fenetre) -> None:
        self._devant(f)
        self.mains.touches((27,))

    def _enregistrer(self, f: Fenetre, juste: str) -> str:
        """Ce message est déjà envoyé : la correction se verra. Votre accord d'abord."""
        attendu = _corrige[2]
        self.accorder(f"Votre message est déjà envoyé. Le remplacer par : « {juste[:300]} » ?", f"message corrigé dans {f.titre} : {_court(juste, 200)}", True)
        self.mains.activer(f)
        if not self._relu(attendu):
            raise GesteImpossible("Le message a changé entre-temps : je ne l'enregistre pas.")
        self.mains.touches((13,))
        self.mains.pause(.3)
        return f"C'est corrigé dans Discord : « {_court(juste)} »."

    def remettre(self) -> str:
        """« Remets comme avant » : votre texte revient, si vous n'y avez pas touché depuis."""
        global _corrige
        if not _corrige or not (f := next((x for x in self.fenetres() if x.poignee == _corrige[0]), None)):
            raise GesteImpossible("Je n'ai pas de correction à annuler.")
        e = self._message(self._retenir(f))
        t = ecrit.lire(e.texte) if e else None
        if not t or t.vu.strip() != _corrige[2].strip():
            raise GesteImpossible("Ce message a changé depuis ma correction : je n'y touche pas.")
        gestes = ecrit.retouches(t, _corrige[1])
        if gestes is None:
            raise GesteImpossible(f"Je n'arrive pas à le remettre moi-même. Votre texte était : « {_court(_corrige[1], 400)} ».")
        self._retoucher(t, gestes, f, e.champ)
        avant, _corrige = _corrige[1], None
        return f"J'ai remis votre texte : « {_court(avant)} »." if self._relu(avant) else "J'ai remis votre texte, mais relisez-le : je ne le retrouve pas exactement."

    def lire_message(self, nom: str = "") -> str:
        f = self._ou_ecrire(nom)
        e = self._message(f, bool(self.jeu))
        if not e:
            raise GesteImpossible(f"Je ne vois pas de texte en cours d'écriture dans « {f.titre[:60]} ».")
        return f"Vous avez écrit : « {_court(ecrit.lire(e.texte).vu.strip(), 1500)} »."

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
        self.mains.surveiller()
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
