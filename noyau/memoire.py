"""La mémoire de Jarvis, rangée par projet dans une base SQLite (fournie avec Python).

Chaque ligne porte son projet, son genre, sa source, ses dates et son état.
Le projet 0 est l'espace général : ce que Jarvis sait de vous. Il ne voit que lui et le projet ouvert.
"""
from __future__ import annotations

import difflib
import re
import sqlite3
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .web import mots, simple

# Genres d'un projet, dans l'ordre où Jarvis les lit.
GENRES = {"objectif": "Objectif", "decision": "Décisions", "architecture": "Architecture", "technologie": "Technologies",
          "probleme": "Problèmes", "solution": "Solutions", "idee": "Idées et fonctions prévues", "document": "Documents",
          "fait": "Notes", "preference": "Préférences", "habitude": "Habitudes", "tache": "Tâches"}
PERSONNELS = ("preference", "habitude")  # concernent l'utilisateur, jamais un seul projet
ETATS = ("vérifié", "supposé", "dépassé")
AVANCEMENT = ("à faire", "en cours", "bloquée", "faite")
PLACE_GENERAL, PLACE_FICHE, PLACE_COMPLETE = 2500, 3000, 7000  # caractères donnés à l'IA

_BASE = """
CREATE TABLE IF NOT EXISTS projets(id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL, cree TEXT NOT NULL, vu TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS infos(id INTEGER PRIMARY KEY AUTOINCREMENT, projet INTEGER NOT NULL DEFAULT 0, genre TEXT NOT NULL,
  texte TEXT NOT NULL, etat TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'vous', adresse TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT '', cree TEXT NOT NULL, modifie TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS par_projet ON infos(projet);
CREATE TABLE IF NOT EXISTS divers(cle TEXT PRIMARY KEY, valeur TEXT);
"""
COLONNES = ("id", "projet", "genre", "texte", "etat", "source", "adresse", "detail", "cree", "modifie")


def _ici() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _jour(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}" + (f"/{iso[:4]}" if iso[:4] != _ici()[:4] else "")


class Memoire:
    def __init__(self, fichier: Path, prevenir=lambda: None):
        self.fichier, self.prevenir, self.verrou = fichier, prevenir, threading.RLock()
        self.version = 0  # change à chaque écriture : la fenêtre sait qu'il y a du nouveau
        with closing(sqlite3.connect(fichier)) as c:
            c.executescript(_BASE)

    def _faire(self, *ordres: tuple[str, tuple | list]) -> int:
        """Écrit tout ou rien ; rend le numéro de la dernière ligne ajoutée."""
        with self.verrou, closing(sqlite3.connect(self.fichier, timeout=5)) as c:
            c.execute("PRAGMA secure_delete=ON")  # ce qui est oublié disparaît vraiment du fichier
            with c:
                for sql, valeurs in ordres:
                    dernier = c.execute(sql, valeurs)
            self.version += 1
        self.prevenir()
        return dernier.lastrowid

    def _lire(self, sql: str, *valeurs) -> list[dict]:
        with self.verrou, closing(sqlite3.connect(self.fichier, timeout=5)) as c:
            c.row_factory = sqlite3.Row
            return [dict(x) for x in c.execute(sql, valeurs)]

    # --- projets
    def projets(self) -> list[dict]:
        return self._lire("SELECT p.*, count(i.id) AS taches, coalesce(sum(i.etat='faite'), 0) AS faites FROM projets p "
                          "LEFT JOIN infos i ON i.projet=p.id AND i.genre='tache' GROUP BY p.id ORDER BY p.vu DESC, p.id DESC")

    def actif(self) -> int:
        r = self._lire("SELECT valeur FROM divers WHERE cle='actif' AND CAST(valeur AS INTEGER) IN (SELECT id FROM projets)")
        return int(r[0]["valeur"]) if r else 0

    def nom(self, projet: int) -> str:
        r = self._lire("SELECT nom FROM projets WHERE id=?", projet)
        return r[0]["nom"] if r else ""

    def ouvrir(self, projet: int) -> None:
        if projet and not self.nom(projet):
            raise ValueError("projet inconnu")
        self._faire(("INSERT OR REPLACE INTO divers VALUES('actif', ?)", (str(projet),)),
                    ("UPDATE projets SET vu=? WHERE id=?", (_ici(), projet)))

    @staticmethod
    def _nom_propre(nom: str) -> str:
        n = re.sub(r"^\s*(?:le |mon |notre )?projet\s+", "", " ".join(str(nom).split()), flags=re.I).strip(" «»\"'.")[:60]
        return n[:1].upper() + n[1:]

    def trouver_projet(self, nom: str) -> dict | None:
        """Accepte un nom approchant : la reconnaissance vocale écrit rarement les noms à la lettre."""
        n, tous = simple(self._nom_propre(nom)), self.projets()
        if not n:
            return None
        noms = {simple(p["nom"]): p for p in tous}
        if n in noms:
            return noms[n]
        proches = [k for k in noms if re.search(rf"\b{re.escape(n)}\b", k) or re.search(rf"\b{re.escape(k)}\b", n)]
        proches = proches if len(proches) == 1 else difflib.get_close_matches(n, noms, 1, .75)
        return noms[proches[0]] if proches else None

    def creer_projet(self, nom: str) -> int:
        n = self._nom_propre(nom)
        if not n:
            raise ValueError("nom vide")
        if deja := next((p for p in self.projets() if simple(p["nom"]) == simple(n)), None):
            return deja["id"]
        return self._faire(("INSERT INTO projets(nom, cree, vu) VALUES(?, ?, ?)", (n, _ici(), _ici())))

    def renommer(self, projet: int, nom: str) -> None:
        if n := self._nom_propre(nom):
            self._faire(("UPDATE projets SET nom=? WHERE id=?", (n, projet)))

    def supprimer_projet(self, projet: int) -> None:
        self._faire(("DELETE FROM infos WHERE projet=? AND projet<>0", (projet,)), ("DELETE FROM projets WHERE id=?", (projet,)))

    # --- informations et tâches
    def lignes(self, projet: int) -> list[dict]:
        return self._lire("SELECT * FROM infos WHERE projet=? ORDER BY id", projet)

    def ligne(self, ident: int) -> dict | None:
        r = self._lire("SELECT * FROM infos WHERE id=?", int(ident))
        return r[0] if r else None

    def ajouter(self, texte: str, genre: str = "fait", projet: int | None = None, etat: str = "", source: str = "vous",
                adresse: str = "") -> dict:
        texte = " ".join(str(texte).split())[:500]
        if genre not in GENRES or not texte:
            raise ValueError("information invalide")
        projet = 0 if genre in PERSONNELS else self.actif() if projet is None else projet
        if projet and not self.nom(projet):
            raise ValueError("projet inconnu")
        etat = etat or (AVANCEMENT[0] if genre == "tache" else ETATS[0])
        with self.verrou:
            for x in self.lignes(projet):  # déjà connu
                if simple(x["texte"]) == simple(texte) and (x["genre"] == "tache") == (genre == "tache") and x["etat"] != "faite":
                    if etat == ETATS[0] and x["etat"] in ETATS[1:]:  # vous le dites vous-même : ce n'est plus une supposition
                        self.modifier(x["id"], etat=etat, source=source)
                    return self.ligne(x["id"])
            return self.ligne(self._faire((
                "INSERT INTO infos(projet, genre, texte, etat, source, adresse, cree, modifie) VALUES(?,?,?,?,?,?,?,?)",
                (projet, genre, texte, etat, source, adresse, _ici(), _ici()))))

    def modifier(self, ident: int, **champs) -> bool:
        x = self.ligne(ident)
        champs = {k: " ".join(str(v).split())[:500] for k, v in champs.items() if k in ("texte", "etat", "source", "adresse", "detail", "genre") and v is not None}
        if not x or not champs or champs.get("texte") == "":
            return False
        if "etat" in champs and champs["etat"] not in (AVANCEMENT if x["genre"] == "tache" else ETATS):
            raise ValueError("état inconnu")
        if "genre" in champs and (champs["genre"] not in GENRES or "tache" in (champs["genre"], x["genre"])):
            raise ValueError("genre inconnu")
        if champs.get("etat", "bloquée") != "bloquée":
            champs["detail"] = ""  # la raison du blocage ne vaut plus
        champs["modifie"] = _ici()
        self._faire((f"UPDATE infos SET {', '.join(k + '=?' for k in champs)} WHERE id=?", [*champs.values(), int(ident)]))
        return True

    def oublier(self, ident: int) -> bool:
        if not self.ligne(ident):
            return False
        self._faire(("DELETE FROM infos WHERE id=?", (int(ident),)))
        return True

    # --- retour en arrière
    def etat_actuel(self, lignes: list[dict]) -> list[dict]:
        return [y for x in lignes if "genre" in x and (y := self.ligne(x["id"]))]

    def remettre(self, lignes: list[dict]) -> int:
        """Remet des lignes effacées ou changées telles qu'elles étaient. Rend le nombre de lignes réellement remises."""
        anciennes = [x for x in lignes if "genre" not in x]  # copie faite avant l'arrivée des projets
        for x in anciennes:
            self.ajouter(x["texte"], "fait", 0)
        if anciennes:
            return len(anciennes)
        existants = {0, *(p["id"] for p in self.projets())}
        retour = [x for x in lignes if self.ligne(x["id"]) != x]
        if retour:
            self._faire(*((f"INSERT OR REPLACE INTO infos({', '.join(COLONNES)}) VALUES({', '.join('?' * len(COLONNES))})",
                           [x[k] if k != "projet" or x[k] in existants else 0 for k in COLONNES]) for x in retour))
        return len(retour)

    def remettre_projet(self, projet: dict, lignes: list[dict]) -> int:
        if self.nom(projet["id"]):
            return 0
        self._faire(("INSERT INTO projets(id, nom, cree, vu) VALUES(?,?,?,?)", [projet[k] for k in ("id", "nom", "cree", "vu")]))
        return 1 + self.remettre(lignes)

    # --- ce que l'IA lit
    def chercher(self, texte: str, projets: tuple[int, ...] | None = None, combien: int = 8) -> list[dict]:
        """Les lignes les plus proches de ces mots ; projets=None cherche partout."""
        m = [re.sub(r"[^a-z0-9]", "", x)[:5] for x in mots(texte)]
        m = [x for x in m if len(x) > 2 or x.isdigit()][:12]
        if not m:
            return []
        filtre = "" if projets is None else f" WHERE projet IN ({', '.join(str(int(p)) for p in projets)})"
        m = [f" {x} " if x.isdigit() else f" {x}" for x in m]  # « 3 » n'est pas « 39 », mais « bann » trouve « bannir »
        lignes = [(x, " " + re.sub(r"[^a-z0-9]+", " ", simple(x["texte"])) + " ") for x in self._lire("SELECT * FROM infos" + filtre + " ORDER BY id DESC")]
        poids = {mot: 1 / (1 + sum(mot in t for _, t in lignes)) for mot in m}  # un mot rare compte plus qu'un mot courant
        notes = [(sum(p for mot, p in poids.items() if mot in t), x) for x, t in lignes]
        return [x for n, x in sorted(notes, key=lambda nx: (nx[1]["etat"] == "dépassé", -nx[0])) if n][:combien]

    @staticmethod
    def dire(x: dict, dates: bool = False) -> str:
        """Une ligne pour l'IA : numéro, état s'il compte, texte."""
        notes = [x["etat"]] if x["genre"] == "tache" or x["etat"] != ETATS[0] else []
        if x["detail"]:
            notes.append("raison : " + x["detail"])
        if x["source"] not in ("vous", "Jarvis"):
            notes.append("source : " + x["source"])
        if dates or x["genre"] in ("decision", "probleme"):
            notes.append("le " + _jour(x["cree"]))
        return f"- n°{x['id']} : {x['texte']}" + (f" ({', '.join(notes)})" if notes else "")

    def general(self) -> tuple[str, set[int]]:
        """Ce que Jarvis sait de vous. Rend aussi les numéros montrés."""
        tous = [x for x in self.lignes(0) if x["etat"] != "dépassé" and x["etat"] != "faite"]
        gardes, place = [], PLACE_GENERAL
        for x in reversed(tous):  # les plus récents d'abord
            l = self.dire(x)
            if len(l) > place:
                break
            gardes.append((x["id"], l))
            place -= len(l) + 1
        gardes.reverse()
        reste = len(tous) - len(gardes)
        return ("\n".join(l for _, l in gardes) or "- (rien encore)") + (
            f"\n- (et {reste} autres : outil chercher_memoire)" if reste else ""), {i for i, _ in gardes}

    def fiche(self, projet: int, complete: bool = False) -> tuple[str, set[int]]:
        """Le résumé d'un projet : objectif, avancement, puis les notes par genre. Rend aussi les numéros montrés."""
        lignes = self.lignes(projet)
        taches = [x for x in lignes if x["genre"] == "tache"]
        faites = [x for x in taches if x["etat"] == "faite"]
        rang = {"en cours": 0, "bloquée": 1, "à faire": 2}
        reste = sorted((x for x in taches if x["etat"] != "faite"), key=lambda x: (rang[x["etat"]], x["id"]))
        place, montres, morceaux = PLACE_COMPLETE if complete else PLACE_FICHE, set(), [f"Projet ouvert : {self.nom(projet)}."]
        manque = 0

        def bloc(titre: str, xs: list[dict]) -> None:
            nonlocal place, manque
            garde = []
            for x in xs:
                l = self.dire(x)
                if len(l) > place:
                    manque += 1
                    continue
                place -= len(l) + 1
                garde.append(l)
                montres.add(x["id"])
            if garde:
                morceaux.append(titre + " :\n" + "\n".join(garde))
        bloc("Objectif", [x for x in lignes if x["genre"] == "objectif" and x["etat"] != "dépassé"])
        if taches:
            bloc(f"Tâches ({len(faites)} faites sur {len(taches)})", reste if complete else reste[:12])
            manque += 0 if complete else max(0, len(reste) - 12)
            bloc("Dernières tâches faites", list(reversed(faites)) if complete else list(reversed(faites))[:3])
        for genre, titre in GENRES.items():
            if genre not in ("objectif", "tache"):
                bloc(titre, [x for x in reversed(lignes) if x["genre"] == genre and (complete or x["etat"] != "dépassé")])
        if len(morceaux) == 1:
            morceaux.append("Rien de noté pour l'instant.")
        if manque:
            morceaux.append(f"(et {manque} autres lignes : outil chercher_memoire)")
        return "\n".join(morceaux), montres

    def resume(self) -> dict | None:
        """Pour le tableau de bord : le projet ouvert et ses prochaines tâches."""
        p = self.actif()
        if not p:
            return None
        t = [x for x in self.lignes(p) if x["genre"] == "tache"]
        rang = {"en cours": 0, "bloquée": 1, "à faire": 2}
        suite = sorted((x for x in t if x["etat"] != "faite"), key=lambda x: (rang[x["etat"]], x["id"]))[:3]
        return {"id": p, "nom": self.nom(p), "taches": len(t), "faites": sum(x["etat"] == "faite" for x in t),
                "suite": [{"texte": x["texte"], "etat": x["etat"]} for x in suite]}
