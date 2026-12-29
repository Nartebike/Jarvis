"""Ce que Jarvis sait de la grammaire, en plus de ce que l'IA a appris.

L'IA corrige ; ce programme passe avant et après elle. Avant : les fautes si sûres qu'elle n'a pas à y réfléchir. Après : les accords qu'elle rate
(« les photos que j'ai prises »), et votre façon d'écrire qu'elle abîme (« j'ai pas », « tp », « bebou »).
"""
from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher
from typing import Callable

from . import dico
from .web import simple

# --- avant l'IA
_VU = r"(?:\w+é|vu|eu|lu|pris|mis|fait|reçu|perdu|vendu|cru|entendu)\b"
_AVANT = ((re.compile(r"\b(?:vous|vs) (?:faite|faîte|faîtes)\b", re.I), "vous faites"),
          (re.compile(r"(?<!\b[çs]a )(?<!\bil )(?<!\bqui )(?<!\bon )(?<!\belle )(?<!\bcela )\b(?:vous|vs) (?:fait|font) (?=(?:quoi|koi|rien|comment)\b)", re.I), "vous faites "),
          (re.compile(r"\bqu['’]?ils? (?:von|vont)\b", re.I), "qu'ils vont"), (re.compile(r"\bj['’]?vai\b", re.I), "j'vais"),
          (re.compile(r"\b(je|tu|il|elle|on) ni (?=\w)", re.I), r"\1 n'y "),
          (re.compile(rf"\b(tu) la (?={_VU})", re.I), r"\1 l'as "),
          (re.compile(rf"\b(il|elle|on) la (?={_VU})", re.I), r"\1 l'a "))


# Les mots qu'on tape le plus, et qu'on tape donc le plus souvent de travers.
_COURANTS = """voici voilà salut bonjour bonsoir merci désolé attends attendez arrive arrivé pourquoi comment combien quand quelqu'un quelque chose toujours jamais encore maintenant
 aujourd'hui demain hier après avant pendant depuis ensuite parce avec sans dans pour mais très trop plus moins beaucoup vraiment peut-être serveur message adresse lien compte
 partie joueur jouer joue mission niveau équipe problème question réponse possible normal gratuit nouveau nouvelle dernier dernière premier première autre autres même tout tous toute
 monde gens amis copain copine frère famille maison travail école téléphone ordinateur casque écran clavier souris micro image vidéo photo musique film voiture argent heure heures minute
 minutes semaine soir matin regarde regardez envoie envoyé écoute viens venez faire fait dire parler parle marche marcher connecter connecte télécharger installer lancer essaye essayer
 changer chercher trouver trouvé oublié acheter acheté perdu gagné fini content contente génial super bizarre tranquille facile difficile rapide important certain""".split()
_ADRESSE = re.compile(r"`[^`\n]+`|\S*(?:[@#/:]|\w\.\w|\d)\S*")
_LETTRES = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")


def _ecart(a: str, b: str) -> int:
    """Combien de fautes de frappe entre deux mots : lettre en trop, oubliée, changée, ou deux lettres inversées."""
    avant2, avant1 = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        ici = [i]
        for j, y in enumerate(b, 1):
            ici.append(min(avant1[j] + 1, ici[-1] + 1, avant1[j - 1] + (x != y)))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                ici[-1] = min(ici[-1], avant2[j - 2] + 1)
        avant2, avant1 = avant1, ici
    return avant1[-1]


def _frappe(mot: str) -> str:
    """« viocei » → « voici », « srevuer » → « serveur ». Dans le doute on ne touche à rien : c'est un surnom, ou l'IA fera mieux avec le reste de la phrase."""
    m = simple(mot)
    if len(m) < 4 or m in GARDER or dico.connu(mot):
        return mot
    nu = lambda x: simple(x).replace("'", "").replace("’", "")
    proches = dico.proposer(mot.lower())
    if any(nu(x) == nu(mot) or nu(x)[:-1] == m for x in proches):
        return mot  # il ne manque qu'une majuscule (« emma »), un accent, une apostrophe (« javais ») ou la dernière lettre (« voulai »)
    juste, ecarts = "", sorted((_ecart(m, nu(x)), x) for x in _COURANTS if abs(len(x) - len(m)) < 3)
    if ecarts and 0 < ecarts[0][0] <= (1 if len(m) < 6 else 2) and (len(ecarts) < 2 or ecarts[1][0] > ecarts[0][0]):
        x, y = Counter(m), Counter(nu(ecarts[0][1]))
        autres = sum(((x - y) + (y - x)).values())  # les lettres vraiment différentes : « clasher » n'est pas « clavier »
        if not autres or len(m) > 5 and (ecarts[0][0] == 1 or autres == 1):
            juste = ecarts[0][1]
    if not juste and proches and proches[0].isalpha() and proches[0].islower():
        if sorted(nu(proches[0])) == sorted(m) and _ecart(m, nu(proches[0])) == 1:  # deux lettres inversées
            juste = proches[0]
    return mot if not juste else juste.capitalize() if mot[:1].isupper() else juste


# La dictée et le clavier du téléphone écrivent « le pied du cerveau » pour « l'IP du serveur ». On ne le change que si la phrase parle bien d'un serveur.
_SERVEUR = re.compile(r"\b(?:serv|serveurs?|(?:de|re)?connect\w*|discord|minecraft|fivem|gta|ip|en ligne|hors ligne|redemar\w*|lags?|heberg\w*|whitelist|mot de passe|mdp|rejoin\w*|crash\w*)\b"
                      r"|\b(?:fait|cree|creer|cre|ouvert|monte|loue|lance|prepare) (?:un|le|notre|mon) (?:nouveau )?cerveau\b|\bcerveaux? (?:que |qu['’ ]?)(?:j['’ ]?ai|on a|t['’ ]?as|tu as|il a|ils ont) (?:fait|cree|ouvert|monte|loue|lance|prepare)")
_TETE = re.compile(r"\b(?:humains?|poisson|organes?|neurones?|chirurg\w*|medecins?|docteur|malade|crane|tete|creus\w*|mal au|animal|animaux|oiseau|mort|fatigue\w*|dormi\w*|reflechi\w*|cervelle)\b")


def _serveur(texte: str, adresse: bool) -> str:
    s = simple(texte)
    if _TETE.search(s) or not (adresse or _SERVEUR.search(s)):
        return texte
    texte = re.sub(r"\bcerveau(x?)\b", lambda m: "serveurs" if m[1] else "serveur", texte)
    return re.sub(r"\ble pied(?= (?:du|de (?:mon|ton|son|notre|votre|leur|ce)) serveur\b)", "l'IP", texte)


def avant(texte: str, adresse: bool = False) -> str:
    """adresse : le message en contient une (serveur, site)."""
    libres = [m.span() for m in _ADRESSE.finditer(texte)]
    nom = lambda m: m[0][:1].isupper() and not re.search(r"(?:^|[.!?\n])\W*$", texte[:m.start()])  # une majuscule au milieu d'une phrase : un nom
    texte = _LETTRES.sub(lambda m: m[0] if nom(m) or any(a < m.end() and m.start() < b for a, b in libres) else _frappe(m[0]), texte)
    texte = _serveur(texte, adresse)
    for motif, juste in _AVANT:
        texte = motif.sub(juste, texte)
    return texte


# --- après l'IA : votre façon d'écrire
GARDER = frozenset("""tp kill kills lag lags afk tt mdr lol ptdr xd svp stp dsl tkt pk pq jsp jpp gg ggwp mp dm rp hrp map maps spawn respawn stuff loot farm farmer nerf buff ban bans
 kick mute ping skin skins build craft raid noob cheat cheater bug bugs patch event events staff admin admins modo modos voc serv down rip wtf omg bg frr frero bro wsh wesh msg tel pv
 reuf reufs meuf meufs keuf keufs bait aim server servers voice friend friends xp lvl pnj npc pvp pve fps ig irl go ez op meta clutch rush crew drop run nan ben ouais ouep chelou relou ouf cimer askip oklm""".split())
_NE = re.compile(r"^n['’](?=\w)", re.I)
_MOT = re.compile(r"\s+|\w+(?:['’-]\w+)*['’]?|[^\w\s]")


def _sans_ne(vous: str, ia: str) -> str:
    """« J'ai pas vu » reste « j'ai pas vu » : le « ne » que l'IA ajoute s'en va."""
    b = re.findall(r"\s+|\S+", ia)
    places = [i for i, x in enumerate(b) if not x.isspace()]
    a = [simple(x) for x in vous.split()]
    for genre, i, j, k, l in SequenceMatcher(None, a, [simple(b[p]) for p in places], autojunk=False).get_opcodes():
        if genre not in ("insert", "replace") or any(x[:1] == "n" for x in a[i:j]):
            continue
        for p in places[k:l]:
            if simple(b[p]) == "ne":
                b[p:p + 2] = ["", ""] if p + 1 < len(b) else [""]
            else:
                b[p] = _NE.sub("", b[p])
    return re.sub(r"\b([Jj])e (?=[aeiouyéèêàâîôûh])", r"\1'", "".join(b))


def _a_vous(vous: str, ia: str) -> bool:
    """Ce mot est-il à vous (mot de jeu, abréviation, surnom) plutôt qu'une faute ? Son pluriel est permis."""
    if vous.lower() in GARDER:
        return simple(ia) != simple(vous) + "s"
    return vous != ia and vous.isalpha() and len(vous) > 3 and not dico.connu(vous) and not dico.connu(re.split("['’-]", ia)[-1])


def _garder(vous: str, ia: str) -> str:
    a, b, s = _MOT.findall(vous), _MOT.findall(ia), []
    minuscules = vous.lstrip()[:1].islower()
    for genre, i, j, k, l in SequenceMatcher(None, [simple(x) for x in a], [simple(x) for x in b], autojunk=False).get_opcodes():
        x, y = a[i:j], b[k:l]
        if genre == "equal" or genre == "replace" and len(x) == len(y):
            y = [u if u.strip() and _a_vous(u, m) else m[:1].lower() + m[1:] if minuscules and genre == "equal" and u[:1].islower() and m[:1].isupper() else m for u, m in zip(x, y)]
        elif genre != "insert" and {u.lower() for u in x} & GARDER - {m.lower() for m in y}:
            y = x
        s += y
    return "".join(s)


# --- après l'IA : les accords
_SE = r"\b((?:s['’](?:est|était|étaient|sera)|se (?:sont|seront|seraient)|me suis|t['’]es|nous sommes|vous êtes)(?: (?:pas|jamais|bien|encore|même|déjà|enfin))? )"
_REGLES = ((re.compile(_SE + r"(rendu)(?:e|s|es) (?=compte\b)", re.I), r"\1\2 "),
           (re.compile(_SE + r"(parlé|téléphoné|menti|souri|succédé|ressemblé|plu|nui)(?:e|s|es)\b", re.I), r"\1\2"),
           (re.compile(_SE + r"(acheté|offert|commandé|payé|cassé|coupé|brossé|lavé|teint|préparé)(?:e|s|es) (?=(?:un|une|des|les) )", re.I), r"\1\2 "),
           (re.compile(r"\b(c['’](?:est|était) moi qui )(?:a|as)\b", re.I), r"\1ai"), (re.compile(r"\b(c['’](?:est|était) moi qui )est\b", re.I), r"\1suis"),
           (re.compile(r"\b(c['’](?:est|était) toi qui )a\b", re.I), r"\1as"), (re.compile(r"\b(c['’](?:est|était) toi qui )est\b", re.I), r"\1es"),
           (re.compile(r"\bquoiqu(['’])(il arrive|il en soit)\b", re.I), r"quoi qu\1\2"),
           (re.compile(r"\bquoique ((?:tu|je|vous|nous) (?:fass|dis)\w+)", re.I), r"quoi que \1"))
_CE_SONT = re.compile(r"\b([Cc])e sont (?!eux|elles)")
_AUX = r"(?:ai|as|a|avons|avez|ont|avais|avait|avions|aviez|avaient|aurai|auras|aura|aurais|aurait|aurions|auriez|auraient)"
_PLURIEL = "les des ces mes tes ses nos vos leurs quelques deux trois".split()
# « les photos que j'ai prises » : un nom, « que », le sujet, avoir, le participe. Ni « que j'ai fait réparer », ni « que j'ai pris un café ».
_COD = re.compile(rf"\b({'|'.join(_PLURIEL)}|la|une|cette|ma|ta|sa|notre|votre|leur|le|un|ce|mon|ton|son) ((?:[\w-]+ ){{1,3}}?)(?:que |qu['’])(?:(?:[\w'’-]+[ '’]){{0,4}}?|j['’]|t['’]|on ){_AUX} "
                  r"(?:(?:pas|jamais|déjà|toujours|tous|bien|trop) )?(\w*(?:é|i|u|û|it|ert|aint|eint|oint)(?:e|s|es)?)\b"
                  r"(?! (?:un|une|des|du|le|la|les|mon|ma|mes|ce|cette|ces|que|qu)\b)(?! (?!hier\b|encore\b|entre\b|contre\b|super\b)[\w'’]*(?:er|ir|re)\b)", re.I)
_JAMAIS = frozenset("été pu dû voulu cru duré coûté pesé marché couru dormi valu fallu plu parlé répondu téléphoné menti souri réussi rêvé pensé dit joué".split())
# « j'ai dit à mes potes que j'ai mangé », « la première fois que » : ici « que » ne remplace pas le nom
_DIRE = re.compile(r"\b(?:di[srt]\w*|racont|expliqu|promi|prévenu|prévien|montr|répond|jur|écri[st]? à|rappel|annonc|sû?r\b|content|cro[iy]|pens|vu que|sa[iv]|croire|parce|depuis|pendant|tellement|si |plus|moins|aussi|autant|avant|après|dès|alors|façon)\w*", re.I)
_SANS_NOM = frozenset("fois jours heures minutes jour an ans temps semaine fait moment soir preuve idée impression peur chance nouvelle info honte sensation certitude honneur heure mois année années manière".split())
_ONT = re.compile(r"\b(ont \w+é)e?s\b(?! par\b)", re.I)
_COD_AVANT = re.compile(r"\b(?:(?:les|nous|vous) |(?:combien|quel(?:le)?s) .*|(?:que |qu['’])(?!(?:[\w-]+[ '’])*(?:ai|as|a|avons|avez|ont|avai\w+) )(?:[\w-]+[ '’]){0,4})$", re.I)  # « les filles que mes potes ont croisées »


def _base(p: str) -> str:
    """prises → pris, faites → fait, vendus → vendu."""
    q = re.sub(r"(?:es|e)$", "", p, flags=re.I) if re.search(r"(?:é|i|u|t|s)es?$", p, re.I) else p
    return q if re.search(r"(?:pris|mis|quis|sis|clus)$", q, re.I) else re.sub(r"s$", "", q, flags=re.I)


def accorder(texte: str, genre: Callable[[str], str]) -> str:
    """Accorde le participe avec le nom d'avant. genre(nom) rend « m », « f », ou rien quand on ne sait pas : alors on n'y touche pas."""
    def un(m: re.Match) -> str:
        nom, p = m[2].split()[0].lower(), _base(m[3])
        if p.lower() in _JAMAIS or nom in _SANS_NOM or _DIRE.search(texte[max(0, m.start() - 30):m.start()]) or _DIRE.search(m[2]) or (g := genre(nom)) not in ("m", "f"):
            return m[0]
        fin = p + ("e" if g == "f" else "") + ("s" if m[1].lower() in _PLURIEL and (g == "f" or p[-1] != "s") else "")
        return m[0][:len(m[0]) - len(m[3])] + fin
    return _COD.sub(un, texte)


def apres(vous: str, ia: str) -> str:
    """Le texte de l'IA, sans ce qu'elle a changé de votre style, et avec les accords qu'elle rate."""
    if not vous.strip() or not ia.strip():
        return ia
    s = _garder(vous, _sans_ne(vous, ia))
    if "sont" not in vous.lower():
        s = _CE_SONT.sub(r"\1'est ", s)
    for motif, juste in _REGLES:
        s = motif.sub(juste, s)
    return _ONT.sub(lambda m: m[0] if _COD_AVANT.search(s[max(0, m.start() - 60):m.start()]) else m[1], s)
