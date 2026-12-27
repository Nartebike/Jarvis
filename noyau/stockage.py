"""Réglages, rappels et conversations : de simples fichiers JSON dans ~/.jarvis. La mémoire est dans memoire.py."""
from __future__ import annotations

import copy
import json
import os
import secrets
import threading
from datetime import date, datetime
from pathlib import Path

from . import coffre
from .memoire import Memoire

DEFAUT = {
    "prenom": "",
    "fournisseur": "",
    "cles": {},
    "modeles": {},
    "limite_tokens_jour": 300_000,
    "voix": "",
    "effet": False,
    "maj_auto": True,
}


class Stockage:
    def __init__(self, dossier: Path | None = None):
        self.dossier = Path(dossier or os.environ.get("JARVIS_HOME") or Path.home() / ".jarvis")
        self.dossier.mkdir(parents=True, exist_ok=True)
        self.verrou = threading.RLock()
        self.prevenir = lambda: None  # appelé à chaque changement, pour mettre la fenêtre à jour
        if any(not c.startswith(coffre.MARQUE) for c in self.lire("reglages", {}).get("cles", {}).values()):
            self.ecrire_reglages(self.reglages())  # clés d'une ancienne version, encore en clair
        self.memoire = Memoire(self.dossier / "memoire.db", lambda: self.prevenir())
        if anciens := self.lire("memoire", []):  # souvenirs d'une ancienne version : ils passent dans la base
            for x in anciens:
                self.memoire.ajouter(x["texte"], "fait", 0)
            connus = {x["texte"].lower() for x in self.memoire.lignes(0)}
            if all(" ".join(x["texte"].split()).lower() in connus for x in anciens):
                (self.dossier / "memoire.json").unlink()

    def lire(self, nom: str, defaut):
        chemin = self.dossier / f"{nom}.json"
        with self.verrou:
            if not chemin.exists():
                return defaut
            try:
                return json.loads(chemin.read_text("utf-8"))
            except ValueError:
                # On garde le fichier abîmé au lieu de l'écraser.
                chemin.replace(chemin.with_suffix(".abime"))
                return defaut

    def ecrire(self, nom: str, valeur) -> None:
        chemin = self.dossier / f"{nom}.json"
        tmp = chemin.with_suffix(".tmp")
        with self.verrou:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(valeur, f, ensure_ascii=False, indent=2)
            os.replace(tmp, chemin)
        self.prevenir()

    # --- réglages
    def reglages(self) -> dict:
        r = {**copy.deepcopy(DEFAUT), **self.lire("reglages", {})}
        for f, c in list(r["cles"].items()):
            r["cles"][f] = coffre.ouvrir(c)
            if not r["cles"][f]:  # dossier copié d'un autre PC : la clé est à recoller
                del r["cles"][f]
                r["modeles"].pop(f, None)
        return r

    def ecrire_reglages(self, r: dict) -> None:
        self.ecrire("reglages", {**r, "cles": {f: coffre.fermer(c) for f, c in r["cles"].items()}})

    def jeton(self) -> str:
        with self.verrou:
            j = self.lire("jeton", "")
            if not j:
                j = secrets.token_urlsafe(32)
                self.ecrire("jeton", j)
            return j

    # --- rappels
    def rappels(self) -> list[dict]:
        return self.lire("rappels", [])

    def ajouter_rappel(self, quand: datetime, texte: str) -> dict:
        with self.verrou:
            tous = self.rappels()
            r = {
                "id": max((x["id"] for x in tous), default=0) + 1,
                "quand": quand.isoformat(timespec="seconds"),
                "texte": texte.strip()[:300],
            }
            self.ecrire("rappels", sorted(tous + [r], key=lambda x: x["quand"]))
            return r

    def supprimer_rappel(self, ident: int) -> bool:
        with self.verrou:
            tous = self.rappels()
            reste = [x for x in tous if x["id"] != ident]
            self.ecrire("rappels", reste)
            return len(reste) < len(tous)

    def rappels_echus(self) -> list[dict]:
        """Rend les rappels arrivés à l'heure et les retire de la liste."""
        with self.verrou:
            tous = self.rappels()
            maintenant = datetime.now().isoformat(timespec="seconds")
            echus = [x for x in tous if x["quand"] <= maintenant]
            if echus:
                self.ecrire("rappels", [x for x in tous if x["quand"] > maintenant])
            return echus

    # --- conversations : une par projet, pour ne rien mélanger
    def nom_conversation(self, projet: int | None = None) -> str:
        p = self.memoire.actif() if projet is None else projet
        return f"conversation-{p}" if p else "conversation"

    def conversation(self) -> list[dict]:
        return self.lire(self.nom_conversation(), [])

    def ajouter_echange(self, question: str, reponse: str, actions: list[dict] | None = None, sources: list[dict] | None = None,
                        photos: list[str] | None = None) -> None:
        with self.verrou:
            c = self.conversation() + [
                {"role": "user", "content": question, **({"photos": photos} if photos else {})},
                {"role": "assistant", "content": reponse, **({"actions": actions} if actions else {}), **({"sources": sources} if sources else {})},
            ]
            # On oublie par paquets : retirer un échange à chaque fois obligerait l'IA à tout relire à chaque question.
            self.ecrire(self.nom_conversation(), c[-16:] if len(c) > 32 else c)

    def remettre(self, nom: str, perdus: list[dict]) -> int:
        """Rend les rappels ou la conversation effacés, sans toucher à ce qui a été ajouté depuis."""
        with self.verrou:
            tous = self.lire(nom, [])
            maintenant, numero = datetime.now().isoformat(), max((x.get("id", 0) for x in tous + perdus), default=0)
            retour = [x for x in perdus if x not in tous and x.get("quand", "9") > maintenant]
            for x in retour:
                if any(x.get("id") == y.get("id") for y in tous if "id" in y):
                    x["id"] = numero = numero + 1
            if retour:
                self.ecrire(nom, (retour + tous)[-32:] if nom.startswith("conversation") else sorted(tous + retour, key=lambda x: x["quand"]))
            return len(retour)

    # --- un projet entier : sa fiche, ses notes et sa conversation
    def projet_entier(self, projet: int) -> dict:
        return {"projet": next(p for p in self.memoire.projets() if p["id"] == projet), "lignes": self.memoire.lignes(projet),
                "conversation": self.lire(self.nom_conversation(projet), [])}

    def supprimer_projet(self, projet: int) -> None:
        self.memoire.supprimer_projet(projet)
        (self.dossier / f"{self.nom_conversation(projet)}.json").unlink(missing_ok=True)

    def remettre_projet(self, d: dict) -> int:
        n = self.memoire.remettre_projet(d["projet"], d["lignes"])
        if n and d["conversation"]:
            self.ecrire(self.nom_conversation(d["projet"]["id"]), d["conversation"])
        return n

    # --- consommation
    def tokens_du_jour(self) -> int:
        c = self.lire("consommation", {})
        return c.get("tokens", 0) if c.get("jour") == date.today().isoformat() else 0

    def compter(self, tokens: int) -> None:
        with self.verrou:
            self.ecrire(
                "consommation",
                {"jour": date.today().isoformat(), "tokens": self.tokens_du_jour() + tokens},
            )
