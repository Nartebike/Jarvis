"""Une calculatrice pour l'IA : les nombres, les heures et les dates sont calculés par le programme, jamais devinés.

« 80 * 0.75 * 0.9 », « 14h + 3 * 0h45 », « 2027-02-03 - 2026-12-27 », « 2027-01-01 ».
"""
from __future__ import annotations

import ast
import operator
import re
from datetime import date, datetime, timedelta

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_DATE = r"\d{4}-\d{1,2}-\d{1,2}(?:T\d{1,2}:\d{2}(?::\d{2})?)?"
_MORCEAU = re.compile(rf"\s*(?:(?P<date>{_DATE})|(?P<heure>\d{{1,4}} ?(?:heures?|h|:)(?: ?\d{{1,2}}(?!\d))?)|(?P<minutes>\d+(?:[.,]\d+)?) ?(?:minutes?|min)\b|(?P<jours>\d+) ?jours?\b|(?P<pour>\d+(?:[.,]\d+)?) ?%"
                      r"|(?P<nombre>\d+(?:[.,]\d+)?)|(?P<signe>[-+*/()×÷−x]))", re.I)
_OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


class CalculImpossible(ValueError):
    pass


def _valeur(n: ast.AST, valeurs: list):
    if isinstance(n, ast.BinOp) and type(n.op) in _OPERATIONS:
        a, b, somme = _valeur(n.left, valeurs), _valeur(n.right, valeurs), isinstance(n.op, (ast.Add, ast.Sub))
        if somme and isinstance(a, datetime) and isinstance(b, (int, float)):
            b = timedelta(days=b)  # une date plus un nombre : des jours
        elif somme and isinstance(a, timedelta) and isinstance(b, (int, float)) or somme and isinstance(b, timedelta) and isinstance(a, (int, float)):
            raise CalculImpossible("on ne peut pas ajouter une heure et un simple nombre : écris 0h45 ou 45 min")
        return _OPERATIONS[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
        return -_valeur(n.operand, valeurs)
    if isinstance(n, ast.Subscript):
        return valeurs[n.slice.value]
    raise CalculImpossible("calcul illisible")


def _dire(v) -> str:
    if isinstance(v, datetime):
        return f"{JOURS[v.weekday()]} {v:%d/%m/%Y}" + (f" à {v:%H:%M}" if v.hour or v.minute else "")
    if isinstance(v, timedelta):
        signe, minutes = "-" if v < timedelta(0) else "", round(abs(v).total_seconds() / 60)
        if minutes and minutes % 1440 == 0:
            return f"{signe}{minutes // 1440} jour{'s' if minutes > 1440 else ''}"
        dit = f"{signe}{minutes // 60} h {minutes % 60:02d}"
        if signe:  # « 1 h - 4 h 30 » : la veille
            return f"{dit}, soit {(1440 - minutes % 1440) // 60} h {(1440 - minutes % 1440) % 60:02d} la veille"
        return dit + (f", soit {minutes // 1440} jour(s) et {minutes % 1440 // 60} h {minutes % 60:02d}" if minutes > 1440 else "")
    v = round(v, 6)
    return (str(int(v)) if v == int(v) else f"{v:.6f}".rstrip("0")).replace(".", ",")


def calculer(texte: str) -> str:
    valeurs, propre, i, t = [], "", 0, texte.replace("\u202f", " ").replace("\xa0", " ").strip().rstrip("=? ")
    if not t or len(t) > 300:
        raise CalculImpossible("calcul vide ou trop long")
    while i < len(t):
        if not (m := _MORCEAU.match(t, i)):
            raise CalculImpossible(f"je ne comprends pas « {t[i:i + 20]} »")
        i = m.end()
        if m["signe"]:
            propre += {"×": "*", "x": "*", "X": "*", "÷": "/", "−": "-"}.get(m["signe"], m["signe"])
            continue
        if m["date"]:
            jour, _, heure = m["date"].partition("T")
            try:
                v = datetime.combine(date(*map(int, jour.split("-"))), datetime.min.time())
            except ValueError:
                raise CalculImpossible(f"le {jour} n'existe pas") from None
            if heure:
                h = [int(x) for x in heure.split(":")]
                v += timedelta(hours=h[0], minutes=h[1])
        elif m["heure"]:
            h, _, mn = re.sub(r"\s|eures?", "", m["heure"].lower()).replace(":", "h").partition("h")
            v = timedelta(hours=int(h), minutes=int(mn or 0))
        elif m["minutes"]:
            v = timedelta(minutes=float(m["minutes"].replace(",", ".")))
        elif m["jours"]:
            v = timedelta(days=int(m["jours"]))
        else:
            v = float((m["pour"] or m["nombre"]).replace(",", ".")) / (100 if m["pour"] else 1)
        propre += f"v[{len(valeurs)}]"
        valeurs.append(v)
    try:
        return _dire(_valeur(ast.parse(propre, mode="eval").body, valeurs))
    except (SyntaxError, TypeError, IndexError, RecursionError, MemoryError):
        raise CalculImpossible("calcul illisible") from None
    except (ZeroDivisionError, OverflowError):
        raise CalculImpossible("ce calcul n'a pas de résultat") from None


_NOMBRES = {n: k for k, n in enumerate("zéro une deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf vingt vingt-et-une vingt-deux vingt-trois".split())}
_LE_JOUR = r"(?P<jour>demain|aujourd['’]hui|ce soir|cet après-midi|" + "|".join(JOURS) + r")(?: (?P<partie>matin|soir|après-midi))?"
_L_HEURE = (r"(?:(?P<midi>midi)(?P<demi>(?: et)? (?:demie?|trente))?|(?P<h>\d{1,2}|" + "|".join(sorted(_NOMBRES, key=len, reverse=True)) + r") ?(?:h|heures?|:)(?:(?: et)? ?(?P<m>\d{2}|quart|demie?|trente|quinze))?)"
            r"(?! ?(?:\d|moins\b|de (?:route|trajet|train|vol|voiture|conduite|travail|cours|marche|sommeil|repos|jeu|sport)\b))(?: (?:du|de l['’]) ?(?P<partie2>matin|soir|après-midi))?")
_MOMENT_DIT = tuple(re.compile(rf"(?<![\w-])(?:{a})(?![\w-])", re.I) for a in (_LE_JOUR + r"(?: ?,)?(?: (?:à|vers|pour))? " + _L_HEURE, r"(?:à|vers|pour) " + _L_HEURE + " " + _LE_JOUR))
# Une condition, un décalage, plusieurs moments, ou l'heure d'un rendez-vous et non du rappel : c'est à l'IA d'y réfléchir.
_PAS_SI_SIMPLE = re.compile(r"\b(?:avant|après(?!-midi)|veille|lendemain|après-demain|si|s['’]ils?|sinon|sauf|chaque|tou[ts]e?s?|et(?! (?:quart|demie?|trente)\b)|ou|puis|ensuite|prochaine?|suivante?|semaines?|mois|plutôt|finalement|même|pareil|aussi|en fait|"
                            r"combien|quand|quel(?:le)?|j['’]ai|j['’]aurai|on a|il y a|c['’]est|rendez-vous|rdv|réunion|minuit|hier)\b", re.I)


def moment_dit(texte: str) -> datetime | None:
    """« lundi à 9 h », « demain soir à 8 heures » : le jour et l'heure côte à côte, une seule fois. Compté ici, car l'IA se trompe parfois de date. None si ce n'est pas certain."""
    if len(texte) > 140 or _PAS_SI_SIMPLE.search(texte) or len(re.findall(rf"\b(?:demain|aujourd|ce soir|cet après|{'|'.join(JOURS)})", texte, re.I)) != 1 or len(re.findall(r"\d ?(?:h\b|h\d|heures?|:\d)|\bheures?\b|\bmidi\b(?<!après-midi)", texte, re.I)) != 1:
        return None
    if not (m := next((m for motif in _MOMENT_DIT if (m := motif.search(texte))), None)):
        return None
    jour, partie = m["jour"].lower().replace("’", "'"), m["partie"] or m["partie2"] or {"ce soir": "soir", "cet après-midi": "après-midi"}.get(m["jour"].lower().replace("’", "'"), "")
    h = 12 if m["midi"] else int(m["h"]) if m["h"].isdigit() else _NOMBRES[m["h"].lower()]
    minutes = 30 * bool(m["demi"]) if m["midi"] else {"": 0, "quart": 15, "quinze": 15, "demi": 30, "demie": 30, "trente": 30}.get((m["m"] or "").lower(), -1)
    minutes = int(m["m"]) if minutes < 0 else minutes
    if partie.lower() in ("soir", "après-midi") and h < 12:
        h += 12
    if h > 23 or minutes > 59:
        return None
    auj = datetime.now().replace(hour=h, minute=minutes, second=0, microsecond=0)
    if jour in JOURS:
        ecart = (JOURS.index(jour) - auj.weekday()) % 7
        return auj + timedelta(days=ecart) if ecart else None  # « lundi », dit un lundi : ce jour ou le suivant ?
    return auj + timedelta(days=int(jour == "demain"))
