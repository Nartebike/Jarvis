"""Mémoire et projets : rien ne se mélange, rien ne se perd, et c'est le programme qui décide de ce qui est vérifié."""
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from noyau import memoire, outils  # noqa: E402
from noyau.gardien import Demande  # noqa: E402
from noyau.serveur import Jarvis, fabriquer  # noqa: E402
from noyau.stockage import Stockage  # noqa: E402


class TestsMemoire(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.dossier = Path(self.tmp.name); self.st = Stockage(self.dossier); self.m = self.st.memoire
        self.j = Jarvis(self.st); self.g = self.j.gardien; self.questions = []; self.reponse = True
        self.g.confirmer = lambda q, a="": self.questions.append(q) or self.reponse

    def tearDown(self): self.tmp.cleanup()

    def test_ecritures_au_hasard(self):
        """Ajouter, modifier, oublier, restaurer, dans le désordre : la mémoire reste saine et la recherche dit vrai."""
        import random
        h, m = random.Random(7), self.m; projets = [0, m.creer_projet("A"), m.creer_projet("B")]; attendu, copies = {}, []
        phrase = lambda: " ".join(h.choices("bot discord jeton bannir tomate arroser voyage italie train".split(), k=h.randint(1, 6)))
        for _ in range(150):
            g, i = h.random(), h.choice(list(attendu) or [0])
            if g < .4 or not attendu: x = m.ajouter(f"{phrase()} {h.randint(0, 9999)}", "fait", h.choice(projets)); attendu[x["id"]] = x
            elif g < .6: copies.append(m.ligne(i)); m.modifier(i, texte=phrase()); attendu[i] = m.ligne(i)
            elif g < .8: copies.append(m.ligne(i)); m.oublier(i); del attendu[i]
            elif copies: x = copies.pop(h.randrange(len(copies))); m.remettre([x]); attendu[x["id"]] = x
        self.assertEqual({x["id"]: x for p in projets for x in m.lignes(p)}, attendu)
        for mot in ("italie", "jeton"): self.assertEqual({x["id"] for x in m.chercher(mot, None, 999)}, {i for i, x in attendu.items() if mot in x["texte"]})
        with closing(sqlite3.connect(self.dossier / "memoire.db")) as c: self.assertEqual(c.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_recherche_mot_rare_d_abord(self):
        for t in ("Le bot parle français", "Le bot est en Python", "Le bot bannit les spammeurs"): self.m.ajouter(t)
        self.m.modifier(self.m.ajouter("Ancien : le bot bannit à la main")["id"], etat="dépassé")
        r = [x["texte"] for x in self.m.chercher("que fait le bot quand il doit bannir")]; self.assertEqual((r[0], r[-1]), ("Le bot bannit les spammeurs", "Ancien : le bot bannit à la main"))
        self.assertEqual(self.m.chercher("jardinage"), []); self.assertEqual(self.m.chercher("de la"), [])

    def test_demandes_tordues(self):
        api = self.serveur(); p = self.m.creer_projet("Bot"); self.m.ajouter("Garder", "fait", p); avant = (self.m.projets(), self.m.lignes(p), self.m.lignes(0))
        for chemin, d in (("/api/info", {"id": 999, "texte": "a"}), ("/api/info", {"id": "1 OR 1=1", "texte": "a"}), ("/api/info", {"texte": "a", "genre": "decision", "projet": 999}), ("/api/info", {"texte": ""}), ("/api/info", [1, 2]),
                          ("/api/info", {"id": 10 ** 30, "texte": "a"}), ("/api/projet", {"id": 999}), ("/api/projet", {"nom": ""}), ("/api/projet", {}), ("/api/supprimer-projet", {"id": "x; DROP TABLE infos"}), ("/api/oublier", {})):
            with self.subTest(chemin + str(d)): self.assertIn(api(chemin, d)[0], (400, 409))
        for n in (0, -1, 999): api("/api/supprimer-projet", {"id": n})
        self.assertEqual((self.m.projets(), self.m.lignes(p), self.m.lignes(0)), avant)

    def dire(self, texte, nom, /, **args):
        """Ce que fait Jarvis quand vous dites « texte » et que l'IA choisit l'action « nom »."""
        self.g.demande = Demande(texte); return outils.executer(self.g, nom, args)

    def serveur(self):
        s = fabriquer(self.j, 0); threading.Thread(target=s.serve_forever, args=(.02,), daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        base = f"http://127.0.0.1:{s.server_address[1]}"
        def api(chemin, corps=None, cookie=f"jarvis={self.st.jeton()}"):
            r = urllib.request.Request(base + chemin, json.dumps(corps).encode() if corps is not None else None, {"cookie": cookie, "origin": base, "content-type": "application/json"})
            try:
                with urllib.request.urlopen(r) as x: return x.status, json.load(x)
            except urllib.error.HTTPError as x: return x.code, json.loads(x.read() or b"{}") if x.code != 403 else {}
        return api

    def test_projets_sans_melange(self):
        self.dire("retiens que j'aime le jazz", "retenir", texte="aime le jazz", genre="preference")
        self.assertIn("Aucun projet n'est ouvert", self.dire("on utilise Python", "retenir", texte="utilise Python", genre="technologie"))
        self.assertIn("Tu travailles maintenant", self.dire("crée le projet bot Discord", "ouvrir_projet", nom="bot Discord")); self.assertIn("Créer un nouveau projet « Bot Discord »", self.questions[0])
        self.dire("on utilise la bibliothèque discord.py", "retenir", texte="utilise la bibliothèque discord.py", genre="technologie")
        self.st.ajouter_echange("question du bot", "réponse du bot")
        self.dire("crée le projet jardin", "ouvrir_projet", nom="Jardin"); self.dire("les tomates poussent au sud", "retenir", texte="les tomates poussent au sud", genre="fait")
        s = self.j.systeme(); self.assertIn("tomates", s); self.assertIn("aime le jazz", s); self.assertIn("Bot Discord", s); self.assertNotIn("discord.py", s)
        self.assertEqual(self.st.conversation(), [])  # une conversation par projet
        n = next(x["id"] for x in self.m.lignes(1) if "discord.py" in x["texte"])
        for nom, a in (("oublier", {"numero": n}), ("mettre_a_jour", {"numero": n, "texte": "x"})): self.assertIn("Aucun souvenir", self.dire("x", nom, **a))
        self.assertIn("Rien dans la mémoire", self.dire("quelle bibliothèque ?", "chercher_memoire", recherche="bibliothèque discord", partout=True))  # l'IA seule ne suffit pas
        self.assertIn("[Bot Discord]", self.dire("cherche dans tous mes projets", "chercher_memoire", recherche="bibliothèque discord", partout=True))
        self.assertNotIn("bibliothèque", self.j.contexte("quelle bibliothèque pour le bot ?"))
        self.assertIn("discord.py", self.dire("reprends le bot discorde", "ouvrir_projet", nom="le projet bot discorde")); self.assertEqual(self.m.actif(), 1)  # nom approchant
        self.assertEqual(self.st.conversation()[0]["content"], "question du bot"); self.assertEqual(len(self.m.projets()), 2)
        self.dire("ferme le projet", "ouvrir_projet", nom="aucun"); self.assertEqual(self.m.actif(), 0); self.assertNotIn("discord.py", self.j.systeme())

    def test_creer_un_projet_demande(self):
        self.reponse = False; self.assertIn("refusé", self.dire("x", "ouvrir_projet", nom="Idée")); self.assertEqual(self.m.projets(), [])

    def test_verifie_ou_suppose(self):
        """L'IA peut se tromper : seul ce que vous avez vraiment dit est « vérifié »."""
        def etat(): return self.m.lignes(0)[-1]["etat"], self.m.lignes(0)[-1]["source"]
        self.dire("Retiens que mon chien s'appelle Rex", "retenir", texte="Son chien s'appelle Rex", genre="personnel"); self.assertEqual(etat(), ("vérifié", "vous"))
        r = self.dire("Quelle est la capitale du Pérou ?", "retenir", texte="Il prépare un voyage au Pérou en juillet", genre="personnel"); self.assertIn("supposé", r); self.assertEqual(etat(), ("supposé", "Jarvis"))
        self.assertIn("(supposé, source", self.j.systeme().replace("(supposé)", "(supposé, source"))
        self.g.demande = Demande("retiens que Python 3.15 est sorti", web=True, sources=[{"site": "python.org", "url": "https://python.org/a"}])
        outils.executer(self.g, "retenir", {"texte": "Python 3.15 est sorti", "genre": "personnel", "page": 1}); self.assertEqual(etat(), ("supposé", "python.org")); self.assertEqual(self.m.lignes(0)[-1]["adresse"], "https://python.org/a")
        n = self.m.lignes(0)[1]["id"]; self.questions.clear(); self.reponse = False
        self.assertIn("refusé", self.dire("continue", "mettre_a_jour", numero=n, etat="vérifié")); self.assertIn("Confirmer que c'est vrai : « Il prépare un voyage", self.questions[0]); self.assertEqual(self.m.ligne(n)["etat"], "supposé")
        self.reponse = True; self.dire("oui", "mettre_a_jour", numero=n, etat="vérifié"); self.assertEqual(self.m.ligne(n)["etat"], "vérifié")
        self.dire("continue", "mettre_a_jour", numero=n, texte="Il part au Chili"); self.assertEqual(self.m.ligne(n)["etat"], "supposé")  # texte changé par l'IA seule
        self.dire("c'est dépassé", "mettre_a_jour", numero=n, etat="dépassé"); self.assertNotIn("Chili", self.j.systeme()); self.assertIn("Chili", self.dire("x", "chercher_memoire", recherche="Chili"))
        self.dire("aime BANANE", "retenir", texte="aime BANANE", genre="fait"); a = len(self.m.lignes(0)); self.dire("aime banane", "retenir", texte="aime banane", genre="fait"); self.assertEqual(len(self.m.lignes(0)), a)  # pas de doublon

    def test_qui_l_a_dit(self):
        d = lambda dit, note, connus="": outils._dit_par_vous(note, Demande(dit), connus)
        for dit, note in (("On a décidé d'utiliser Python avec la bibliothèque discord.py.", "Nous avons décidé d'utiliser Python avec la bibliothèque discord.py pour le bot de modération."),
                          ("Retiens que je préfère les réponses courtes.", "Alex préfère les réponses courtes."), ("mon anniversaire est le 3 mars", "Son anniversaire est le 3 mars."),
                          ("Je n'aime pas le jazz", "N'aime pas le jazz")): self.assertTrue(d(dit, note, "Alex Bot Discord de modération"), note)
        for dit, note in (("Je n'aime pas le jazz", "Aime le jazz"), ("mon anniversaire est le 3 mars", "Né le 3 mars 1990"), ("oui", "Préfère le train"), ("", "x"), ("On part en train", "Le voyage en avion coûte cher")):
            self.assertFalse(d(dit, note, "Alex"), note)

    def test_taches_suivies_et_reprises(self):
        self.dire("projet site", "ouvrir_projet", nom="Site")
        r = self.dire("découpe la création du site", "ajouter_taches", taches=["Choisir un nom", "Dessiner l'accueil", "Mettre en ligne"]); self.assertIn("n°1 : Choisir un nom (à faire)", r)
        self.dire("fini", "mettre_a_jour", numero=1, etat="terminée"); self.dire("je commence", "mettre_a_jour", numero=2, etat="en_cours"); self.dire("bloqué", "mettre_a_jour", numero=3, etat="bloqué", raison="pas d'hébergeur")
        self.assertIn("Erreur", self.dire("x", "mettre_a_jour", numero=3, etat="vérifié")); self.assertIn("Erreur", self.dire("x", "mettre_a_jour", numero=3))
        self.assertEqual({k: v for k, v in self.m.resume().items() if k != "suite"}, {"id": 1, "nom": "Site", "taches": 3, "faites": 1}); self.assertEqual(self.m.resume()["suite"][0], {"texte": "Dessiner l'accueil", "etat": "en cours"})
        apres = Stockage(self.dossier)  # Jarvis est fermé puis rouvert
        fiche = apres.memoire.fiche(apres.memoire.actif())[0]
        self.assertIn("Tâches (1 faites sur 3)", fiche); self.assertIn("Mettre en ligne (bloquée, raison : pas d'hébergeur)", fiche); self.assertLess(fiche.index("Dessiner"), fiche.index("Mettre en ligne"))
        self.dire("repris", "mettre_a_jour", numero=3, etat="en cours"); self.assertEqual(self.m.ligne(3)["detail"], "")

    def test_modifier_et_effacer_se_restaurent(self):
        api = self.serveur(); self.m.ajouter("aime le thé"); copie = lambda: self.g.journal()[0]["copie"]
        self.dire("x", "mettre_a_jour", numero=1, texte="aime le café"); self.assertIn("1 élément", self.g.restaurer(copie())); self.assertEqual((self.m.ligne(1)["texte"], self.m.ligne(1)["etat"]), ("aime le thé", "vérifié"))
        self.g.restaurer(copie()); self.assertEqual(self.m.ligne(1)["texte"], "aime le café")  # une restauration s'annule aussi
        p = self.m.creer_projet("Site"); self.m.ouvrir(p); x = self.m.ajouter("Choisir un nom", "tache"); self.st.ajouter_echange("a", "b")
        self.assertEqual(api("/api/supprimer-projet", {"id": p})[0], 200); self.assertEqual((self.m.projets(), self.m.actif(), self.m.ligne(x["id"])), ([], 0, None)); self.assertFalse((self.dossier / f"conversation-{p}.json").exists())
        self.assertIsNotNone(self.m.ligne(1)); self.assertIn("2 éléments", api("/api/restaurer", {"copie": copie()})[1]["message"])
        self.assertEqual((self.m.projets()[0]["nom"], self.m.ligne(x["id"])["texte"]), ("Site", "Choisir un nom")); self.assertEqual(len(self.st.lire(f"conversation-{p}", [])), 2)
        self.m.ouvrir(p); n = self.m.ajouter("à effacer")["id"]; api("/api/oublier", {"id": n}); c = copie(); api("/api/supprimer-projet", {"id": p})
        self.g.restaurer(c); self.assertEqual(self.m.ligne(n)["projet"], 0)  # son projet n'existe plus : il revient dans le général

    def test_effacer_efface_vraiment(self):
        x = self.m.ajouter("motunique-zanzibar en pagaille"); self.assertIn(b"zanzibar", (self.dossier / "memoire.db").read_bytes()); self.m.oublier(x["id"])
        self.assertNotIn(b"zanzibar", (self.dossier / "memoire.db").read_bytes()); self.assertEqual(self.m.chercher("zanzibar"), [])

    def test_recherche_sans_accents_et_sans_piege(self):
        self.m.ajouter("Réunion d'équipe le mardi"); self.m.ajouter("La bibliothèque s'appelle discord.py")
        self.assertEqual(len(self.m.chercher("reunion")), 1); self.assertEqual(len(self.m.chercher("équipes ?")), 1); self.assertEqual(self.m.chercher("discord.py")[0]["id"], 2)
        for q in ('"', "a OR b NEAR(", "*", "'; DROP TABLE infos; --", "texte:x", "", "réunion AND"): self.m.chercher(q)
        self.assertEqual(len(self.m.lignes(0)), 2)

    def test_place_limitee_pour_l_ia(self):
        p = self.m.creer_projet("Gros"); self.m.ouvrir(p); self.m.ajouter("But du projet", "objectif")
        with sqlite3.connect(self.dossier / "memoire.db") as c:
            for i in range(300):
                for proj in (0, p): c.execute("INSERT INTO infos(projet, genre, texte, etat, cree, modifie) VALUES(?, 'fait', ?, 'vérifié', '2026-01-01T00:00:00', '')", (proj, f"information numéro {i} " + "x" * 80))
        c.close()
        s = self.j.systeme(); self.assertLess(len(s), memoire.PLACE_GENERAL + memoire.PLACE_FICHE + 3500); self.assertIn("But du projet", s); self.assertIn("autres", s); self.assertIn("numéro 299", s)
        self.assertIn("numéro 3 ", self.j.contexte("où en est l'information numéro 3 ?"))  # le reste est retrouvé quand il sert
        self.assertLess(len(self.j.contexte("information numéro 3")), 1200)

    def test_reprise_de_l_ancienne_memoire(self):
        (self.dossier / "memoire.json").write_text(json.dumps([{"id": 4, "texte": "aime le jazz"}, {"id": 7, "texte": "a un chat"}]), "utf-8")
        ancienne = self.g._nouvelle_copie({"genre": "donnees", "origine": "memoire"}); ancienne[1].write_text(json.dumps([{"id": 2, "texte": "perdu avant"}]), "utf-8")
        st = Stockage(self.dossier); self.assertEqual([x["texte"] for x in st.memoire.lignes(0)], ["aime le jazz", "a un chat"]); self.assertFalse((self.dossier / "memoire.json").exists())
        Stockage(self.dossier); self.assertEqual(len(st.memoire.lignes(0)), 2)
        self.assertIn("1 élément", self.g.restaurer(ancienne[0])); self.assertIn("perdu avant", [x["texte"] for x in st.memoire.lignes(0)])  # une copie d'avant les projets sert encore

    def test_panneau(self):
        api = self.serveur(); self.assertEqual(api("/api/projet", {"nom": "projet Site web"})[0], 200)
        c = api("/api/memoire")[1]; p = c["actif"]; self.assertEqual((c["projets"][0]["nom"], c["projet"], c["general"]), ("Site web", [], []))
        api("/api/info", {"texte": "En ligne avant mars", "genre": "objectif", "projet": p}); api("/api/info", {"texte": "Écrire l'accueil", "genre": "tache", "projet": p})
        t = api("/api/memoire")[1]["projet"]; self.assertEqual([(x["genre"], x["etat"]) for x in t], [("objectif", "vérifié"), ("tache", "à faire")])
        self.assertEqual(api("/api/info", {"id": t[1]["id"], "etat": "faite"})[0], 200); self.assertEqual(api("/api/etat")[1]["projet"]["faites"], 1)
        x = self.m.ajouter("deviné", "fait", p, "supposé", "Jarvis"); api("/api/info", {"id": x["id"], "texte": "corrigé"}); self.assertEqual([self.m.ligne(x["id"])[k] for k in ("texte", "etat", "source")], ["corrigé", "vérifié", "vous"])
        self.assertEqual(api("/api/info", {"texte": "mot de passe : azerty"})[0], 409); self.assertEqual(api("/api/info", {"id": 999, "etat": "faite"})[0], 409)
        for mauvais in ({"texte": "x", "genre": "pirate"}, {"texte": ""}, {"id": x["id"], "etat": "nimporte"}, {"id": "x"}): self.assertEqual(api("/api/info", mauvais)[0], 400, mauvais)
        self.assertEqual(api("/api/projet", {"id": 99})[0], 400); self.assertEqual(api("/api/projet", {"nom": " "})[0], 400)
        api("/api/projet", {"id": p, "nom": "Vitrine"}); self.assertEqual(self.m.nom(p), "Vitrine"); api("/api/projet", {"id": 0}); self.assertEqual(self.m.actif(), 0)
        for chemin, corps in (("/api/memoire", None), ("/api/info", {}), ("/api/projet", {}), ("/api/supprimer-projet", {"id": p})): self.assertEqual(api(chemin, corps, cookie="")[0], 403)

    def test_plusieurs_ecritures_a_la_fois(self):
        fils = [threading.Thread(target=lambda i=i: [self.m.ajouter(f"note {i} {k}") for k in range(8)]) for i in range(6)]
        for f in fils: f.start()
        for f in fils: f.join()
        self.assertEqual(len({x["id"] for x in self.m.lignes(0)}), 48)


if __name__ == "__main__":
    unittest.main()
