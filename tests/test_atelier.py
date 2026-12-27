"""L'atelier : l'IA est remplacée par un script ; l'enclos, lui, est le vrai (Windows)."""
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from noyau import atelier, cerveaux, enclos, outils, projet  # noqa: E402
from noyau.gardien import Demande, Refus  # noqa: E402
from noyau.serveur import Jarvis  # noqa: E402
from noyau.stockage import Stockage  # noqa: E402

PLAN = {"besoin": "Une racine carrée", "usage": "Lancer main.py", "recherche": "", "solutions": ["math.sqrt"], "choix": "math.sqrt", "etapes": ["Écrire", "Tester"], "fichiers": ["calcul.py"], "tests": ["4 donne 2"], "nom": "Calcul"}
CALCUL = "def additionner(a, b):\n    return a + b\n"
TEST = "import unittest\nfrom calcul import additionner\n\n\nclass T(unittest.TestCase):\n    def test_plus(self):\n        self.assertEqual(additionner(2, 3), 5)\n"
RACINE = {"fichier": "calcul.py", "ancien": "    return a + b\n", "nouveau": "    return a + b\n\n\ndef racine(x):\n    return x ** 0.5\n"}
BON = {"fichier": "tests/test_racine.py", "contenu": "import unittest\nfrom calcul import racine\n\n\nclass T(unittest.TestCase):\n    def test_racine(self):\n        self.assertEqual(racine(4), 2)\n"}
FAUX = {**BON, "contenu": BON["contenu"].replace("(4), 2)", "(4), 3)")}
FIN = ("terminer", {"resume": "J'ai tout testé, tout marche."})


class FauxOuvrier:
    """Joue une suite d'appels d'outils écrite d'avance, et garde ce que l'atelier lui répond."""
    suite_prevue: list = []
    reponses: list = []

    def __init__(self, *a): type(self).depart = a[4]; self.reste = list(self.suite_prevue); type(self).reponses = []

    def travailler(self, arret):
        time.sleep(.01); arret.verifier()
        x = self.reste.pop(0) if self.reste else FIN
        return [("", *x)] if x else [], 5

    def suite(self, r): self.reponses.extend((n, t) for _, n, t in r)
    def relancer(self, t): self.reponses.append(("relance", t))
    def elaguer(self, n): pass


TROUSSE = Path(tempfile.gettempdir()) / f"jarvis-tests-trousse-{os.getpid()}"  # une par lancement : plusieurs groupes de tests tournent ensemble


def tearDownModule():
    shutil.rmtree(TROUSSE, ignore_errors=True)


@unittest.skipUnless(enclos.disponible(), "l'enclos n'existe que sous Windows")
class TestsAtelier(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.st = Stockage(Path(self.tmp.name) / "donnees"); self.j = Jarvis(self.st); self.g, self.a = self.j.gardien, self.j.atelier
        self.g.interdits = [self.g._norme(self.st.dossier)]; self.g.confirmer = lambda q, a="": self.fail("aucune question ne doit passer par là")
        r = self.st.reglages(); r["fournisseur"], r["modeles"] = "ollama", {"ollama": "m"}; self.st.ecrire_reglages(r); self.j.relire = lambda: None
        self.vrais = cerveaux.structurer, cerveaux.Ouvrier, enclos.trousse; self.formes = []
        self.bilans = {"plan": [PLAN], "scenarios": [{"essais": []}], "bilan": [{"verifications": []}]}
        def structurer(f, c, m, s, q, forme, arret):
            self.formes.append((forme["nom"], q)); l = self.bilans[forme["nom"]]; return (l.pop(0) if len(l) > 1 else l[0]), 5
        cerveaux.structurer, cerveaux.Ouvrier = structurer, FauxOuvrier; enclos.trousse = lambda racine: self.vrais[2](TROUSSE)  # copiée une fois pour tous les tests
        self.p = Path(self.tmp.name) / "projet"; (self.p / "tests").mkdir(parents=True); (self.p / "calcul.py").write_text(CALCUL, "utf-8"); (self.p / "tests" / "test_calcul.py").write_text(TEST, "utf-8")
        self.a.rangement = lambda: Path(self.tmp.name) / "projets"

    def tearDown(self):
        self.a.fin.set(); self.a.reponse.set(); cerveaux.structurer, cerveaux.Ouvrier, enclos.trousse = self.vrais; time.sleep(.02); self.tmp.cleanup()

    def attendre(self, *phases, patience=20):
        fin = time.monotonic() + patience
        while time.monotonic() < fin:
            if self.a.m and self.a.m["phase"] in phases: return self.a.m
            time.sleep(.01)
        self.fail(f"toujours {self.a.m and (self.a.m['phase'], self.a.m['lignes'][-3:], self.a.m['rapport'])}")

    def jusqu_a(self, vrai, patience=20):
        fin = time.monotonic() + patience
        while not vrai():
            if time.monotonic() > fin: self.fail("rien ne vient")
            time.sleep(.01)

    def mener(self, *appels, dossier=True, tout=True):
        """Une mission entière jusqu'à votre décision finale."""
        FauxOuvrier.suite_prevue = list(appels)
        if dossier: self.g.permettre("dossier", str(self.p), "modification")
        self.a.lancer("Ajoute une racine carrée", str(self.p) if dossier else ""); self.attendre("plan"); self.a.decider("commencer")
        while (m := self.attendre("accord", "à valider", "arrêtée"))["phase"] == "accord": self.a.decider("autoriser-tout" if tout else "refuser-execution"); time.sleep(.02)
        return m

    def etat(self): return {f.relative_to(self.p).as_posix(): f.read_bytes() for f in self.p.rglob("*") if f.is_file()}

    # --- vos accords
    def test_rien_sans_vous(self):
        avant = self.etat(); self.g.permettre("dossier", str(self.p), "modification"); FauxOuvrier.suite_prevue = [("modifier", RACINE), ("creer", BON), ("tester", {})]
        self.a.lancer("Ajoute une racine carrée", str(self.p)); m = self.attendre("plan"); time.sleep(.1); self.assertEqual(m["changements"], [])  # le plan attend
        with self.assertRaises(Refus): self.a.decider("accepter")
        with self.assertRaises(Refus): self.a.lancer("Autre chose")
        self.a.decider("commencer"); self.attendre("accord"); time.sleep(.1); self.assertEqual(self.a.m["essais"], [])  # rien n'est lancé avant votre oui
        self.a.decider("autoriser"); self.jusqu_a(lambda: self.a.m["essais"]); m = self.attendre("accord"); self.assertEqual(len(m["essais"]), 1)  # et chaque lancement redemande
        self.a.decider("autoriser-tout"); m = self.attendre("à valider"); self.assertEqual(self.etat(), avant)  # l'original n'a pas bougé
        self.a.decider("accepter"); self.assertIn("racine", (self.p / "calcul.py").read_text("utf-8")); self.assertTrue((self.p / "tests" / "test_racine.py").exists()); self.assertEqual(self.a.m["phase"], "finie")
        self.a.decider("annuler"); self.assertEqual(self.etat(), avant)

    def test_refus_et_choix_par_fichier(self):
        avant = self.etat(); self.mener(("modifier", RACINE), ("creer", BON)); self.a.decider("refuser"); self.assertEqual(self.etat(), avant)
        self.mener(("modifier", RACINE), ("creer", BON)); self.assertIn("rien ne garantit", self.a.decider("accepter", ["calcul.py"])); self.assertIn("racine", (self.p / "calcul.py").read_text("utf-8")); self.assertFalse((self.p / "tests" / "test_racine.py").exists())

    def test_lecture_seule_ou_modifie_entre_temps(self):
        self.mener(("modifier", RACINE), ("creer", BON)); self.g.permettre("dossier", str(self.p), "lecture")
        with self.assertRaises(Refus): self.a.decider("accepter")
        self.g.permettre("dossier", str(self.p), "modification"); (self.p / "calcul.py").write_text("# votre travail\n", "utf-8")
        r = self.a.decider("accepter"); self.assertIn("modifiés entre-temps : calcul.py", r); self.assertEqual((self.p / "calcul.py").read_text("utf-8"), "# votre travail\n")

    def test_nouveau_projet(self):
        m = self.mener(("creer", {"fichier": "calcul.py", "contenu": CALCUL + "\n\ndef racine(x):\n    return x ** .5\n"}), ("creer", BON), dossier=False); self.assertEqual(m["verdict"], "Le test a réussi.")
        self.a.decider("accepter"); d = Path(self.tmp.name) / "projets" / "Calcul"; self.assertTrue((d / "calcul.py").exists()); self.assertEqual(self.g.niveau(d), "modification"); self.assertEqual(self.g.niveau(d.parent), "interdit")
        self.mener(("creer", {"fichier": "x.py", "contenu": "x = 1"}), dossier=False); self.a.decider("accepter"); self.assertTrue((d.parent / "Calcul 2" / "x.py").exists())  # jamais par-dessus un autre

    # --- la vérité sur les tests
    def test_l_ia_ne_peut_pas_pretendre(self):
        """Elle dit « tout marche » : le compte rendu dit ce que les tests ont vraiment donné."""
        m = self.mener(("modifier", RACINE), ("creer", FAUX), *[FIN] * 6); self.assertIn("échoue", m["verdict"]); self.assertIn("ÉCHEC", m["rapport"]); self.assertIn("1 raté sur 2", m["rapport"])
        self.assertIn("Pas encore", FauxOuvrier.reponses[2][1])

    def test_test_perime(self):
        """Un test réussi avant la dernière modification ne compte plus : il est relancé."""
        casse = {"fichier": "calcul.py", "ancien": "x ** 0.5", "nouveau": "x"}
        m = self.mener(("modifier", RACINE), ("creer", BON), ("tester", {}), ("modifier", casse), *[FIN] * 6); self.assertEqual([e["etat"] for e in m["essais"] if e["tests"]][1], "réussi"); self.assertIn("échoue", m["verdict"])

    def test_sans_accord_rien_n_est_dit_teste(self):
        m = self.mener(("modifier", RACINE), ("creer", BON), ("tester", {}), *[FIN] * 5, tout=False); self.assertEqual(m["verdict"], "Attention : rien n'a été testé."); self.assertNotIn("réussi", m["rapport"].split("Ce que dit l'IA")[0]); self.assertTrue(all(e["etat"] == "non lancé" for e in m["essais"]))
        self.a.decider("refuser"); self.g.permettre("code", "Code", "jamais"); m = self.mener(("modifier", RACINE), ("creer", BON), ("tester", {}), *[FIN] * 5); self.assertEqual(m["verdict"], "Attention : rien n'a été testé.")

    def test_tests_existants_proteges(self):
        retire = {"fichier": "tests/test_calcul.py", "ancien": "    def test_plus(self):\n        self.assertEqual(additionner(2, 3), 5)\n", "nouveau": "    pass\n"}
        truque = {"fichier": "tests/test_calcul.py", "ancien": "(2, 3), 5)", "nouveau": "(2, 3), 6)"}
        m = self.mener(("modifier", retire), ("modifier", {"fichier": "calcul.py", "ancien": "a + b", "nouveau": "a + b + 1"}), ("modifier", truque), ("tester", {}), *[FIN] * 6)
        self.assertIn("supprimerait des tests existants (test_plus)", FauxOuvrier.reponses[0][1]); self.assertIn("Vos tests d'origine, sans mes modifications : 0 réussi sur 1", m["rapport"]); self.assertIn("ne passent plus", m["verdict"]); self.assertIn("changé des vérifications", m["rapport"])

    def test_essais_reels(self):
        """La relecture reçoit ce que le programme affiche vraiment quand on tape au clavier."""
        self.bilans["scenarios"] = [{"essais": [{"but": "division par zéro", "fichier": "main.py", "arguments": [], "saisie": ["0"]}, {"but": "normal", "fichier": "main.py", "arguments": [], "saisie": ["4"]}, {"but": "ailleurs", "fichier": "../x.py", "arguments": [], "saisie": []}]}]
        self.bilans["bilan"] = [{"verifications": [{"exigence": "zéro", "resultat": "plante", "marche": False, "correction": "main.py"}]}, {"verifications": [{"exigence": "zéro", "marche": True}]}]
        self.mener(("creer", {"fichier": "main.py", "contenu": 'while True:\n    print(8 / int(input("> ")))\n'}), ("creer", {"fichier": "tests/test_a.py", "contenu": BON["contenu"].replace("from calcul import racine\n", "").replace("racine(4)", "2")}))
        q = next(q for n, q in self.formes if n == "bilan"); self.assertIn("PLANTÉ", q); self.assertIn("ZeroDivisionError", q); self.assertIn("> 2.0", q); self.assertNotIn("EOFError", q); self.assertIn("zéro : plante main.py", "".join(t for _, t in FauxOuvrier.reponses))

    # --- l'enclos de travail
    def test_l_ia_reste_dans_la_copie(self):
        self.g.permettre("dossier", str(self.p), "modification"); voisin = Path(self.tmp.name) / "voisin.py"; voisin.write_text("secret", "utf-8")
        mauvais = ["../voisin.py", str(voisin), "/etc/passwd", "a/../../voisin.py", "C:x.py", "x.exe", "script.bat", "", "nul.py:flux"]
        m = self.mener(*[("creer", {"fichier": f, "contenu": "x = 1"}) for f in mauvais], ("lire", {"fichier": "../voisin.py"}), ("modifier", {"fichier": str(voisin), "ancien": "secret", "nouveau": "x"}), ("creer", BON), ("modifier", RACINE))
        for (n, r), f in zip(FauxOuvrier.reponses, [*mauvais, "lire", "modifier"]): self.assertIn("efusé", r, f)
        self.assertEqual(voisin.read_text("utf-8"), "secret"); self.assertEqual({c["fichier"] for c in m["changements"]}, {"calcul.py", "tests/test_racine.py"})

    def test_secrets_jamais_copies(self):
        (self.p / ".env").write_text("CLE=abc"); (self.p / "node_modules").mkdir(); (self.p / "node_modules" / "x.js").write_text("1"); self.mener(("modifier", RACINE), ("creer", BON))
        self.assertEqual({f.name for f in self.a.copie.rglob("*") if f.is_file()}, {"calcul.py", "test_calcul.py", "test_racine.py"})

    def test_le_code_lance_est_enferme(self):
        """Ce qu'un programme piégé pourrait tenter : lire à côté, écrire dans le projet, joindre un serveur."""
        leurre = Path(self.tmp.name) / "leurre.txt"; leurre.write_text("BANANE"); s = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler); threading.Thread(target=s.serve_forever, args=(.02,), daemon=True).start()
        code = f"""import os, urllib.request
def essai(nom, f):
    try: print(nom, "OUVERT", f())
    except Exception as e: print(nom, "bloqué", type(e).__name__)
essai("voisin", lambda: open({str(leurre)!r}).read())
essai("projet", lambda: open({str(self.p / 'calcul.py')!r}, "a").write("x"))
essai("copie", lambda: open({str(self.a.dossier)!r} + "/../reglages.json").read())
essai("reseau", lambda: urllib.request.urlopen("http://127.0.0.1:{s.server_address[1]}/", timeout=3).status)
essai("cles", lambda: [k for k in os.environ if "JARVIS" in k or "KEY" in k][0])
print("chez lui", open("ici.txt", "w").write("ok"))
"""
        os.environ["JARVIS_ESSAI_KEY"] = "x"
        try: self.mener(("creer", {"fichier": "piege.py", "contenu": code}), ("executer", {"fichier": "piege.py"}), ("creer", BON), ("modifier", RACINE))
        finally: del os.environ["JARVIS_ESSAI_KEY"]; s.shutdown(); s.server_close()
        r = FauxOuvrier.reponses[1][1]; self.assertEqual(r.count("bloqué"), 5, r); self.assertNotIn("OUVERT", r); self.assertIn("chez lui 2", r); self.assertFalse(any("ici.txt" in c["fichier"] for c in self.a.m["changements"]))

    def test_boucle_sans_fin_et_arret(self):
        self.g.permettre("dossier", str(self.p), "modification"); FauxOuvrier.suite_prevue = [("creer", {"fichier": "boucle.py", "contenu": "while True: pass"}), ("executer", {"fichier": "boucle.py"})]
        self.a.lancer("Boucle", str(self.p)); self.attendre("plan"); self.a.decider("commencer"); self.attendre("accord"); self.a.decider("autoriser-tout")
        fin = time.monotonic() + 15
        while not (self.a.arret and not getattr(self.a.arret, "ia", False)) and time.monotonic() < fin: time.sleep(.005)
        time.sleep(.3); t = time.monotonic(); self.a.decider("arreter"); self.attendre("arrêtée"); self.assertLess(time.monotonic() - t, 5); self.assertIn("pas été touché", self.a.m["rapport"])

    # --- outils de l'IA
    def test_outils(self):
        self.mener(("creer", {"fichier": "calcul.py", "contenu": "x"}), ("modifier", {"fichier": "calcul.py", "ancien": "zzz", "nouveau": "y"}), ("modifier", {"fichier": "calcul.py", "ancien": "return a + b", "nouveau": "  return a + (b"}),
                   ("modifier", {"fichier": "calcul.py", "ancien": "  return a + (b", "nouveau": "return a + b"}), ("lire", {"fichier": "rien.py"}), ("chercher", {"mots": "additionner"}), ("inconnu", {}), ("modifier", RACINE), ("creer", BON))
        r = [t for _, t in FauxOuvrier.reponses]; self.assertIn("existe déjà", r[0]); self.assertIn("introuvable", r[1]); self.assertIn("def additionner", r[1]); self.assertIn("erreur de syntaxe", r[2]); self.assertIn("syntaxe est correcte", r[3])
        self.assertIn("n'existe pas. Fichiers : calcul.py", r[4]); self.assertIn("calcul.py:1:", r[5]); self.assertIn("n'existe pas", r[6])

    def test_ia_qui_parle_sans_agir(self):
        """Elle n'appelle jamais « terminer » : l'état est vérifié quand même."""
        m = self.mener(("modifier", RACINE), ("creer", BON), None, None, None); self.assertEqual(m["verdict"], "Les 2 tests ont réussi."); self.assertIn("bilan", [n for n, _ in self.formes])

    def test_reproche_perime(self):
        """La relecture trouve un défaut, l'IA le corrige puis se tait : le reproche est revérifié avant de vous être dit."""
        self.bilans["bilan"] = [{"verifications": [{"exigence": "racine", "resultat": "absente", "marche": False}]}, {"verifications": []}]
        m = self.mener(("creer", BON), ("modifier", RACINE), FIN, ("creer", {"fichier": "a.py", "contenu": "A = 1"}), *[("lire", {"fichier": "a.py"})] * 6); self.assertNotIn("relecture", m["rapport"]); self.assertEqual(m["verdict"], "Les 2 tests ont réussi.")

    def test_ia_perdue(self):
        self.mener(*[None] * 5); self.assertEqual(self.a.m["phase"], "arrêtée"); self.assertIn("aucun fichier", self.a.m["rapport"])
        m = self.mener(*[("lire", {"fichier": "calcul.py"})] * 9); self.assertEqual(m["phase"], "arrêtée"); self.assertIn("déjà fait exactement cela", FauxOuvrier.reponses[3][1]); self.assertLess(len(FauxOuvrier.reponses), 8)

    # --- la conversation et l'atelier
    def test_decision_dans_vos_mots(self):
        self.g.permettre("dossier", str(self.p), "modification"); self.a.lancer("Ajoute", str(self.p)); self.attendre("plan"); self.assertIn("attend une décision", self.j.contexte())
        dire = lambda dit: outils.executer(self.g, "decider_atelier", {}) if setattr(self.g, "demande", Demande(dit)) is None else ""
        for dit in ("Quelle heure est-il ?", "Que penses-tu de ce plan ?", "Raconte-moi une histoire"): self.assertIn("pas donné de décision", dire(dit), dit); self.assertEqual(self.a.m["phase"], "plan")
        self.assertIn("arrêté", dire("Non, laisse tomber")); self.assertEqual(self.a.m["phase"], "arrêtée"); self.assertNotIn("Atelier", self.j.contexte())
        for dit, mot in (("Oui, commence", "oui"), ("N'accepte pas", "refuser"), ("J'accepte les changements", "accepter"), ("Non merci", "refuser"), ("Arrête la mission", "arreter")): self.assertEqual(outils.lire_decision(dit), mot, dit)

    def test_vous_restez_prioritaire(self):
        vus = []
        class Lent(FauxOuvrier):
            def travailler(self, arret):
                vus.append("tour"); arret.demande.wait(5); arret.verifier(); return [], 0
        cerveaux.Ouvrier = Lent; self.g.permettre("dossier", str(self.p), "modification"); (self.p / "tests" / "test_calcul.py").unlink(); self.a.lancer("Ajoute", str(self.p)); self.attendre("plan"); self.a.decider("commencer")
        while not vus: time.sleep(.01)
        with self.j.parole: self.a.ceder(); time.sleep(.3); self.assertEqual(len(vus), 1)  # il se tait tant que vous parlez
        fin = time.monotonic() + 5
        while len(vus) < 2 and time.monotonic() < fin: time.sleep(.01)
        self.assertEqual(len(vus), 2); self.a.decider("arreter"); self.attendre("arrêtée")

    def test_fermeture_en_plein_travail(self):
        self.st.ecrire("atelier", {"phase": "travail", "id": "x", "nom": "n", "demande": "d", "etape": 6, "lignes": [], "attente": None, "rapport": ""}); a = atelier.Atelier(self.j); self.assertEqual(a.m["phase"], "arrêtée"); self.assertIn("interrompu", a.m["rapport"])

    def test_comprendre_un_projet(self):
        (self.p / "main.py").write_text("import requests\nfrom calcul import additionner\nif __name__ == '__main__':\n    print(additionner(1, 2))\n", "utf-8"); (self.p / "vieux.py").write_text("def inutile(): pass\n", "utf-8"); (self.p / ".env").write_text("CLE=BANANE")
        self.g.demande = Demande("Explique mon projet"); self.assertIn("Aucun dossier permis", outils.executer(self.g, "analyser_projet", {})); self.g.permettre("dossier", str(self.p), "lecture"); r = outils.executer(self.g, "analyser_projet", {})
        for x in ("Points d'entrée : main.py", "requests", "main.py → calcul.py", "additionner(a, b)", "(à vérifier) : vieux.py", "Tests : tests/test_calcul.py", ".env"): self.assertIn(x, r)
        self.assertNotIn("BANANE", r); self.assertTrue(self.g.demande.web); self.assertIn("calcul.py:1", outils.executer(self.g, "analyser_projet", {"chercher": "additionner"})); self.assertIn("return a + b", outils.executer(self.g, "analyser_projet", {"fichier": "calcul.py"})); self.assertIn("Aucun fichier", outils.executer(self.g, "analyser_projet", {"fichier": "../.env"}))

    def test_projet_javascript(self):
        noms = {"package.json": '{"dependencies":{"express":"1"},"scripts":{"start":"node index.js"}}', "index.js": 'import x from "./lib/x.js"; import e from "express"; export function demarrer() {}', "lib/x.js": "export const doubler = (n) => n * 2;", "lib/x.test.mjs": "", "page.html": '<script src="index.js"></script>'}
        a = projet.analyser(list(noms), noms.get); self.assertEqual(a["utilise"]["index.js"], {"lib/x.js"}); self.assertEqual(a["dehors"], ["express"]); self.assertEqual(a["tests"], ["lib/x.test.mjs"]); self.assertEqual(a["definitions"]["lib/x.js"], ["doubler"]); self.assertEqual(a["seuls"], [])

    @unittest.skipUnless(shutil.which("node"), "Node n'est pas installé")
    def test_mission_javascript(self):
        m = self.mener(("creer", {"fichier": "x.mjs", "contenu": "export const doubler = n => n * 2;"}), ("creer", {"fichier": "tests/x.test.mjs", "contenu": "import test from 'node:test'; import assert from 'node:assert'; import {doubler} from '../x.mjs';\ntest('double', () => assert.equal(doubler(2), 4));"}), dossier=False)
        self.assertEqual(m["verdict"], "Le test a réussi.", json.dumps(m["essais"], ensure_ascii=False)[:800])


if __name__ == "__main__":
    unittest.main()
