"""Vos ordres simples, compris sans l'IA : « clique », « va sur l'écran de droite », « ferme cette fenêtre »… Le geste part aussitôt.

Tout ce qui n'est pas exactement une de ces phrases continue vers l'IA, comme avant.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Callable

from .ecrit import LANGUES
from .web import simple

Ordre = tuple[str, dict]
_POLI = re.compile(r"^(?:(?:ok|bon|alors|dis(?!-| (?:a|au|aux|leur|lui|que|qu'|en|sur|dans)\b)|he|hey|jarvis|maintenant|et|puis|ensuite)\b[\s,.!]*)*(?:(?:est-ce que )?(?:tu peux|peux[- ]tu|pourrais[- ]tu|tu pourrais|je veux que tu|je voudrais que tu|il faut que tu)\s+)?")
_FIN = re.compile(r"[\s,]*(?:s'il te plait|s'il vous plait|stp|merci|jarvis|maintenant)?[\s.!?…]*$")
_E = r"(?:l'|le |la |mon |ton |cet |un )?(?:(?:ecran|moniteur)(?: numero)?(?: de| du| d'en)?(?: la| l')? ?(?P<e1>droite?|gauche|principal|secondaire|haut|bas|un|deux|trois|1|2|3)|(?P<e2>premier|deuxieme|second|troisieme|autre|2e|2eme) (?:ecran|moniteur))"
_CETTE = r"(?:cette fenetre|la fenetre(?: active| ouverte)?|ma fenetre|ca|cette page|cette application|ce logiciel)"
_PAS_FENETRE = re.compile(r"\b(projets?|conversation|micro|atelier|jarvis|ecran|tache|rappel|souvenir|porte|session|pc|ordinateur)\b")
_MESSAGE = r"(?:(?:mon|ce|le|cette|ma|la|mes) (?:dernier |derniere )?(?:message|texte|phrase|commentaire|mail|reponse)(?: (?:que j'ai )?(?:deja )?envoye)?|ce que (?:j'ai (?:deja )?(?:ecrit|tape|marque|envoye)|je (?:viens d'(?:ecrire|envoyer)|suis en train d'ecrire)))"
_VERBES = r"(?:cliqu|appui|valid|ouvr|ferm|va|vas|descen|defil|remont|tap|ecri|envoi|lanc|cherch|copi|coll|selection|suppr|effac|fais|fait|mets|enregistr|sauvegard|ajout|deplac|arret|demarr|quitt|envoy)"
_RACCOURCIS = ((r"(?:fai[st] )?(?:un )?copie[rz]?(?:[- ](?:le|la|ca|ceci))?|copie[rz]? la selection", "ctrl+c"), (r"colle[rz]?(?:[- ](?:le|la|ca|ici))?", "ctrl+v"), (r"selectionne[rz]? tout", "ctrl+a"),
               (r"(?:actualise|rafraichi[st]?|recharge)[rz]?(?: la| cette)? page", "f5"), (r"(?:reviens? a la |retourne a la |va a la )?page precedente", "alt+gauche"), (r"(?:ouvre[rz]? )?(?:un )?nouvel onglet", "ctrl+t"),
               (r"ferme[rz]? (?:cet |l'|mon )onglet", "ctrl+w"), (r"onglet suivant", "ctrl+tab"), (r"valide[rz]?|fai[st] entree", "entrée"))


_DE_NOUVEAU = r"(?: (?:encore(?: une fois)?|a nouveau|de nouveau|directement|vite|tout de suite))*"


def _message(s: str, ouvertes: Callable[[str], bool]) -> Ordre | None:
    """Les autres façons de le dire, tapées vite : « re corrige », « corrige directement le message que j ai écrit dans discord », « envoie-le »."""
    s = re.sub(r"\b([jlcdsmtn]|qu) (?=[aeiouyh])", r"\1'", s)
    sur = r"(?: (?:sur|dans) (?:le |la |l'|mon )?(?:message |champ |chat )?(?P<d>\S+(?: \S+)?))?"
    if m := re.fullmatch(r"(?:re[- ]?corrige[rz]?|corrige[rz]? (?:encore(?: une fois)?|a nouveau|de nouveau))(?: (?:" + _MESSAGE + r"|tout))?" + _DE_NOUVEAU + sur, s):
        action = "corriger"
    elif m := re.fullmatch(r"corrige[rz]?(?:[- ]moi)?" + _DE_NOUVEAU + r" (?:" + _MESSAGE + r"(?: que j'ai (?:ecrit|tape|mis|marque)[re]?| que je (?:viens d'ecrire|suis en train d'ecrire))?|ce que j'ai (?:modifie|change|rajoute|ajoute|mis|note)[re]?)" + _DE_NOUVEAU + sur, s):
        action = "corriger"
    elif m := re.fullmatch(r"(?:envoie[sz]?|envoyer|envoyez|envoi|poste)(?:(?:[- ](?:le|la|ca))|(?: (?:mon|le|ce) (?:message|texte)))" + _DE_NOUVEAU + sur, s):
        action = "envoyer"
    else:
        return None
    if m["d"] and not ouvertes(m["d"]):
        return None
    envoye = action == "corriger" and bool(re.search(r"\bdernier message\b|\b(?:deja|ai) (?:deja )?envoye|message envoye", s))
    return "corriger_message", {"action": action, **({"fenetre": m["d"]} if m["d"] else {}), **({"envoye": True} if envoye else {})}


_OU = r"(?: (?:sur|dans) (?:le |la |l'|mon )?(?:message |champ |chat )?(?P<{}>(?!en )\S+))?"


def _traduction(s: str, ouvertes: Callable[[str], bool]) -> Ordre | None:
    """« Traduis mon message en anglais », « traduis-le en espagnol dans Discord », « mets mon message en anglais ». Sans langue : en anglais."""
    s = re.sub(r"\b([jlcdsmtn]|qu) (?=[aeiouyh])", r"\1'", s)
    m = re.fullmatch(r"(?:(?P<v>(?:re)?tradui(?:s|t|re|sez))|mets?|mettre|passe[rz]?|(?:re)?ecri[st])(?:[- ]moi)?(?:(?P<p>[- ](?:le|la|ca|tout))| (?P<x>" + _MESSAGE + r"))?" + _DE_NOUVEAU + _OU.format("d1")
                     + r"(?: en (?P<l>" + LANGUES + r"))?(?: (?P<y>" + _MESSAGE + r"))?" + _DE_NOUVEAU + _OU.format("d2"), s)
    if not m:
        return None
    message, ou = m["x"] or m["y"] or "", m["d1"] or m["d2"] or ""
    votre = bool(re.search(r"\b(?:mon|ma|mes|j'ai|je)\b", message))
    if ou and not ouvertes(ou) or not (m["v"] or message) or not (m["l"] or votre) or m["l"] == "francais" and not votre:
        return None  # « traduis ce message en français » : c'est sûrement celui de quelqu'un d'autre, l'IA doit regarder l'écran
    envoye = bool(re.search(r"\bdernier message\b|\b(?:deja|ai) (?:deja )?envoye|message envoye", message))
    return "corriger_message", {"action": "reformuler", "consigne": f"traduis en {m['l'] or 'anglais'}", **({"fenetre": ou} if ou else {}), **({"envoye": True} if envoye else {})}


_PAS_TRADUIRE = re.compile(r"\b(?:parl\w+|nul\w*|forts?|bon\w*|mauvais\w*|cours|notes?|controles?|devoirs?|profs?|films?|series?|videos?|serveurs?|versions?|jeux?|jou\w+|est|sont|suis|es|c'est|ecrit\w*|chant\w+|niveau|traduit\w*|mots?|phrases?|textes?|messages?|dire|dit|comprend\w*|mieux|bien|pas|sous-titr\w+)$")


def _dictee(x: str, ouvertes: Callable[[str], bool]) -> tuple[str, str, str]:
    """Vos mots, le logiciel et la langue : « en anglais dans Discord salut les gars », « salut les gars en anglais dans Discord »."""
    ou = langue = ""
    if c := re.search(r" (?:dans|sur) (?:le |la |l'|mon )?(?P<c>\S+(?: \S+)?)$", simple(x)):
        if ouvertes(x[c.start("c"):]):
            x, ou = x[:c.start()], x[c.start("c"):]
    for _ in range(2):
        s = simple(x)
        if not langue and (m := re.match(rf"en (?P<l>{LANGUES})\b\s*[:,]?\s*", s)):
            langue = m["l"]
        elif not ou and (m := re.match(r"(?:dans|sur) (?:le |la |l'|mon )?(?P<c>[^\s:,]+)\s*[:,]?\s+", s)) and ouvertes(x[m.start("c"):m.end("c")]):
            ou = x[m.start("c"):m.end("c")]
        else:
            break
        x = x[m.end():]
    if not langue and (m := re.search(rf"\s+en (?P<l>{LANGUES})$", simple(x))) and not _PAS_TRADUIRE.search(simple(x)[:m.start()]):
        x, langue = x[:m.start()], m["l"]
    return x.strip(' «»"'), ou, langue


_GENS = r"(?:(?:tout |tous |toute |toutes )?(?:le |la |les |mes |l')?(?:monde|potes?|amis?|copains?|copines?|gars|autres|groupe|equipe|team|joueurs|mecs|bande)|tous|toutes)"
_DIRE = re.compile(r"(?P<v>di[st]|dites|dire|repond[sz]?|repondre|annonce[rz]?|previen[st]|prevenir|envoie[sz]?|envoyer|ecri[st]|ecrire|ecrivez|marque[rz]?)(?P<q>[- ](?:leur|lui|les)| (?:a|au|aux) " + _GENS + r"| (?:a|au|aux) (?P<nom>@?[\w-]+))?"
                   r"(?P<m>(?: en (?:" + LANGUES + r")| (?:sur|dans) (?:le |la |l'|mon )?[^\s:,]+){0,2})(?: ?(?P<deux>:) ?| que | qu'| (?=(?:bonjour|bonsoir|salut|coucou|merci|bonne|bon|gg|ok|oui|non|desolee?|bravo|bien joue)\b))")
_PAS_TEL_QUEL = re.compile(r"\b(?:il|elle|ils|elles|on|tu|te|toi|lui|leurs?|son|sa|ses|eux|ton|ta|tes|vous|votre|vos)\b|\b(?:je|nous) (?:ne |n')?(?:l'|les? |la |t')|\bt'")


def _dire_a(x: str, ouvertes: Callable[[str], bool]) -> Ordre | None:
    """« Dis-leur en anglais sur Discord que j'arrive », « réponds à mes potes que je suis là à 21 h » : vos mots partent tels quels.
    S'il faut les tourner autrement (« dis-lui qu'il est en retard »), c'est pour l'IA."""
    s = simple(x)
    if not (m := _DIRE.match(s)):
        return None
    envoie = re.search(r",? (?:et |puis )(?:envoie|poste)(?:[- ]?l[ea])?$", s)
    milieu, mots = x[m.start("m"):m.end("m")].strip(), x[m.end():envoie.start() if envoie else len(x)]
    c, l = re.search(r"\b(?:sur|dans) (?:le |la |l'|mon )?(?P<c>[^\s:,]+)", simple(milieu)), re.search(rf"\ben ({LANGUES})\b", simple(milieu))
    ou1, langue1 = milieu[c.start("c"):c.end("c")] if c else "", l[1] if l else ""
    mots, ou, langue = _dictee(mots, ouvertes)
    ou, langue = ou1 or ou, langue1 or langue
    if not ou and (m["nom"] or not m["q"]) or not ouvertes(ou or "Discord"):
        return None  # à qui, et où ? l'IA demandera
    dit = simple(mots)
    if len(dit) < 2 or not m["deux"] and (_PAS_TEL_QUEL.search(dit) and not re.match(r"on\b", dit) or re.match(r"(?:de|d'|si|s'|ce que)\b", dit)) or re.search(r"\b(?:et|puis|ensuite) (?:" + _VERBES + ")", dit):
        return None
    ecrit = m["v"][:4] in ("ecri", "marq")
    return "utiliser_clavier", {"texte": mots, "fenetre": ou or "Discord", **({"langue": langue} if langue else {}), **({"valider": True} if envoie or not ecrit or m["q"] else {})}


def _ecran(m: re.Match) -> str:
    return m["e1"] or m["e2"] or ""


def _un(brut: str, ouvertes: Callable[[str], bool]) -> Ordre | None:
    ordre, fin = _comprendre(brut, ouvertes), re.search(r"\s*\?+\s*$", brut)
    if ordre and fin and ordre[1].get("texte") and not re.search(r"\b(?:peux|pourrais)\b", simple(brut)[:40]):  # « dis-leur : on joue ? » : c'est votre question à eux
        ordre[1]["texte"] += fin[0].rstrip()
    return ordre


def _comprendre(brut: str, ouvertes: Callable[[str], bool]) -> Ordre | None:
    s = simple(brut)
    debut, fin = _POLI.match(s).end(), _FIN.search(s).start()
    brut, s = brut[debut:fin], s[debut:fin]
    est = lambda motif: re.fullmatch(motif, s)
    if not s:
        return None
    # le message que vous écrivez
    if est(r"(?:remets?|remettre|remettez)(?: le| la| mon| ma| tout)?(?: message| texte| phrase)? comme (?:avant|c'etait)|(?:remets?|remettez) (?:l'ancien|mon ancien|l'ancienne|mon ancienne) (?:message|texte|phrase|version)"
           r"|annule[rz]? (?:la|ta) correction"):
        return "corriger_message", {"action": "remettre"}
    if m := est(r"(?:(?P<c>(?:relis (?:et )?)?corrige[rz]?|rectifie[rz]?)|(?P<l>lis|lire|relis|relire))(?:[- ]moi)? (?:(?P<x>" + _MESSAGE + r")|(?:toutes )?(?:les|mes) (?:fautes?(?: d'orthographe)?|erreurs? d'orthographe)(?: (?:de |dans |sur |du |a )?(?P<y>"
                + _MESSAGE + r"|message|texte))?|(?:l'|mon )orthographe(?: (?:de |dans )(?P<z>" + _MESSAGE + r"))?)(?: (?:sur|dans) (?:le |la |l'|mon )?(?:message |champ |chat )?(?P<d>\S+(?: \S+)?))?"):
        cible, ou = m["x"] or m["y"] or m["z"] or "", brut[m.start("d"):m.end("d")] if m["d"] else ""
        if m["l"] and not re.search(r"message|texte|phrase|ce que", cible) or (ou and not ouvertes(ou)):
            return None
        envoye = bool(re.search(r"\bdernier message\b|envoye", cible))
        return "corriger_message", {"action": "lire" if m["l"] else "corriger", **({"fenetre": ou} if ou else {}), **({"envoye": True} if envoye and not m["l"] else {})}
    if ordre := _message(s, ouvertes) or _traduction(s, ouvertes) or _dire_a(brut, ouvertes):
        return ordre
    # la souris vers un écran
    if m := est(r"(?:va|vas|aller|viens|reviens?|revenir|retourne[rz]?|passe[rz]?|deplace[rz]?|mets?|mettre|bouge[rz]?|place[rz]?)(?:[- ]toi)?(?: (?:la |ta )?souris| (?:le |ton )?curseur)? (?:sur|a|vers|dans) " + _E
                + r"(?: (?P<c>(?:tout )?en (?:haut|bas)(?: a (?:gauche|droite))?|au (?:centre|milieu)))?"):
        return "utiliser_souris", {"geste": "deplacer", "ecran": " ".join(filter(None, (_ecran(m), m["c"])))}
    # cliquer
    if m := est(r"(?P<v>double[- ]?cli(?:que[rz]?|c)|(?:fai[st] un )?(?:double[- ]?clic|clic droit|clic)|clique[rz]?(?: (?P<d>droit|deux fois))?)(?:\s+(?:sur )?(?P<x>.+))?"):
        geste = "double_clic" if "double" in m["v"] or m["d"] == "deux fois" else "clic_droit" if "droit" in m["v"] else "cliquer"
        x = brut[m.start("x"):m.end("x")] if m["x"] else ""
        if not x or re.fullmatch(r"(?:ici|la|dessus|ca|ceci|(?:sur )?(?:cette icone|ce bouton|cet element|ce lien|cette image))", simple(x)):
            return "utiliser_souris", {"geste": geste}
        if len(x.split()) <= 9 and not re.search(r"\b(?:et|puis|ensuite|pour|afin)\b", simple(x)):
            return "utiliser_souris", {"geste": geste, "cible": x}
        return None
    # défiler
    combien = r"(?P<n> un peu| encore| beaucoup| plus| tout en (?:bas|haut)| jusqu'(?:en|au) (?:bas|haut|bout|debut))?"
    if m := est(r"(?:descends?|descendre|(?:fai[st] )?defile[rz]?(?: la page)?(?: vers le bas)?|scrolle?[rz]?(?: vers le bas)?|va en bas(?: de la page)?)" + combien):
        return "utiliser_souris", {"geste": "defiler_bas", "beaucoup": bool(m["n"] and re.search("beaucoup|tout|jusqu", m["n"])) or "va en bas" in s}
    if m := est(r"(?:monte[rz]?|remonte[rz]?|(?:fai[st] )?defile[rz]?(?: la page)? vers le haut|scrolle?[rz]? vers le haut|va en haut(?: de la page)?)" + combien):
        return "utiliser_souris", {"geste": "defiler_haut", "beaucoup": bool(m["n"] and re.search("beaucoup|tout|jusqu", m["n"])) or "va en haut" in s}
    # le clavier
    for motif, touche in _RACCOURCIS:
        if est(motif):
            return "utiliser_clavier", {"touches": touche}
    if m := est(r"appuie[rz]?(?: sur)? (?:la touche |les touches )?(?P<x>.+)"):
        from .mains import GesteImpossible, lire_touches
        x = brut[m.start("x"):m.end("x")]
        try:
            lire_touches(x)
            return "utiliser_clavier", {"touches": x}
        except GesteImpossible:
            return ("utiliser_souris", {"geste": "cliquer", "cible": x}) if len(x.split()) <= 7 and " et " not in x else None
    if m := est(r"(?P<v>tape[rz]?|saisi[st]?|saisir|ecri[st]|ecrire|ecrivez)\s*:?\s+(?P<x>.+?)(?P<o> (?:et |puis )(?:valide|envoie|appuie sur (?:la touche )?entree|fais entree)(?:[- ]?l[ea])?)?"):
        x, dans = brut[m.start("x"):m.end("x")], ""
        if c := re.search(r" dans (?P<c>(?:le |la |l')?(?:champ|barre|zone|case|recherche)\b.*)$", simple(x)):
            x, dans = x[:c.start()], x[c.start("c"):]
        entre = re.fullmatch(r"\W*[«\"“](.+)[»\"”]\W*", x)
        mots, logiciel, langue = (x, "", "") if entre or dans else _dictee(x, ouvertes)
        if logiciel or langue:  # « écris bonjour dans Discord », s'il est ouvert ; « écris bonjour en anglais »
            demande_ia = not mots or (langue or not simple(x).startswith(simple(mots)[:12])) and re.match(r"(?:une?|des|que|qu'|comment|moi|a)\b", simple(mots))  # « écris en anglais un poème »
            return None if demande_ia else ("utiliser_clavier", {"texte": mots, **({"fenetre": logiciel} if logiciel else {}), **({"langue": langue} if langue else {}), **({"valider": True} if m["o"] else {})})
        if not entre and (re.match(r"(?:moi|nous)\b|-", simple(x)) or m["v"].startswith("ecri") and re.match(r"(?:une?|des|les?|la|l'|du|en|ce|cette|cet|ton|ta|que|comme)\b", simple(x))
                          or re.search(r"\b(?:et|puis|ensuite) (?:" + _VERBES + ")", simple(x)) or re.search(r"\b(?:dans|sur) \S", simple(x))):
            return None  # « écris un poème », « tape bonjour puis clique… » : c'est pour l'IA
        return "utiliser_clavier", {"texte": (entre[1] if entre else x).strip(), **({"champ": dans} if dans else {}), **({"valider": True} if m["o"] else {})}
    # le navigateur
    if est(r"(?:ouvre[rz]?|ouvrir|lance[rz]?)(?:[- ]moi)? (?:mon |le |un )?navigateur(?: internet| web)?"):
        return "ouvrir_site", {"adresse": "https://www.google.com"}
    if m := est(r"(?:cherche[rz]?|recherche[rz]?|tape[rz]?)(?:[- ]moi)? (?P<x>.+?) (?:sur|dans) (?:google|(?:mon |le )navigateur)"):
        return "afficher_google", {"recherche": brut[m.start("x"):m.end("x")]}
    # les fenêtres
    if m := est(r"(?:ouvre[rz]?|ouvrir|lance[rz]?|demarre[rz]?)(?:[- ]moi)? (?P<x>.+?) (?:sur|dans|a) " + _E):
        return "ouvrir_application", {"nom": re.sub(r"^(?:l'application |l'|le |la |les |mon |ma )", "", brut[m.start("x"):m.end("x")], flags=re.I), "ecran": _ecran(m)}
    if m := est(r"(?:deplace[rz]?|mets?|mettre|envoie[rz]?|bouge[rz]?|passe[rz]?|glisse[rz]?|bascule[rz]?)(?:[- ]moi)? (?P<x>.+?) (?:sur|vers|a|dans) " + _E):
        x = brut[m.start("x"):m.end("x")]
        cette = re.fullmatch(_CETTE, simple(x))
        if cette or (not _PAS_FENETRE.search(simple(x)) and ouvertes(x)):
            return "gerer_fenetre", {"action": "deplacer", "fenetre": "" if cette else x, "ecran": _ecran(m)}
        return None
    if m := est(r"(?P<v>ferme[rz]?|fermer|quitte[rz]?|redui[st]|reduire|minimise[rz]?|agrandi[st]?|agrandir|maximise[rz]?|restaure[rz]?|(?:affiche|montre)[rz]?(?:[- ]moi)?|(?:va|vas|passe|reviens?|retourne|bascule)[rz]?(?: sur| a| dans))"
                r" (?P<x>.+)|mets? (?P<y>.+?) (?P<g>en grand|en plein ecran|devant)"):
        x = brut[m.start("x"):m.end("x")] if m["x"] else brut[m.start("y"):m.end("y")]
        v = m["v"] or ("affiche" if m["g"] == "devant" else "agrandis")
        cette = bool(re.fullmatch(_CETTE, simple(x)))
        action = "fermer" if v[:4] in ("ferm", "quit") else "reduire" if v[:4] in ("redu", "mini") else "agrandir" if v[:4] in ("agra", "maxi") else "restaurer" if v[:4] == "rest" else "afficher"
        if cette and action != "afficher" or (not cette and not _PAS_FENETRE.search(simple(x)) and len(x.split()) <= 6 and ouvertes(x)):
            return "gerer_fenetre", {"action": action, "fenetre": "" if cette else x}
    return None


_PERMANENT = re.compile(r"^(?:(?P<non>coupe|eteins?|desactive|arrete|retire|enleve|annule|supprime)|(?P<oui>active|allume|mets?|remets?|donne[- ]toi|ouvre))[rz]? (?:l'?|ton |mon |cet |ces )?(?:acces|permissions?) permanent(?:e|s|es)?(?: (?:aux|pour les|a mes) messages)?$")


def acces_permanent(texte: str) -> bool | None:
    """« Coupe l'accès permanent » : False. « Active l'accès permanent » : True. Autre chose : None."""
    s = simple(texte.replace("’", "'"))
    m = _PERMANENT.match(s[_POLI.match(s).end():_FIN.search(s).start()])
    return bool(m["oui"]) if m else None


def lire(texte: str, ouvertes: Callable[[str], bool] = lambda nom: False) -> list[Ordre]:
    """Les gestes demandés, dans l'ordre ; vide si la phrase n'est pas entièrement comprise. ouvertes(nom) : une fenêtre de ce nom est-elle ouverte ?"""
    t = unicodedata.normalize("NFC", texte).replace("’", "'").strip()
    if not t or len(t) > 260 or "\n" in t:
        return []
    t = re.sub(r"^jarvis\W+(?=\w)", "", t, flags=re.I)
    parties = [p for p in re.split(r"\s*(?:,\s*(?:et |puis |ensuite )?|\bet puis\b|\bet ensuite\b|\bpuis\b|\bensuite\b|\bet\b)\s*", t) if p]
    if 1 < len(parties) <= 5:
        ordres = [_un(p, ouvertes) for p in parties]
        action = lambda o: o[1]["action"] if o and o[0] == "corriger_message" else ""
        if not ordres[0] and re.fullmatch(r"corrige[rz]?(?:[- ]le)?", simple(parties[0])) or action(ordres[0]) == "corriger":
            if action(ordres[1]) == "reformuler":  # « corrige et traduis mon message » : traduire corrige déjà
                ordres = [(ordres[1][0], {**(ordres[0][1] if ordres[0] else {}), **ordres[1][1]}), *ordres[2:]]
        if len(ordres) > 1 and not ordres[-1] and action(ordres[-2]) and re.fullmatch(r"(?:envoie[sz]?|envoyer|envoi|poste)", simple(parties[-1]).strip(" .!")):
            ordres[-1] = ("corriger_message", {"action": "envoyer"})
        if len(ordres) == 2 and action(ordres[0]) in ("corriger", "reformuler") and action(ordres[1]) == "envoyer":
            return [("corriger_message", {**ordres[1][1], **ordres[0][1]})]  # « … et envoie-le » : un seul geste, l'outil relit votre phrase
        if len(ordres) == 1 and ordres[0]:
            return ordres
        if all(ordres) and not any(o[0] == "utiliser_clavier" and "texte" in o[1] and i < len(ordres) - 1 and ordres[i + 1] == ("utiliser_clavier", {"touches": "entrée"}) for i, o in enumerate(ordres)):
            return ordres
    if m := re.fullmatch(r"(?:jarvis\W+)?ouvre[rz]? (?:mon |le |un )?navigateur (?:et|puis) (?:re)?cherche[rz]?(?:[- ]moi)? (.+?)\W*", t, re.I):
        return [("afficher_google", {"recherche": m[1]})]
    un = _un(t, ouvertes)
    return [un] if un else []
