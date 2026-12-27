"""Prépare un texte pour la lecture à voix haute : nombres, heures, unités et symboles en toutes lettres."""
from __future__ import annotations

import re

_PETITS = ("zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize "
           "dix-sept dix-huit dix-neuf").split()
_DIZAINES = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante", 7: "soixante", 8: "quatre-vingt",
             9: "quatre-vingt"}
_MOIS = ("janvier février mars avril mai juin juillet août septembre octobre novembre décembre").split()


def nombre(n: int) -> str:
    if n < 20:
        return _PETITS[n]
    if n < 100:
        d, u = divmod(n, 10)
        if d in (7, 9):
            u += 10
        if not u:
            return _DIZAINES[d] + ("s" if d == 8 else "")
        return _DIZAINES[d] + (" et " if u in (1, 11) and d < 8 else "-") + _PETITS[u]
    for base, nom in ((10**9, "milliard"), (10**6, "million"), (1000, "mille"), (100, "cent")):
        if n >= base:
            q, r = divmod(n, base)
            tete = nom if q == 1 and base <= 1000 else f"{nombre(q)} {nom}"
            if q > 1 and base != 1000 and not (base == 100 and r):
                tete += "s"
            if base == 1000:  # « quatre-vingt mille », « deux cent mille »
                tete = re.sub(r"(vingt|cent)s mille", r"\1 mille", tete)
            return tete + (f" {nombre(r)}" if r else "")
    return str(n)


def _decimal(entier: str, frac: str | None) -> str:
    entier = re.sub(r"\D", "", entier)
    if len(entier) > 12 or (len(entier) > 1 and entier[0] == "0"):  # numéro de téléphone, code…
        return " ".join(_PETITS[int(c)] for c in entier + (frac or ""))
    s = nombre(int(entier))
    if frac:
        zeros = len(frac) - len(frac.lstrip("0"))
        reste = frac.lstrip("0")
        s += " virgule " + " ".join(["zéro"] * zeros + ([nombre(int(reste))] if len(reste) in (1, 2, 3)
                                                        else [_PETITS[int(c)] for c in reste]))
    return s


# Unités lues seulement après un nombre. (singulier, pluriel)
_UNITES = {
    "°C": ("degré",), "°": ("degré",), "%": ("pour cent", "pour cent"), "€": ("euro",), "$": ("dollar",),
    "km/h": ("kilomètre-heure", "kilomètres-heure"), "m/s": ("mètre par seconde", "mètres par seconde"),
    "km": ("kilomètre",), "cm": ("centimètre",), "mm": ("millimètre",), "m": ("mètre",), "kg": ("kilo",), "g": ("gramme",),
    "ml": ("millilitre",), "cl": ("centilitre",), "L": ("litre",), "l": ("litre",), "min": ("minute",), "s": ("seconde",),
    "h": ("heure",), "ms": ("milliseconde",), "To": ("téraoctet",), "Go": ("gigaoctet",), "Mo": ("mégaoctet",),
    "Ko": ("kilooctet",), "GHz": ("gigahertz", "gigahertz"), "MHz": ("mégahertz", "mégahertz"), "W": ("watt",),
    "kWh": ("kilowatt-heure", "kilowatts-heure"),
}
_FEMININ = {"min", "s", "h", "ms"}
_ABREGES = ((r"\bJ\.A\.R\.V\.I\.S\b\.?", "Jarvis"), (r"\bM\.(?= ?[A-ZÉ])", "Monsieur"), (r"\bMme\b", "Madame"), (r"\bMlle\b", "Mademoiselle"), (r"\bDr\b\.?", "docteur"),
            (r"\betc\.", "et cetera"), (r"\bp\. ?ex\.", "par exemple"), (r"\bc\.-à-d\.", "c'est-à-dire"), (r"\bn° ?", "numéro "),
            (r"\bvs\b\.?", "contre"), (r"\b1er\b", "premier"), (r"\b1(?:re|ère)\b", "première"),
            (r"\s*&\s*", " et "), (r"(?<=\d) ?[×x] ?(?=\d)", " fois "), (r"(?<=\d) ?\+ ?(?=\d)", " plus "),
            (r"(?<=\d) ?= ?(?=-?\d)", " égale "), (r"(?<=\d) ?÷ ?(?=\d)", " divisé par "))
_ESP = "[ \u00a0\u202f]"
_NB = rf"\d{{1,3}}(?:{_ESP}\d{{3}})+|\d+"


def _feminin(s: str) -> str:
    return re.sub(r"\bun$", "une", s)


def _heure(m: re.Match) -> str:
    h, mn = int(m[1]), int(m[2] or 0)
    s = _feminin(nombre(h)) + (" heures" if h > 1 else " heure")
    return s + (f" {_feminin(nombre(mn))}" if mn else "")


def _date(m: re.Match) -> str:
    j, mo = int(m[1]), int(m[2])
    if not (1 <= j <= 31 and 1 <= mo <= 12):
        return m[0]
    return f"{'premier' if j == 1 else nombre(j)} {_MOIS[mo - 1]}" + (f" {nombre(int(m[3]))}" if m[3] else "")


def _mesure(m: re.Match) -> str:
    e, u = int(re.sub(r"\D", "", m[2])), _UNITES[m[4]]
    nom = u[0] if e < 2 else u[1] if len(u) > 1 else u[0] + "s"
    moins = "moins " if m[1] else ""
    if m[4] in ("€", "$") and len(m[3] or "") == 2:  # 19,99 € : « dix-neuf euros quatre-vingt-dix-neuf »
        return f"{moins}{nombre(e)} {nom}" + (f" {nombre(int(m[3]))}" if int(m[3]) else "")
    s = _decimal(m[2], m[3])
    return f"{moins}{_feminin(s) if m[4] in _FEMININ else s} {nom}"


def _ordinal(m: re.Match) -> str:
    s = nombre(int(m[1]))
    if s.endswith("cinq"):
        s += "u"
    elif s.endswith("neuf"):
        s = s[:-1] + "v"
    elif s.endswith("e") or (s.endswith("s") and s[-5:] in ("cents", "ingts")):
        s = s[:-1]
    return s + "ième"


def preparer(t: str) -> str:
    """Rend un texte lisible à voix haute : rien d'imprononçable ne part vers la voix."""
    t = re.sub(r"```.*?(```|$)", " Le code est à l'écran. ", t, flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"(?:https?://|www\.)\S+", "le lien à l'écran", t)
    t = re.sub(r"^\s*(?:[-*•]|#+|\d+[.)])\s+", "", t, flags=re.M)
    t = re.sub(r"[*_#`>|~]", "", t)
    t = re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2190-\u21FF\uFE0F\u200D]", "", t)  # emojis et flèches
    for motif, lu in _ABREGES:
        t = re.sub(motif, lu, t)
    t = re.sub(r"\b(\d{4})-(\d\d)-(\d\d)\b", r"\3/\2/\1", t)
    t = re.sub(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b", _date, t)
    t = re.sub(r"\b(\d{1,2}) ?(?:h|:) ?([0-5]\d)\b(?:min\b)?(?!:)", _heure, t)
    t = re.sub(r"\b(\d+)(?:e|ème)\b", _ordinal, t)
    t = re.sub(r"(?<![\w-])(\d+) ?[-–] ?(\d+)\b(?!-)", r"\1 à \2", t)
    unites = "|".join(re.escape(u) for u in sorted(_UNITES, key=len, reverse=True))
    t = re.sub(rf"(?<![\w,.])([-−]?)({_NB})(?:[,.](\d+))?{_ESP}?({unites})(?![\w°])", _mesure, t)
    t = re.sub(rf"(?<![\w,.])[-−](?=\d)", "moins ", t)
    t = re.sub(r"(?<=\d)-(?=\d)", " ", t)
    t = re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])", " ", t)  # GTA5, F1, H2O
    t = re.sub(rf"({_NB})(?:[,.](\d+))?", lambda m: _decimal(m[1], m[2]), t)
    lignes = [x.strip() for x in t.split("\n") if x.strip()]
    t = " ".join(x if x[-1] in ".!?…:;," else x + "." for x in lignes)
    return re.sub(r"\s+", " ", t).strip()
