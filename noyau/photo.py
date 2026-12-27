"""La photo : mesurer, comparer, trier et retoucher une copie.

L'IA voit l'image, mais elle se trompe souvent sur le flou ou la lumière. Ces points-là sont donc mesurés ici, par le calcul.
Rien n'écrit sur le disque dans ce module : les fichiers passent par le gardien.
"""
from __future__ import annotations

import math
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import accumulate
from operator import add, sub
from typing import Callable

from .image import FORMATS, Image, ImageIllisible

COTE_IA, COTE_NETTETE = 1024, 1200
CADRES = {"carré": 1, "4:5": 4 / 5, "3:2": 3 / 2, "4:3": 4 / 3, "16:9": 16 / 9, "9:16": 9 / 16}
REGLAGES = {"lumiere": (-100, 100), "ombres": (0, 100), "contraste": (-100, 100), "couleurs": (-100, 100), "chaleur": (-100, 100),
            "nettete": (0, 100), "redresser": (-15, 15)}


# --- mesurer
def _finesse(gris: bytes, largeur: int, saut: int) -> float | None:
    """Les contours les plus francs montent-ils d'un coup (net) ou sur plusieurs pixels (flou) ? De 0 à 1."""
    ecarts = bytes(map(abs, map(sub, gris[saut:], gris)))
    seuil, combien = 255, 0
    while seuil > 2 and combien < 1500:
        combien += ecarts.count(seuil)
        seuil -= 1
    meilleurs = [t.start() for t in re.finditer(b"[" + re.escape(bytes([seuil + 1])) + b"-\xff]", ecarts, re.S)]
    notes = []
    for i in meilleurs[::max(1, len(meilleurs) // 1500)]:
        if saut == 1 and not 10 < i % largeur < largeur - 11:
            continue
        autour = gris[max(0, i - 9 * saut):i + 10 * saut:saut]
        if (hauteur := max(autour) - min(autour)) >= 16:
            notes.append(ecarts[i] / hauteur)
    return sorted(notes)[len(notes) // 2] if len(notes) >= 60 else None


def _marches(colonnes: list[bytes], h: int, angle: float) -> float:
    """Force des changements de lumière d'une ligne à l'autre, quand les lignes sont inclinées de cet angle."""
    l, t = len(colonnes), math.tan(math.radians(angle))
    marge = math.ceil(abs(t) * l / 2) + 1
    sommes = [0] * (h - 2 * marge)
    for x, c in enumerate(colonnes):
        d = marge + round((x - l / 2) * t)
        sommes = list(map(add, sommes, c[d:d + h - 2 * marge]))
    return sum(e * e for e in sorted((abs(a - b) / l for a, b in zip(sommes[2:], sommes)), reverse=True)[:6]) / 6


def _penche(i: Image) -> float:
    """Inclinaison de l'horizon en degrés, positive s'il descend vers la droite ; 0 si rien n'est assez droit pour en être sûr."""
    with i.reduire(300) as v:
        v.saturer(0)
        gris, (l, h) = v.pixels()[0], v.taille
    if h < 100:
        return 0.0
    colonnes, angles = [gris[x::l] for x in range(l)], [k / 2 for k in range(-18, 19)]
    forces = [_marches(colonnes, h, a) for a in angles]
    haut = max(range(len(angles)), key=forces.__getitem__)
    ailleurs = max(f for k, f in enumerate(forces) if abs(k - haut) > 4)
    sur = forces[haut] > 40 and forces[haut] > 1.6 * ailleurs and forces[haut] > 2 * sorted(forces)[len(forces) // 2]
    return angles[haut] if sur and abs(angles[haut]) <= 5 else 0.0


def mesurer(i: Image) -> dict:
    l, h = i.taille
    with i.reduire(COTE_NETTETE) as m:
        with m.reduire(320) as v:
            r, g, b = v.pixels()
            v.saturer(0)
            gp = v.pixels()[0]
            with v.dessiner(9, 8) as mini:
                e = mini.pixels()[0]
        penche = _penche(m)
        m.saturer(0)
        gris, ml = m.pixels()[0], m.taille[0]
    traits = [f for f in (_finesse(gris, ml, 1), _finesse(gris, ml, ml)) if f is not None]
    n = len(gp)
    cumul = list(accumulate(gp.count(k) for k in range(256)))

    def part(p: float) -> int:
        return next(k for k, c in enumerate(cumul) if c >= p * n)
    neutres = [(x, y, z) for x, y, z in zip(r, g, b) if 40 < y < 225 and max(x, y, z) - min(x, y, z) < .3 * max(x, y, z)]
    teinte = tuple(sum(c) / len(neutres) for c in zip(*neutres)) if len(neutres) > .12 * n else None
    return {"largeur": l, "hauteur": h, **i.infos(),
            # Un flou de bougé n'abîme qu'un sens : c'est donc le moins bon des deux qui compte.
            "nettete": min(100, round(min(traits) * 170)) if traits else None,
            "noir": part(.005), "milieu": part(.5), "blanc": part(.995),
            "bouche": round(100 * sum(gp.count(k) for k in range(4)) / n), "brule": round(100 * sum(gp.count(k) for k in range(252, 256)) / n),
            "teinte": teinte, "couleur": round(sum(max(x) - min(x) for x in zip(r, g, b)) / n),
            "penche": penche,
            "empreinte": sum((e[y * 9 + x] > e[y * 9 + x + 1]) << (y * 8 + x) for y in range(8) for x in range(8))}


def _teinte(m: dict) -> str:
    if not m["teinte"]:
        return ""
    r, v, b = m["teinte"]
    chaud, magenta = r - b, (r + b) / 2 - v
    if max(abs(chaud), 1.6 * abs(magenta)) < 13:
        return ""
    # Un fait, pas un défaut : le bleu d'un ciel ou l'orange d'un coucher de soleil sont voulus. Jarvis n'y touche pas de lui-même.
    return ("dominante orangée" if chaud > 0 else "dominante bleue") if abs(chaud) >= 1.6 * abs(magenta) else ("dominante magenta" if magenta > 0 else "dominante verte")


def defauts(m: dict) -> list[str]:
    """Ce que le calcul a trouvé, en mots simples."""
    d = []
    if m["nettete"] is not None and m["nettete"] < 45:
        d.append("très floue" if m["nettete"] < 25 else "un peu floue")
    if m["milieu"] < 45:
        d.append("très sombre" if m["milieu"] < 22 else "sombre")
    elif m["milieu"] > 200:
        d.append("très claire")
    if m["bouche"] >= 8:
        d.append(f"{m['bouche']} % de noir sans détail")
    if m["brule"] >= 4:
        d.append(f"{m['brule']} % de blanc brûlé")
    if m["blanc"] - m["noir"] < 130:
        d.append("peu contrastée")
    if t := _teinte(m):
        d.append(t)
    if abs(m["penche"]) >= 1.5:
        d.append(f"semble pencher de {abs(m['penche']):g}° vers la {'droite' if m['penche'] > 0 else 'gauche'}".replace(".", ","))
    return d


def note(m: dict) -> float:
    """Qualité technique sur 100. Elle ne dit rien du sujet ni de l'émotion."""
    n = 50 + .5 * (m["nettete"] if m["nettete"] is not None else 60)
    n -= max(0, 60 - m["milieu"]) * .5 + max(0, m["milieu"] - 185) * .4 + min(25, m["brule"] * 1.2) + min(15, m["bouche"] * .4)
    return round(max(0, min(100, n - min(10, 2 * abs(m["penche"])))), 1)


def decrire(m: dict, nom: str) -> str:
    prise = [f"{m['appareil']}" if m.get("appareil") else "", f"{m['focale']:.0f} mm" if m.get("focale") else "", f"f/{m['ouverture']:.1f}" if m.get("ouverture") else "",
             (f"1/{1 / m['pose']:.0f} s" if m["pose"] < .5 else f"{m['pose']:g} s") if m.get("pose") else "", f"ISO {m['iso']}" if m.get("iso") else ""]
    prise = ", ".join(filter(None, prise))
    nettete = "netteté non mesurable" if m["nettete"] is None else f"netteté {m['nettete']}/100"
    return (f"« {nom} » : {m['largeur']} × {m['hauteur']} pixels{f' ({prise})' if prise else ''}. Mesuré : {nettete}, lumière moyenne {round(m['milieu'] / 2.55)} %. "
            f"Défauts mesurés : {', '.join(defauts(m)) or 'aucun'}. Note technique {note(m):.0f}/100.")


# --- retoucher
def automatique(m: dict) -> dict:
    """Une correction prudente, déduite des mesures : jamais tout le chemin, pour rester naturel."""
    r: dict = {"niveaux": (min(35, m["noir"]), max(175, m["blanc"]))}
    milieu = max(.02, (m["milieu"] - r["niveaux"][0]) / (r["niveaux"][1] - r["niveaux"][0]))
    if milieu < .3 or milieu > .7:
        cible = .36 if milieu < .3 else .62
        r["lumiere"] = round(max(-45, min(60, -60 * math.log2(math.log(cible) / math.log(min(.98, milieu))) * .7)))
    if m["nettete"] is not None:
        r["nettete"] = 20 if m["nettete"] >= 45 else 45
    if abs(m["penche"]) >= 1.5:
        r["redresser"] = -m["penche"]
    return r


def _table(reglages: dict, couleur: int) -> list[int]:
    bas, haut = reglages.get("niveaux", (0, 255))
    gain = 1 + (.0022, 0, -.0022)[couleur] * reglages.get("chaleur", 0)
    puissance, ombres, c = 2 ** (-reglages.get("lumiere", 0) / 60), reglages.get("ombres", 0) / 100, reglages.get("contraste", 0) / 100
    table, avant = [], 0
    for x in range(256):
        v = min(1, max(0, (x * gain - bas) / (haut - bas))) ** puissance
        v += ombres * 1.5 * v * (1 - v) ** 3
        v = v + c * (v * v * (3 - 2 * v) - v) if c >= 0 else .5 + (v - .5) * (1 + .6 * c)
        avant = max(avant, min(255, max(0, round(v * 255))))  # une courbe ne redescend jamais : pas de couleurs inversées
        table.append(avant)
    return table


def retoucher(octets: bytes, reglages: dict, cadre: str = "", vers: str = "centre", auto: bool = False) -> tuple[bytes, list[str]]:
    """Rend une copie retouchée et la liste de ce qui a été fait. L'original n'est jamais modifié."""
    reglages = {k: max(REGLAGES[k][0], min(REGLAGES[k][1], float(v))) for k, v in reglages.items() if k in REGLAGES and v}
    with Image.ouvrir(octets) as i:
        if auto:
            reglages = {**automatique(mesurer(i)), **reglages}
        l, h = i.taille
        angle = reglages.get("redresser", 0)
        zoom = math.cos(math.radians(angle)) + abs(math.sin(math.radians(angle))) * max(l / h, h / l)  # pas de coin vide
        if angle:
            copie = i.dessiner(l, h, angle=angle, zoom=zoom)
        else:
            copie = i.dessiner(l, h)
        try:
            if voulu := CADRES.get(cadre):
                nl, nh = (round(h * voulu), h) if l / h > voulu else (l, round(l / voulu))
                x = {"gauche": 0, "droite": l - nl}.get(vers, (l - nl) // 2)
                y = {"haut": 0, "bas": h - nh}.get(vers, (h - nh) // 2)
                coupee = copie.dessiner(nl, nh, (x, y, nl, nh))
                copie.fermer()
                copie = coupee
            if reglages.keys() & {"niveaux", "lumiere", "ombres", "contraste", "chaleur"}:
                copie.courbes(*(_table(reglages, c) for c in range(3)))
            if s := reglages.get("couleurs"):
                copie.saturer(1 + s / 100 if s < 0 else 1 + s / 125)
            if n := reglages.get("nettete"):
                copie.accentuer(max(1, max(copie.taille) / 2500), n)
            copie._reprendre_infos(i)
            fait = _dire(reglages, cadre if voulu else "")
            return copie.octets("jpeg", 93), fait
        finally:
            copie.fermer()


def _dire(r: dict, cadre: str) -> list[str]:
    d = []
    if "niveaux" in r and r["niveaux"] != (0, 255):
        d.append("contraste rétabli")
    if x := r.get("lumiere"):
        d.append("éclaircie" if x > 0 else "assombrie")
    if r.get("ombres"):
        d.append("ombres débouchées")
    if x := r.get("chaleur"):
        d.append("couleurs plus chaudes" if x > 0 else "couleurs plus froides")
    if x := r.get("contraste"):
        d.append("plus contrastée" if x > 0 else "plus douce")
    if x := r.get("couleurs"):
        d.append("noir et blanc" if x <= -100 else "couleurs plus vives" if x > 0 else "couleurs plus discrètes")
    if x := r.get("nettete"):
        d.append("netteté renforcée")
    if x := r.get("redresser"):
        d.append(f"redressée de {abs(x):g}°".replace(".", ","))
    return d + ([f"recadrée en {cadre}"] if cadre else [])


# --- trier un dossier
def _date(m: dict) -> float:
    try:
        return datetime.strptime(str(m.get("date")), "%Y:%m:%d %H:%M:%S").timestamp()
    except ValueError:
        return 0.0


def regrouper(photos: list[dict]) -> list[list[dict]]:
    """Réunit les prises presque identiques ; la meilleure techniquement vient en premier dans chaque groupe."""
    groupes: list[list[dict]] = []
    for p in sorted(photos, key=lambda p: (_date(p), p["nom"].lower())):
        for g in reversed(groupes[-6:]):
            ecart, proche = (p["empreinte"] ^ g[-1]["empreinte"]).bit_count(), _date(p) and abs(_date(p) - _date(g[-1])) <= 10
            if ecart <= (16 if proche else 8):
                g.append(p)
                break
        else:
            groupes.append([p])
    return [sorted(g, key=note, reverse=True) for g in groupes]


def analyser(noms: list[str], lire: Callable[[str], bytes], avancer: Callable[[int], None] = lambda n: None, verifier: Callable[[], None] = lambda: None) -> tuple[list[dict], list[str]]:
    """Mesure chaque photo, trois à la fois. Rend les mesures et les noms illisibles."""
    faites, ratees = [], []

    def une(nom: str) -> None:
        verifier()
        try:
            with Image.ouvrir(lire(nom)) as i:
                faites.append({"nom": nom, **mesurer(i)})
        except (ImageIllisible, OSError):
            ratees.append(nom)
        avancer(len(faites) + len(ratees))
    with ThreadPoolExecutor(3) as e:
        try:
            for _ in e.map(une, noms):
                pass
        except BaseException:
            e.shutdown(cancel_futures=True)
            raise
    return faites, ratees


def pour_l_ia(i: Image) -> bytes:
    with i.reduire(COTE_IA) as r:
        return r.octets("jpeg", 88)


def est_photo(nom: str) -> bool:
    return nom.lower().endswith(FORMATS)
