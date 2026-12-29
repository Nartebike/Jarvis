"""Quand Jarvis réfléchit, ce qu'il vérifie avant de parler, et ce qu'il refuse d'inventer. Sans vraie IA."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from noyau import calcul, cerveaux, outils  # noqa: E402
from noyau.gardien import Demande  # noqa: E402
from noyau.stockage import Stockage  # noqa: E402


class TestsLogique(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.st = Stockage(Path(d.name)); self.addCleanup(self.st.memoire.fermer) if hasattr(self.st.memoire, "fermer") else None
        self.envois, self.reponses, self.faits, self.dits = [], [], [], []
        avant = cerveaux._flux; self.addCleanup(setattr, cerveaux, "_flux", avant)

        def flux(url, entetes, corps):
            self.envois.append({**corps, "messages": list(corps["messages"])}); r = self.reponses.pop(0) if self.reponses else "Voilà."
            m = {"content": r} if isinstance(r, str) else {"content": "", "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in r]} if isinstance(r, list) else r
            yield {"message": m, "done": True, "eval_count": 3}
        cerveaux._flux = flux

    def demander(self, texte, *reponses, contexte="Nous sommes lundi."):
        self.envois.clear(); self.faits.clear(); self.dits.clear(); self.reponses[:] = reponses
        return cerveaux.repondre("ollama", "", "ia", "Tu es Jarvis.", [{"role": "user", "content": texte}], outils.schemas(), lambda n, a: self.faits.append(n) or "Fait.", self.dits.append, contexte=contexte)[0]

    def test_il_reflechit_quand_il_le_faut(self):
        for p in ("J'ai trois réunions de 45 minutes à partir de 14 h, je finis quand ?", "S'il pleut demain à Lyon, rappelle-moi le parapluie", "En fait, plutôt à 19 h", "Fais pareil avec Discord", "Annule-le", "Et à Lille ?", "Combien de jours avant Noël ?",
                  "Mets Discord à gauche et Chrome à droite", "Rappelle-moi de sortir le chien", "Rappelle-moi la veille d'acheter des fleurs", "Rappelle-moi jeudi, une heure avant mon rendez-vous de 14 h", "Rappelle-moi demain à 8 h et à 18 h", "S'il pleut, rappelle-moi demain à 8 h", "N'ouvre pas Discord, ouvre Spotify", "Je peux manger un Snickers ?"):
            self.demander(p); self.assertTrue(self.envois[0]["think"], p); self.assertEqual(self.envois[0]["options"]["num_predict"], 4096)
        for p in ("Bonjour", "Merci !", "Ouvre Discord", "Quel temps fait-il à Lyon ?", "Mets un minuteur de 10 minutes", "Rappelle-moi d'appeler le garage lundi à 9 h", "Préviens-moi demain à midi", "Raconte une blague", "Corrige mon message", "Retiens que ma sœur s'appelle Julie", "Mets de la musique"):
            self.demander(p, [("meteo", {"ville": "x"})]); self.assertFalse(self.envois[0]["think"], p)

    def test_perdu_dans_ses_reflexions(self):
        r = self.demander("Pourquoi la mer est-elle bleue et pas l'eau du verre ?", {"content": "", "thinking": "hum " * 50}, "Question d'épaisseur.")
        self.assertEqual([e["think"] for e in self.envois], [True, False]); self.assertEqual(r, "Question d'épaisseur.")

    def test_promesse_jamais_tenue(self):
        r = self.demander("S'il pleut demain à Lyon, rappelle-moi le parapluie", [("meteo", {"ville": "Lyon"})], "Il va pleuvoir. Je programme un rappel pour 8 heures.", [("rappel", {"texte": "parapluie"})], "Le rappel est programmé.")
        self.assertEqual(self.faits, ["meteo", "rappel"]); self.assertNotIn("Je programme", r); self.assertIn("aucun outil ne l'a fait", self.envois[2]["messages"][-1]["content"])
        r = self.demander("S'il pleut demain à Lyon, rappelle-moi le parapluie", [("meteo", {"ville": "Lyon"})], "Je programme un rappel.", "Votre rappel est programmé.")
        self.assertEqual(self.faits, ["meteo"]); self.assertIn("pas réussi", r); self.assertNotIn("programmé", r)  # il ne prétend rien

    def test_prendre_la_main_ce_n_est_pas_regarder(self):
        self.demander("Prends la main et range mes fenêtres", [("regarder_ecran", {})], "C'est rangé."); self.assertEqual(self.faits, ["piloter"])
        self.demander("Regarde mon écran", [("regarder_ecran", {})], "Je vois Discord."); self.assertEqual(self.faits, ["regarder_ecran"])

    def test_ce_qui_n_est_pas_une_promesse(self):
        for t in ("Je n'ai pas programmé de rappel, il ne pleuvra pas.", "Voulez-vous que je programme un rappel ?", "Je peux programmer un rappel si vous le souhaitez.", "Il fait 9 degrés à Lyon.", "Votre train est à 15 h 20."):
            self.assertEqual(cerveaux.sans_preuve(t, set()), "", t)
        for t in ("Je programme un rappel.", "Votre minuteur est lancé.", "Je vais d'abord ouvrir votre boîte mail.", "Je vous rappellerai à 8 heures.", "J'ai modifié l'heure du rappel.", "Rappel programmé pour demain à 8 h."):
            self.assertTrue(cerveaux.sans_preuve("Bien. " + t, {"meteo"}), t)
        self.assertEqual(cerveaux.sans_preuve("Votre rappel est programmé, et j'ouvre Discord.", {"rappel", "ouvrir_application"}), "")

    def test_calcul_promis(self):
        """« Je calcule cela. » puis plus rien : ce n'est pas une réponse."""
        r = self.demander("Il me reste combien sur 150 euros après 128 euros ?", "Je calcule cela pour vous.", [("calculer", {"calcul": "150 - 128"})], "Il vous reste 22 euros.")
        self.assertEqual((r, self.faits), ("Il vous reste 22 euros.", ["calculer"])); self.assertIn("Appelle calculer", self.envois[1]["messages"][-1]["content"])
        r = self.demander("Dis-moi si j'aurai fini avant minuit", "Je calcule cela pour vous.", [("calculer", {"calcul": "24h - 1h"})], "Oui, avec une heure d'avance."); self.assertEqual((r, self.faits), ("Oui, avec une heure d'avance.", ["calculer"]))
        r = self.demander("Je pars à 17 h 40 et la route dure 1 h 35, j'arrive quand ?", "21:15", [("calculer", {"calcul": "17h40 + 1h35"})], "Vous arriverez à 19 h 15.")  # compté de tête : il refait avec la calculatrice
        self.assertEqual((r, self.faits), ("Vous arriverez à 19 h 15.", ["calculer"]))
        self.assertEqual(self.demander("Combien de temps faut-il pour cuire des pâtes ?", "Une dizaine de minutes."), "Une dizaine de minutes."); self.assertEqual(len(self.envois), 1)  # rien à calculer
        self.assertEqual(self.demander("Il me reste combien ?", "Je calcule : 150 moins 128, il vous reste 22 euros."), "Je calcule : 150 moins 128, il vous reste 22 euros."); self.assertEqual(len(self.envois), 1)
        for p, o in (("J'ai 150 euros, j'en dépense 59. Il me reste combien ?", "calculer"), ("On est quel jour dans 100 jours ?", "calculer"), ("J'ai trois réunions de 45 minutes à partir de 14 h. Je finis à quelle heure ?", "calculer"), ("Rappelle-moi dans 3 jours d'appeler Paul", "rappel"),
                     ("Il est 3 h à Tokyo quand il est 19 h ici. Quelle heure est-il là-bas ?", "calculer"), ("Mon train est à 15 h, il faut 1 h. À quelle heure me rappelles-tu ? Mets un rappel", "rappel")):
            self.assertEqual(cerveaux._guider(p)[1], o, p)

    def test_votre_reponse_continue_la_demande(self):
        """« À quelle heure ? » « À 8 h » : c'est toujours un rappel à programmer, pas une phrase en l'air."""
        def suite(texte, *reponses, question="À quelle heure ?", avant="Rappelle-moi de prendre mes médicaments"):
            self.envois.clear(); self.faits.clear(); self.reponses[:] = reponses
            return cerveaux.repondre("ollama", "", "ia", "x", [{"role": "user", "content": avant}, {"role": "assistant", "content": question}, {"role": "user", "content": texte}],
                                     outils.schemas(), lambda n, a: self.faits.append(n) or "Fait.", contexte="Nous sommes lundi.")[0]
        r = suite("À 8 h demain matin", "Rappel programmé pour demain à 8 h.", [("rappel", {"texte": "médicaments"})], "C'est noté pour demain à 8 h.")
        self.assertEqual((r, self.faits), ("C'est noté pour demain à 8 h.", ["rappel"])); self.assertIn("l'outil rappel", self.envois[0]["messages"][-2]["content"])
        r = suite("Appeler le garage, lundi à 9 h", "Rappel enregistré pour lundi à 9 h.", [("rappel", {"texte": "garage"})], "C'est noté.", question="J'ai besoin de savoir ce qu'il faut rappeler et à quelle heure.", avant="Mets un rappel")
        self.assertEqual((r, self.faits), ("C'est noté.", ["rappel"]))
        self.assertEqual(suite("Non merci", "Très bien, rien n'est programmé."), "Très bien, rien n'est programmé."); self.assertEqual(len(self.envois), 1)
        self.assertEqual(suite("Bien, et toi ?", "Très bien.", question="Comment allez-vous ?", avant="Bonjour"), "Très bien."); self.assertEqual(len(self.envois), 1)

    def test_un_rappel_annonce_existe(self):
        """« Mets un rappel », il demande quoi et quand à sa façon, puis dit « Rappel créé » sans rien créer."""
        savoir = "Pour mettre un rappel, je dois savoir ce qu'il faut rappeler et à quelle heure ou dans combien de temps."
        def suite(avant, texte, *reponses, rend="Rappel n°1 prévu.", contexte="Rappels prévus : aucun."):
            self.envois.clear(); self.faits.clear(); self.reponses[:] = reponses; m = [{"role": "user" if k % 2 == 0 else "assistant", "content": t} for k, t in enumerate(avant + [texte])]
            return cerveaux.repondre("ollama", "", "ia", "x", m, outils.schemas(), lambda n, a: self.faits.append(n) or rend, contexte=contexte)[0]
        for avant, dit in (((["Mets un rappel", savoir], "Appeler le garage, lundi à 9 h")), (["Mets un rappel", "Quel sujet et à quelle heure ? Je le programme aussitôt."], "Le pain demain à 20 h"), (["Rappelle-moi d'appeler Paul", "Très bien. J'écoute."], "demain 14 h"),
                           (["Mets un rappel", "De quoi ?", "Appeler le garage", "À quel moment ?"], "lundi à 9 h"), (["Mets un rappel", savoir, "Appeler le garage", "C'est noté. Il manque l'heure."], "lundi à neuf heures"), (["Fais-moi penser à appeler Paul", "À quelle heure ?"], "14 h")):
            for ment in ("Rappel créé pour lundi à 9 h.", "Rappel pris pour lundi à 9 h : le garage.", "J'ai bien noté ce rappel pour lundi.", "C'est noté, je vous préviendrai lundi à 9 h."):
                r = suite(avant, dit, ment, [("rappel", {"texte": "x"})], "C'est noté."); self.assertEqual((r, self.faits), ("C'est noté.", ["rappel"]), (avant, dit, ment))
        r = suite(["Mets un rappel", savoir], "Appeler le garage, lundi à 9 h", [("rappel", {"texte": "x"})], "Rappel programmé pour lundi.", "Votre rappel est programmé.", rend="Erreur : 01/01 est déjà passé.")
        self.assertIn("pas réussi", r); self.assertNotIn("programmé", r)  # l'outil a échoué : rien n'existe
        for dit in ("Laisse tomber", "Tu connais une blague ?", "Je sais pas encore"): self.assertEqual(suite(["Mets un rappel", savoir], dit, "Comme vous voulez."), "Comme vous voulez.") if dit != "Je sais pas encore" else self.assertNotIn("rappel", self.faits)
        self.assertIn("pas réussi", suite(["Bonjour", "Bonjour."], "Je vois le garagiste lundi à 9 h", "Votre rappel est programmé pour lundi.", "Votre rappel est programmé pour lundi."))  # la liste est vide, et vous n'aviez rien demandé
        self.assertEqual(suite(["Rappelle-moi le pain à 18 h", "C'est noté."], "Merci", "Votre rappel est prévu à 18 h.", contexte="Rappels prévus : n°1 le 2027-01-01 à 18:00 : pain."), "Votre rappel est prévu à 18 h.")  # celui-là existe

    def test_chaque_verification_d_un_rappel(self):
        fil = lambda *t: [{"role": "user" if k % 2 == 0 else "assistant", "content": x} for k, x in enumerate(t)]
        self.assertEqual(cerveaux.en_attente(fil("Mets un rappel", "Très bien. J'écoute.", "Le garage lundi à 9 h")), "Mets un rappel")  # sa question n'en a pas l'air, mais rien n'est créé
        self.assertEqual(cerveaux.en_attente(fil("Mets un rappel", "Pour cela, je dois savoir quoi et quand.", "Appeler le garage")), "Mets un rappel")
        for autre in ("Merci", "Tu fais quoi demain ?", "Je suis fatigué"): self.assertEqual(cerveaux.en_attente(fil("Mets un rappel", "Très bien.", autre)), "", autre)
        fait = fil("Mets un rappel demain à 8 h", "C'est noté.", "Je mange chez Paul demain"); fait[1]["actions"] = [{"nom": "rappel", "args": {}, "resultat": "Rappel n°1 prévu."}]; self.assertEqual(cerveaux.en_attente(fait), "")  # déjà créé
        fait[1]["actions"][0]["resultat"] = "Erreur : déjà passé."; self.assertEqual(cerveaux.en_attente(fait), "Mets un rappel demain à 8 h")
        for t in ("Je vous préviendrai lundi à 9 h.", "Je vous avertirai demain.", "Vous serez prévenu demain à 8 h.", "Rappel créé pour demain.", "C'est noté, rappel pris pour lundi.", "Je vous rappellerai demain."):
            self.assertTrue(cerveaux.sans_preuve(t, set()), t); self.assertTrue(cerveaux.sans_preuve(t, set(), False, True), t); self.assertEqual(cerveaux.sans_preuve(t, {"rappel"}), "", t)
        for t in ("Je vous rappelle que Paul est allergique.", "Aucun rappel n'est prévu.", "Voulez-vous que je crée un rappel ?", "Un rappel sert à ne rien oublier."): self.assertEqual(cerveaux.sans_preuve(t, set()), "", t)

    def test_la_date_dite_est_comptee_par_le_programme(self):
        auj = datetime.now().replace(second=0, microsecond=0); autre = lambda n: outils.JOURS[(auj + timedelta(days=n)).weekday()]
        for phrase, n, h, m in ((f"Appeler le garage, {autre(6)} à 9 h", 6, 9, 0), (f"appeler le garage {autre(6)} à neuf heures", 6, 9, 0), ("demain vers 14h30", 1, 14, 30), ("Demain soir à 8 h", 1, 20, 0), (f"{autre(2)} à 8 heures du soir", 2, 20, 0), ("demain midi et demi", 1, 12, 30),
                                (f"{autre(3)} à neuf heures et quart", 3, 9, 15), ("Rappelle-moi le pain à 18 h demain", 1, 18, 0), ("ce soir à 21h", 0, 21, 0), ("Rappelle-moi demain à 8 h de sortir le chien", 1, 8, 0), ("n'oublie pas de me dire d'appeler maman demain à 18 h", 1, 18, 0)):
            self.assertEqual(calcul.moment_dit(phrase), auj.replace(hour=h, minute=m) + timedelta(days=n), phrase)
        for phrase in (f"Rappelle-moi à 20 h de préparer la réunion de {autre(2)}", f"J'ai un contrôle {autre(3)} à 10 h, rappelle-moi de réviser", "demain à 9 h et à 18 h", "demain à 8 h moins le quart", "demain à 14 h, une heure avant", f"{autre(2)} prochain à 9 h", f"{autre(0)} à 9 h",
                       "Rappelle-moi demain de payer 30 euros", "demain à minuit", "S'il pleut demain à 8 h", "demain à 25 h", f"demain à 8 h d'appeler Paul {autre(3)}", "Demain, 8 h de route", "À 19 h", "Finalement demain à 9 h"):
            self.assertIsNone(calcul.moment_dit(phrase), phrase)  # pas certain : l'IA y réfléchit
        for args in ({"date_heure": (auj + timedelta(days=9)).isoformat()}, {"dans_minutes": 10}, {}):  # l'IA se trompe de date, ou l'oublie
            self.st.ecrire("rappels", []); self.assertIn("prévu", outils.rappel(self.st, "garage", demande=Demande("Appeler le garage, demain à 9 h"), **args))
            self.assertEqual(self.st.rappels()[0]["quand"][:16], f"{auj.replace(hour=9, minute=0) + timedelta(days=1):%Y-%m-%dT%H:%M}")

    def test_le_jour_faux_d_un_cran_est_corrige(self):
        auj = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0); bon = auj + timedelta(days=4); nom = outils.JOURS[bon.weekday()]
        for cran in (-1, 0, 1, 6, 7, 8):  # l'IA compte mal : le rappel tombe quand même le jour que vous avez dit
            self.st.ecrire("rappels", []); r = outils.rappel(self.st, "garage", date_heure=(bon + timedelta(days=cran)).isoformat(), demande=Demande(f"Appeler le garage {nom} matin"))
            q = datetime.fromisoformat(self.st.rappels()[0]["quand"]); self.assertEqual((q.weekday(), q.hour), (bon.weekday(), 9), cran); self.assertNotIn("Attention", r)
        for phrase, d in ((f"À 20 h, prépare le sac pour {outils.JOURS[(auj + timedelta(days=2)).weekday()]}", auj + timedelta(days=1)), (f"Rappelle-moi {nom} ou dimanche" if nom != "dimanche" else "Rappelle-moi lundi ou dimanche", bon + timedelta(days=1)), (f"Dentiste {nom}, rappelle-le-moi la veille", bon)):
            self.st.ecrire("rappels", []); outils.rappel(self.st, "x", date_heure=d.isoformat(), demande=Demande(phrase)); self.assertEqual(self.st.rappels()[0]["quand"][:10], f"{d:%Y-%m-%d}", phrase)

    def test_demander_un_rappel_sans_le_mot(self):
        oui = ("Fais-moi penser à appeler le garage lundi à 9 h", "Tu peux me faire penser au pain ?", "Préviens-moi demain à 8 h qu'il faut payer le loyer", "N'oublie pas de me dire d'appeler maman demain à 18 h", "Dis-moi de sortir le poulet dans 20 minutes", "Dis-moi dans vingt minutes de sortir le poulet")
        non = ("Préviens-moi quand c'est fini", "Préviens-moi si Paul arrive à 8 h", "Dis-moi le temps à Lyon demain", "Dis-moi de quoi parle ce film de 2010", "Oublie mon adresse", "Dis-leur de venir à 18 h", "Dis-moi à quelle heure ouvre le magasin demain")
        for p in oui + non: self.assertEqual(cerveaux._guider(p)[1] == "rappel", p in oui, p)

    def test_il_peut_poser_une_question(self):
        """« Rappelle-moi de sortir le chien » : demander l'heure n'est pas un échec."""
        self.assertEqual(self.demander("Rappelle-moi de sortir le chien", "À quelle heure ?"), "À quelle heure ?"); self.assertEqual(len(self.envois), 1)

    # --- les rappels
    def test_hier_est_passe(self):
        d = (datetime.now() + timedelta(days=1)).isoformat()
        for p, refuse in (("Rappelle-moi hier à 18 h d'appeler Paul", True), ("Rappelle-moi avant-hier d'appeler Paul", True), ("Rappelle-moi demain de payer la facture reçue hier à 9 h", False), ("Rappelle-moi à 18 h de rappeler Paul, il a appelé hier", False)):
            self.assertEqual("déjà passé" in outils.rappel(self.st, "x", date_heure=d, demande=Demande(p)), refuse, p)
        self.assertEqual(len(self.st.rappels()), 2)

    def test_heure_jamais_inventee(self):
        demain = datetime.now().replace(hour=19, minute=0, second=0, microsecond=0) + timedelta(days=1); d = demain.isoformat()
        r = outils.rappel(self.st, "chien", date_heure=d, demande=Demande("Rappelle-moi de sortir le chien")); self.assertIn("n'a pas dit quand", r); self.assertEqual(self.st.rappels(), [])
        self.st.ajouter_echange("Rappelle-moi de sortir le chien", "À quelle heure ?", [], [], [])
        self.assertIn("prévu", outils.rappel(self.st, "chien", date_heure=d, demande=Demande("À 19 h")))
        self.st.memoire.ajouter("Entraînement de foot le mardi à 19 h", "habitude"); self.st.ecrire("rappels", [])
        for p, bon in (("Rappelle-moi mon entraînement", True), ("Rappelle-moi dans une heure", True), ("Rappelle-moi ce soir", True)):
            self.assertEqual("prévu" in outils.rappel(self.st, "x", date_heure=d, demande=Demande(p)), bon, p)

    def test_le_jour_que_vous_avez_dit(self):
        """Dentiste jeudi, « la veille » : si l'IA se trompe d'un jour, le programme le lui signale."""
        auj = datetime.now().replace(hour=20, minute=0, second=0, microsecond=0); jeudi = auj + timedelta(days=(3 - auj.weekday()) % 7 or 7)
        for phrase, bon, faux in (("Dentiste jeudi à 14 h 30, rappelle-le-moi la veille à 20 h", jeudi - timedelta(days=1) if jeudi - auj > timedelta(days=1) else jeudi + timedelta(days=6), jeudi + timedelta(days=2)),
                                  ("Rappelle-moi jeudi d'appeler Paul", jeudi, jeudi + timedelta(days=3)), ("Rappelle-moi le lendemain de jeudi à 20 h", jeudi + timedelta(days=1), jeudi)):
            dire = lambda q: outils.rappel(self.st, "x", date_heure=q.isoformat(), demande=Demande(phrase))
            self.assertNotIn("Attention", dire(bon), phrase); r = dire(faux); self.assertIn("vérifie le jour", r); self.assertIn("prévu", r)
        for phrase in ("Rappelle-moi demain de réserver pour jeudi", "Rappelle-moi à 20 h"):  # rien de sûr : il ne dit rien
            self.assertNotIn("Attention", outils.rappel(self.st, "x", date_heure=(auj + timedelta(days=1)).isoformat(), demande=Demande(phrase)))

    def test_changer_un_rappel(self):
        demain = datetime.now().replace(hour=18, minute=0, second=0, microsecond=0) + timedelta(days=1)
        outils.rappel(self.st, "maman", date_heure=demain.isoformat()); outils.rappel(self.st, "pain", date_heure=demain.isoformat())
        r = outils.rappel(self.st, "maman", date_heure=demain.replace(hour=19).isoformat(), remplace=1)
        self.assertIn("à la place du n°1", r); self.assertEqual([(x["texte"], x["quand"][11:16]) for x in self.st.rappels()], [("pain", "18:00"), ("maman", "19:00")])
        outils.rappel(self.st, "maman", date_heure="2020-01-01T10:00", remplace=2); self.assertEqual(len(self.st.rappels()), 2)  # heure passée : l'ancien reste


if __name__ == "__main__":
    unittest.main()
