"""Corriger un message sans l'abîmer : on compare le texte et sa correction, et on ne touche qu'aux mots qui changent.

L'IA propose, ce programme vérifie : les mentions, les liens, les emojis et les nombres ne bougent pas, et une « correction » qui répond au message, le résume ou le réécrit est refusée.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from . import grammaire
from .web import simple

OBJET = "\ufffc"  # un emoji, une image ou une mention : Windows ne donne qu'une marque à sa place
_BORD = re.compile("\n\ufffc(?:\n\ufeff\n?)?|\n\ufeff\n?|[\ufeff\u200b]")  # ce que Windows ajoute autour des mentions et des emojis
_MOTS = re.compile(r"\s+|[^\W_]+(?:['’-][^\W_]+)*['’]?|[\W_]")
_LIEN = re.compile(r"https?://\S+|www\.\S+|\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b|\b(?:[\w-]+\.)+(?:com|fr|net|org|gg|io|eu|tv|app|dev|xyz|info)\b(?::\d+)?(?:/\S*)?|\b[\w-]+(?:\.[\w-]+)+:\d{2,5}\b|[\w.+-]+@[\w-]+\.\w+|[@#][\w.-]+|<[@#:][^>\s]*>|:[\w+-]{2,}:|```.*?```|`[^`\n]+`|\|\||\*\*|__|~~", re.S)
_NOMBRE = re.compile(r"\d+")
# « Corrige cette phrase : ils ont manger » : le texte est dans la demande. Mais pas « corrige mon message : il y a plein de fautes ».
DONNE = re.compile(r"^(?!.*\b(?:code|programme|script|logiciel|photos?|image|projet|discord)\b[^:«\"]*[:«\"])\W*(?:jarvis\W+)?(?:(?:est-ce que )?tu peux (?:me )?|peux[- ]tu (?:me )?)?(?:corrig|rectifi)\w*\b"
                   r"[^:«\"]{0,45}[:«\"]\s*(?!(?:il )?y a\b|il y en a|j['’]ai (?:fait|mis)|plein de|rends|sois|mets)(?P<texte>\S(?s:.){7,}?)\s*[»\"]?\s*$", re.I)
MAX_TEXTE = 4000
LANGUES = "anglais|espagnol|allemand|italien|portugais|arabe|turc|russe|ukrainien|polonais|roumain|neerlandais|suedois|grec|chinois|japonais|coreen|francais"
EN_LANGUE = re.compile(rf"\ben (?:{LANGUES})\b")
TRADUIRE = re.compile(rf"^(?:(?:re)?tradui\w*|mets?|passe)?(?:[- ](?:le|la|moi|mon message|le message))?\s*en ({LANGUES})$")  # la consigne ne demande que cela

# Des fautes si sûres que le programme les corrige avant l'IA, qui s'y trompe.
_PARTICIPE = r"\w+(?:é|ée|és|ées|er|i|is|it|ie|u|us|ue|ues|ut)\b"
_SURES = ((re.compile(rf"(?<!\bils )(?<!\belles )\bont [aà] (?={_PARTICIPE})", re.I), "on a "),
          (re.compile(r"\b(?:sais|ses|ces|sait|s['’]est) pas (?=(?:grave|vrai|faux|mal|possible|moi|toi|lui|elle|nous|eux|bon|bien|normal|cool|dr[oô]le|juste|s[ûu]r|fini|la peine|trop|tr[èe]s|si|un|une)\b)", re.I), "c'est pas "),
          (re.compile(r"\bsi j['’]?(?:aurais|aurai)\b", re.I), "si j'avais"))
_ELISION = re.compile(r"\b([JjTtMmSsLlDdNn]|[Qq]u)e (?=[aeiouyéèêàâîôû])", re.I)


@dataclass(frozen=True)
class Texte:
    """Le texte tel que vous le voyez, et où chaque lettre se trouve dans ce que Windows décrit."""
    vu: str
    brut: str
    places: tuple[int, ...]
    fixes: tuple[tuple[int, int], ...]  # à ne jamais toucher : mentions, liens, emojis

    def fragment(self, a: int, b: int) -> tuple[str, int] | None:
        """Les mêmes lettres dans le texte de Windows, et combien de fois elles apparaissent avant."""
        if a >= b or self.places[b - 1] - self.places[a] != b - 1 - a:
            return None  # une marque est au milieu
        mots, debut, rang, p = self.vu[a:b], self.places[a], 0, 0
        while 0 <= (p := self.brut.find(mots, p)) < debut:
            rang, p = rang + 1, p + len(mots)
        return (mots, rang) if p == debut else None  # il chevauche un morceau identique : on ne saurait pas lequel viser


def lire(brut: str) -> Texte:
    vu, places, fixes, i = [], [], [], 0
    brut = brut.replace("\r\n", "\n").replace("\r", "\n")
    for m in [*_BORD.finditer(brut), None]:
        fin = m.start() if m else len(brut)
        vu += brut[i:fin]
        places += range(i, fin)
        if m:
            if OBJET in m[0]:
                fixes.append((len(vu), len(vu) + 1))
                vu.append(OBJET)
                places.append(m.start() + m[0].index(OBJET))
            elif "\ufeff" in m[0] and (a := max((k for k in range(len(vu)) if vu[k] in "@#"), default=-1)) >= 0 and "\n" not in vu[a:]:
                fixes.append((a, len(vu)))  # « @Jean Dupont » : un nom entier, même avec un espace
            i = m.end()
    t = "".join(vu)
    fixes += [m.span() for m in _LIEN.finditer(t)] + [(k, k + 1) for k, c in enumerate(t) if c == OBJET or ord(c) > 0x2600 and not c.isalpha()]
    return Texte(t, brut, tuple(places), tuple(sorted(set(fixes))))


def _bords(texte: str) -> tuple[str, str, str]:
    """Les adresses collées au début ou à la fin du message, et le message entre les deux : à côté d'une adresse, l'IA laisse passer des fautes."""
    a, b = 0, len(texte)
    liens = [m.span() for m in _LIEN.finditer(texte) if m[0][0].isalnum()]
    for x, y in liens:
        if not texte[a:x].strip(" \n:-"):
            a = y
    for x, y in reversed(liens):
        if x >= a and not texte[y:b].strip(" \n"):
            b = x
    return (texte[:a], texte[a:b], texte[b:]) if texte[a:b].strip() else ("", texte, "")


def preparer(texte: str) -> str:
    tete, texte, queue = _bords(texte)
    texte, adresse = texte.strip(), bool(re.search(r"\w\.\w.*:\d{2,5}\b", tete + queue))
    for motif, juste in _SURES:
        texte = motif.sub(lambda m: juste.capitalize() if m[0][0].isupper() else juste, texte)
    return grammaire.avant(texte, adresse)


_ABREGES = {"msg": "message", "stp": "s'il te plaît", "svp": "s'il vous plaît", "tkt": "t'inquiète", "bcp": "beaucoup", "pcq": "parce que", "rdv": "rendez-vous", "mtn": "maintenant", "jsp": "je sais pas", "qqn": "quelqu'un",
            "dsl": "désolé", "tlm": "tout le monde", "pk": "pourquoi", "tjr": "toujours", "tjrs": "toujours", "vrmt": "vraiment", "ajd": "aujourd'hui", "auj": "aujourd'hui"}
_ABREGE = re.compile(r"(?<![\w@#:/.-])(" + "|".join(_ABREGES) + r")(?![\w:/-]|\.\w)", re.I)


def finir(texte: str, avant: str) -> str:
    """Garde vos apostrophes, vos espaces et vos adresses : seuls les mots changent."""
    tete, avant, queue = _bords(avant)
    vos_mots = set(re.findall(r"\w+", avant.lower()))
    texte = _ABREGE.sub(lambda m: m[0] if m[0].lower() in vos_mots else _ABREGES[m[0].lower()], texte)  # l'IA a écrit « msg » pour « mesage » : ce raccourci n'était pas de vous
    texte = _ELISION.sub(r"\1'", grammaire.apres(avant, texte.replace("\r\n", "\n")))
    if "’" not in avant:
        texte = texte.replace("’", "'")
    elif "'" not in avant:
        texte = texte.replace("'", "’")
    if "\xa0" not in avant and "\u202f" not in avant:
        texte = texte.replace("\xa0", " ").replace("\u202f", " ")
    net, votre = texte.strip(), avant.strip()
    if net[-1:] in ".!" and votre[-1:].isalnum():  # un point ou une majuscule que vous n'aviez pas mis, dans une discussion : c'est votre style, pas une faute
        net = net.rstrip(" .!")
    if net[:1].isupper() and votre[:1].islower() and net[1:2].islower() | (net[1:2] in "'’ "):
        net = net[:1].lower() + net[1:]
    return tete + avant[:len(avant) - len(avant.lstrip())] + net + avant[len(avant.rstrip()):] + queue


def replacer(texte: str, avant: str, traduit: bool = False) -> str:
    """Le message traduit ou reformulé, avec vos adresses et vos espaces autour. traduit : il garde aussi votre façon d'écrire, sans majuscule ni point."""
    tete, avant, queue = _bords(avant)
    net, votre = texte.strip(), avant.strip()
    if traduit and net[-1:] == "." and votre[-1:] != "." and net[-2:] != "..":
        net = net[:-1]
    if traduit and votre[:1].islower() and net[:1].isupper() and net[1:2].islower():
        net = net[:1].lower() + net[1:]
    return tete + avant[:len(avant) - len(avant.lstrip())] + net + avant[len(avant.rstrip()):] + queue


# Les raccourcis des messages : l'IA les laisse tels quels quand elle traduit. Seulement pour traduire, jamais pour corriger : c'est votre style.
_SMS = {"tkt": "t'inquiète pas", "tqt": "t'inquiète pas", "jpp": "j'en peux plus", "mdr": "lol", "ptdr": "lol", "mdrr": "lol", "xptdr": "lol", "stp": "s'il te plaît", "svp": "s'il vous plaît", "slt": "salut", "cc": "coucou", "bjr": "bonjour",
        "bsr": "bonsoir", "pk": "pourquoi", "pq": "pourquoi", "pcq": "parce que", "psk": "parce que", "pck": "parce que", "qqn": "quelqu'un", "qqun": "quelqu'un", "qqch": "quelque chose", "rdv": "rendez-vous", "dsl": "désolé",
        "tlm": "tout le monde", "ajd": "aujourd'hui", "auj": "aujourd'hui", "mtn": "maintenant", "mnt": "maintenant", "bcp": "beaucoup", "jsp": "je sais pas", "jss": "je suis", "jsuis": "je suis", "chui": "je suis", "chuis": "je suis",
        "askip": "à ce qu'il paraît", "oklm": "tranquille", "osef": "on s'en fiche", "wsh": "salut", "wesh": "salut", "tfk": "tu fais quoi", "vrmt": "vraiment", "tjr": "toujours", "tjrs": "toujours", "jms": "jamais", "tt": "tout", "ds": "dans",
        "ptn": "la vache", "dcp": "du coup", "jvais": "je vais", "jvai": "je vais", "jveux": "je veux", "jtm": "je t'aime", "dac": "d'accord", "dacc": "d'accord", "dodo": "dormir", "frérot": "mon pote", "reuf": "mon pote", "gros": "mon pote"}
_UN_SMS = re.compile(r"(?<![\w@#:/.-])(" + "|".join(_SMS) + r")(?![\w:/-]|\.\w)", re.I)


def sans_sms(texte: str) -> str:
    return _UN_SMS.sub(lambda m: m[0] if m[0].lower() == "gros" and not re.match(r"\s*(?:[,.!?]|$)", texte[m.end():]) else _SMS[m[0].lower()], texte)


def _reperes(t: str, nombres: bool = True) -> list[str]:
    return [m[0].rstrip(".,!?") for m in _LIEN.finditer(t)] + sorted(c for c in t if c == OBJET or ord(c) > 0x2600 and not c.isalpha() and not 0x3000 <= ord(c) < 0x3040 and not 0xFF00 <= ord(c) < 0xFFF0) + (_NOMBRE.findall(t) if nombres else [])


def _memes_nombres(avant: str, apres: str) -> bool:
    """« 18h » peut devenir « 6 pm » ou « 18:00 », et « 2 joueurs » « two players ». Mais aucun autre nombre ne change, n'apparaît ni ne disparaît."""
    a, b = ([int(n) for n in _NOMBRE.findall(re.sub(r"(?<=\d)[,. \u202f\xa0](?=\d{3}(?!\d))", "", t))] for t in (avant, apres))  # 25 000 ou 25,000 : 25000
    heures = {int(h) for h in re.findall(r"\b(\d{1,2}) ?(?:h\b|h\d|heures?|:\d\d)", avant)}
    for n in a:
        soir = n - 12 if n > 12 else 12 if n == 0 else n
        if n in b:
            b.remove(n)
        elif n in heures and soir in b:
            b.remove(soir)
        elif n > 12:
            return False
    return all(n == 0 and heures for n in b)


def fidele(avant: str, apres: str, libre: bool = False) -> bool:
    """Est-ce bien le même message, corrigé ? libre : vous avez demandé de le reformuler ou de le traduire."""
    if not apres.strip() or _reperes(avant, not libre) != _reperes(apres, not libre) or libre and not _memes_nombres(avant, apres) or avant.count("\n") != apres.count("\n"):
        return False
    if libre:
        return len(apres) < 40 + 3 * len(avant)
    a, b = simple(avant).split(), simple(apres).split()
    return abs(len(a) - len(b)) <= 2 + len(a) // 4 and SequenceMatcher(None, "".join(a), "".join(b), autojunk=False).ratio() >= (.6 if len(a) > 3 else .45)


def retouches(t: Texte, apres: str) -> list[tuple[int, int, str]] | None:
    """Ce qu'il faut remplacer : (début, fin, nouveau texte), de la fin vers le début. None si on ne peut pas le faire sans toucher à une mention, un lien ou un emoji."""
    avant = t.vu
    a, b = [m[0] for m in _MOTS.finditer(avant)], [m[0] for m in _MOTS.finditer(apres)]
    debut = [0]
    for m in a:
        debut.append(debut[-1] + len(m))
    groupes: list[list[int]] = []
    for genre, i, j, k, l in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if genre == "equal":
            continue
        if groupes and "".join(a[groupes[-1][1]:i]).isspace() and "\n" not in "".join(a[groupes[-1][1]:i]):  # deux mots voisins : un seul geste
            groupes[-1][1], groupes[-1][3] = j, l
        else:
            groupes.append([i, j, k, l])
    fixe = lambda x, y: any(p < y and x < q for p, q in t.fixes)
    res = []
    for i, j, k, l in groupes:
        while not "".join(a[i:j]).strip() or not "".join(b[k:l]).strip():  # il faut toujours un mot à remplacer, et un mot à écrire
            if i > 0 and "\n" not in a[i - 1] and not fixe(debut[i - 1], debut[i]):
                i, k = i - 1, k - 1
            elif j < len(a) and "\n" not in a[j] and not fixe(debut[j], debut[j + 1]):
                j, l = j + 1, l + 1
            else:
                return None
        x, y, neuf = debut[i], debut[j], "".join(b[k:l])
        if fixe(x, y) or "\n" in avant[x:y] or "\n" in neuf:
            return None
        if res and res[-1][1] > x:  # l'élargissement a rejoint le groupe précédent
            return None
        res.append((x, y, neuf))
    return res[::-1]


def appliquer(avant: str, gestes: list[tuple[int, int, str]]) -> str:
    for x, y, neuf in gestes:
        avant = avant[:x] + neuf + avant[y:]
    return avant
