"""Vos ordres simples, compris sans l'IA : « clique », « va sur l'écran de droite », « ferme cette fenêtre »… Le geste part aussitôt.

Tout ce qui n'est pas exactement une de ces phrases continue vers l'IA, comme avant.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Callable

from .web import simple

Ordre = tuple[str, dict]
_POLI = re.compile(r"^(?:(?:ok|bon|alors|dis|he|hey|jarvis|maintenant|et|puis|ensuite)\b[\s,.!]*)*(?:(?:est-ce que )?(?:tu peux|peux[- ]tu|pourrais[- ]tu|tu pourrais|je veux que tu|je voudrais que tu|il faut que tu)\s+)?")
_FIN = re.compile(r"[\s,]*(?:s'il te plait|s'il vous plait|stp|merci|jarvis|maintenant)?[\s.!?…]*$")
_E = r"(?:l'|le |la |mon |ton |cet |un )?(?:(?:ecran|moniteur)(?: numero)?(?: de| du| d'en)?(?: la| l')? ?(?P<e1>droite?|gauche|principal|secondaire|haut|bas|un|deux|trois|1|2|3)|(?P<e2>premier|deuxieme|second|troisieme|autre|2e|2eme) (?:ecran|moniteur))"
_CETTE = r"(?:cette fenetre|la fenetre(?: active| ouverte)?|ma fenetre|ca|cette page|cette application|ce logiciel)"
_PAS_FENETRE = re.compile(r"\b(projets?|conversation|micro|atelier|jarvis|ecran|tache|rappel|souvenir|porte|session|pc|ordinateur)\b")
_VERBES = r"(?:cliqu|appui|valid|ouvr|ferm|va|vas|descen|defil|remont|tap|ecri|envoi|lanc|cherch|copi|coll|selection|suppr|effac|fais|fait|mets|enregistr|sauvegard|ajout|deplac|arret|demarr|quitt|envoy)"
_RACCOURCIS = ((r"(?:fai[st] )?(?:un )?copie[rz]?(?:[- ](?:le|la|ca|ceci))?|copie[rz]? la selection", "ctrl+c"), (r"colle[rz]?(?:[- ](?:le|la|ca|ici))?", "ctrl+v"), (r"selectionne[rz]? tout", "ctrl+a"),
               (r"(?:actualise|rafraichi[st]?|recharge)[rz]?(?: la| cette)? page", "f5"), (r"(?:reviens? a la |retourne a la |va a la )?page precedente", "alt+gauche"), (r"(?:ouvre[rz]? )?(?:un )?nouvel onglet", "ctrl+t"),
               (r"ferme[rz]? (?:cet |l'|mon )onglet", "ctrl+w"), (r"onglet suivant", "ctrl+tab"), (r"valide[rz]?|fai[st] entree", "entrée"))


def _ecran(m: re.Match) -> str:
    return m["e1"] or m["e2"] or ""


def _un(brut: str, ouvertes: Callable[[str], bool]) -> Ordre | None:
    s = simple(brut)
    debut, fin = _POLI.match(s).end(), _FIN.search(s).start()
    brut, s = brut[debut:fin], s[debut:fin]
    est = lambda motif: re.fullmatch(motif, s)
    if not s:
        return None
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
        logiciel = "" if entre else re.search(r" (?:dans|sur) (?:le |la |l'|mon )?(?P<c>\S+(?: \S+)?)$", simple(x))
        if logiciel and ouvertes(x[logiciel.start("c"):]):  # « écris bonjour dans Discord », s'il est ouvert
            return "utiliser_clavier", {"texte": x[:logiciel.start()].strip(' «»"'), "fenetre": x[logiciel.start("c"):], **({"valider": True} if m["o"] else {})}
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


def lire(texte: str, ouvertes: Callable[[str], bool] = lambda nom: False) -> list[Ordre]:
    """Les gestes demandés, dans l'ordre ; vide si la phrase n'est pas entièrement comprise. ouvertes(nom) : une fenêtre de ce nom est-elle ouverte ?"""
    t = unicodedata.normalize("NFC", texte).replace("’", "'").strip()
    if not t or len(t) > 260 or "\n" in t:
        return []
    parties = [p for p in re.split(r"\s*(?:,\s*(?:et |puis |ensuite )?|\bet puis\b|\bet ensuite\b|\bpuis\b|\bensuite\b|\bet\b)\s*", t) if p]
    if 1 < len(parties) <= 5:
        ordres = [_un(p, ouvertes) for p in parties]
        if all(ordres) and not any(o[0] == "utiliser_clavier" and "texte" in o[1] and i < len(ordres) - 1 and ordres[i + 1] == ("utiliser_clavier", {"touches": "entrée"}) for i, o in enumerate(ordres)):
            return ordres
    if m := re.fullmatch(r"(?:jarvis\W+)?ouvre[rz]? (?:mon |le |un )?navigateur (?:et|puis) (?:re)?cherche[rz]?(?:[- ]moi)? (.+?)\W*", t, re.I):
        return [("afficher_google", {"recherche": m[1]})]
    un = _un(t, ouvertes)
    return [un] if un else []
