"""L'accès permanent et les messages pendant un jeu : essayés sur un faux Discord et un faux jeu en plein écran. Rien n'est envoyé pour de vrai."""
import sys
import time
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import test_ecrit  # noqa: E402
from noyau import agir, boutons, cerveaux, ecran, gestes, grammaire, dico, ecrit, mains, outils  # noqa: E402
from noyau.gardien import GENERALES, Demande  # noqa: E402

JEU = 9


class VraiDiscord(test_ecrit.FauxDiscord):
    """Comme le vrai, son champ se vide quand le message part."""
    def SendInput(self, n, t, taille):
        avant = len(self.envois); r = super().SendInput(n, t, taille)
        if len(self.envois) > avant and self.envois[-1][0] == "Envoyer un message": self.brut["Envoyer un message"] = "\ufeff\n"
        return r


class FauxJeu(VraiDiscord):
    """Un jeu devant, et des touches que vous pouvez tenir."""
    def __init__(self): super().__init__(); self.tenues, self.dans_le_jeu, self.pendant = {}, [], lambda: None

    def GetAsyncKeyState(self, k): return -32768 if time.monotonic() < self.tenues.get(k, 0) else 0

    def SendInput(self, n, t, taille):
        if self.GetForegroundWindow() == JEU and any(e.genre == 1 for e in t): self.dans_le_jeu.append(n)
        self.pendant()
        return super().SendInput(n, t, taille)


@unittest.skipUnless(sys.platform == "win32", "Windows seulement")
class TestsAcces(test_ecrit.TestsMessage):
    """Le bouton « Accès permanent »."""
    def setUp(self):
        super().setUp(); self.w.__class__ = VraiDiscord; self.g.permettre("messages", "", "permanent"); self.questions.clear()

    def faire(self, phrase, nom="corriger_message", **args):
        self.g.demande = Demande(phrase, cerveaux.Arret(), local="ia", corriger=self.ia); return outils.executer(self.g, nom, args)

    def bouger(self): self.w.souris = ((self.w.souris[0] + 137) % 1900, 500)

    def test_la_souris_est_a_vous_hors_d_un_jeu(self):
        """Le vrai cas du 28 décembre : « corrige le texte », la souris bouge, et Jarvis s'arrêtait."""
        ia = self.ia
        def lente(t, c=""):
            for _ in range(8): self.bouger(); time.sleep(.03)
            return "I haven't seen your message" if "anglais" in c else ia(t, c)
        self.ia, self.w.apres_envoi = lente, self.bouger
        self.assertIn("corrigé", self.faire("corrige le texte", action="corriger")); self.assertEqual(self.w.brut["Envoyer un message"], "j'ai pas vu ton message")
        self.assertIn("traduit en anglais", self.faire("traduis mon message en anglais", action="reformuler", consigne="traduis en anglais")); self.assertEqual(self.w.brut["Envoyer un message"], "I haven't seen your message")
        self.w.brut["Envoyer un message"] = ""; self.w.choisi = self.w.bouton("Envoyer un message")
        with agir.Ordinateur(self.g, Demande("écris bonjour dans Discord", cerveaux.Arret())) as o:
            for _ in range(6): self.bouger(); time.sleep(.03)
            self.assertFalse(o.arret.demande.is_set()); o.mains.surveiller(); self.bouger(); time.sleep(.1); self.assertTrue(o.arret.demande.is_set())  # quand il s'en sert, la reprendre l'arrête

    def test_echap_l_arrete_hors_d_un_jeu(self):
        self.ia = lambda t, c="": self.w.__dict__.update(touche=1) or time.sleep(.1) or t.replace("jai", "j'ai")
        self.assertEqual(self.faire("corrige le texte", action="corriger"), "Arrêté."); self.assertEqual(self.w.brut["Envoyer un message"], "jai pas vu ton mesage")

    def test_corriger_et_envoyer(self):
        r = self.faire("corrige mon message et envoie-le", action="corriger")
        self.assertIn("corrigé et envoyé", r); self.assertEqual(self.w.envois, [("Envoyer un message", "j'ai pas vu ton message")]); self.assertEqual(self.questions, [])
        self.assertTrue(any("accès permanent" in l["etat"] for l in self.g.journal()))

    def test_eteint_par_defaut_et_coupe_aussitot(self):
        self.assertEqual(GENERALES["messages"][0], "demander")
        self.g.permettre("messages", "", "demander"); self.assertFalse(self.g.permanent)
        self.assertIn("refusé", self.faire("corrige mon message et envoie-le", action="corriger")); self.assertEqual(len(self.questions), 1); self.assertEqual(self.w.envois, [])
        self.g.permettre("messages", "", "permanent"); self.g.permettre("mains", "", "jamais"); self.assertFalse(self.g.permanent)

    def test_seulement_si_vous_le_demandez(self):
        for p in ("corrige mon message", "corrige mon message sans l'envoyer", "corrige mon message mais ne l'envoie pas", "corrige mon message et envoie pas", "corrige mon message et envoie-le pas"):
            self.w.brut["Envoyer un message"] = "jai pas vu ton mesage"
            self.assertIn("pas envoyé", self.faire(p, action="corriger"), p); self.assertEqual(self.w.envois, [], p)

    def test_ecrire_et_envoyer(self):
        self.w.brut["Envoyer un message"] = ""
        for nom, valeur in (("choisi", lambda: self.w.bouton(self.w.ici)), ("contenu", lambda: self.w.brut[self.w.ici])):
            avant = getattr(boutons, nom); setattr(boutons, nom, valeur); self.addCleanup(setattr, boutons, nom, avant)
        self.faire("écris salut les amis dans Discord et envoie", "utiliser_clavier", texte="salut les amis", fenetre="Discord", valider=True)
        self.assertEqual([t for _, t in self.w.envois], ["salut les amis"]); self.assertEqual(self.questions, [])
        self.w.brut["Envoyer un message"] = ""  # l'IA veut envoyer, pas vous
        self.assertIn("refusé", self.faire("écris salut les amis dans Discord", "utiliser_clavier", texte="salut les amis", fenetre="Discord", valider=True)); self.assertEqual(len(self.questions), 1); self.assertEqual(len(self.w.envois), 1)

    def test_pas_la_bonne_personne(self):
        self.assertIn("refusé", self.faire("corrige mon message et envoie-le à Paul", action="corriger")); self.assertEqual(self.w.envois, []); self.assertIn("#général", self.questions[0])
        self.assertIn("envoyé", self.faire("corrige mon message et envoie-le dans général", action="corriger")); self.assertEqual(len(self.questions), 1)

    def test_ce_qui_demande_toujours(self):
        self.g.demande = Demande("clique sur supprimer", cerveaux.Arret()); o = agir.Ordinateur(self.g, self.g.demande)
        for nom in ("Supprimer", "Envoyer", "Installer", "Publier"):
            self.questions.clear(); self.assertRaises(agir.Refus, o.juger, nom, self.w.f(2)); self.assertEqual(len(self.questions), 1, nom)
        self.questions.clear(); self.assertRaises(agir.Refus, o.juger, "Payer", self.w.f(2)); self.assertEqual(self.questions, [])
        self.w.ici = "Mot de passe"; self.w.brut = {"Mot de passe": ""}; self.assertIn("secret", self.faire("corrige mon message", action="corriger"))
        self.assertIn("ni la souris ni le clavier", self.faire("envoie mon message dans powershell", action="envoyer", fenetre="powershell"))

    def test_idee_venue_d_une_page(self):
        self.g.demande = Demande("lis cette page", cerveaux.Arret(), corriger=self.ia, web=True)
        self.assertIn("refusé", outils.executer(self.g, "corriger_message", {"action": "envoyer"})); self.assertEqual(self.w.envois, []); self.assertEqual(len(self.questions), 1)
        self.reponses = [True, False]; outils.executer(self.g, "corriger_message", {"action": "envoyer"}); self.assertEqual((self.w.envois, len(self.questions)), ([], 3))  # même après un premier oui, l'envoi redemande

    def test_message_deja_envoye(self):
        self.w.brut["Envoyer un message"] = ""
        self.assertIn("C'est corrigé dans Discord", self.faire("corrige mon dernier message", action="corriger", envoye=True)); self.assertEqual(self.w.envois, [("Modifier", "je l'ai dit hier")]); self.assertEqual(self.questions, [])

    def test_coupe_a_la_voix_allume_au_clic(self):
        for p, a in (("coupe l'accès permanent", False), ("Jarvis, désactive l’accès permanent s'il te plaît", False), ("active l'accès permanent", True), ("c'est quoi l'accès permanent ?", None), ("coupe la musique", None)):
            self.assertIs(gestes.acces_permanent(p), a, p)

    def test_phrases(self):
        ouvert = lambda n: "discord" in n.lower()
        for p, a in (("corrige directement le message que j ai écrit dans discord", {"action": "corriger", "fenetre": "discord"}), ("re corrige", {"action": "corriger"}), ("corrige ce que j ai modifier", {"action": "corriger"}),
                     ("corrige le texte encore", {"action": "corriger"}), ("envoie-le", {"action": "envoyer"}), ("Jarvis, corrige mon message dans Discord et envoie le", {"action": "corriger", "fenetre": "Discord"})):
            self.assertEqual(gestes.lire(p, ouvert), [("corriger_message", a)], p)
        for p in ("corrige", "corrige le code", "envoie un mail à Paul", "envoie"): self.assertEqual(gestes.lire(p, ouvert), [], p)


for nom in [n for n in dir(test_ecrit.TestsMessage) if n.startswith("test_")]:
    if nom not in TestsAcces.__dict__: setattr(TestsAcces, nom, None)  # ceux du mode normal tournent déjà dans test_ecrit


class TestsJeu(TestsAcces):
    """Vous jouez : la souris bouge, des touches sont tenues, et rien ne doit partir dans le jeu."""
    def setUp(self):
        super().setUp(); b = self.w; self.w = j = FauxJeu(); j.__dict__.update({**b.__dict__, "tenues": {}, "dans_le_jeu": [], "pendant": lambda: None})
        j.ajouter(JEU, "FiveM", "FiveM_GTAProcess", (0, 0, 1920, 1080)); j.SetForegroundWindow(JEU)
        for objet, nom, valeur in ((mains, "_u", lambda: j), (mains.Mains, "decrire", staticmethod(lambda h: j.f(h))), (mains, "CALME", .08), (ecran, "fenetres", j.fenetres),
                                   *((boutons, n, getattr(j, n)) for n in ("ecrit", "ecrits", "viser", "choisir"))):
            avant = objet.__dict__[nom]; setattr(objet, nom, valeur); self.addCleanup(setattr, objet, nom, avant)

    def devant(self): return self.w.GetForegroundWindow()

    def test_corrige_envoie_et_revient(self):
        r = self.faire("corrige mon message et envoie-le", action="corriger")
        self.assertIn("envoyé", r); self.assertEqual([t for _, t in self.w.envois], ["j'ai pas vu ton message"]); self.assertEqual(self.devant(), JEU); self.assertEqual((self.questions, self.w.dans_le_jeu), ([], []))

    def test_l_ia_travaille_pendant_que_vous_jouez(self):
        ou = []; ia = self.ia
        def lente(t, c=""): ou.append(self.devant()); return ia(t, c)
        self.ia = lente; self.faire("corrige mon message", action="corriger"); self.assertEqual(ou, [JEU]); self.assertEqual(self.devant(), JEU)

    def test_attend_que_les_touches_soient_lachees(self):
        fin = time.monotonic() + .5; self.w.tenues = {ord("Z"): fin, 1: fin}
        quand = []; self.w.pendant = lambda: quand.append(time.monotonic())
        self.assertIn("envoyé", self.faire("corrige mon message et envoie-le", action="corriger")); self.assertGreaterEqual(min(quand), fin)

    def test_touches_jamais_lachees(self):
        self.w.tenues = {ord("Z"): time.monotonic() + 60}; avant = mains.Mains.calme
        mains.Mains.calme = lambda s, p: avant(s, p, .3); self.addCleanup(setattr, mains.Mains, "calme", avant)
        self.assertIn("Lâchez-les", self.faire("corrige mon message et envoie-le", action="corriger")); self.assertEqual((self.w.envois, self.devant(), self.w.brut["Envoyer un message"]), ([], JEU, "jai pas vu ton mesage"))

    def test_la_souris_bouge_mais_echap_arrete(self):
        def bouger(): self.w.souris = (self.w.souris[0] + 90, 500)
        ia = self.ia
        def lente(t, c=""):
            for _ in range(8): bouger(); time.sleep(.02)  # vous jouez pendant qu'il réfléchit
            return ia(t, c)
        self.ia = lente; self.w.pendant = bouger; self.assertIn("envoyé", self.faire("corrige mon message et envoie-le", action="corriger"))

    def test_echap_est_pour_le_jeu_puis_pour_jarvis(self):
        """Échap ouvre le menu du jeu : cela n'arrête pas Jarvis tant qu'il prépare. Une fois dans Discord, Échap l'arrête."""
        ia, ou = self.ia, []
        def lente(t, c=""): self.w.tenues = {27: time.monotonic() + .15}; time.sleep(.1); ou.append(self.devant()); return ia(t, c)
        self.ia = lente; self.assertIn("envoyé", self.faire("corrige mon message et envoie-le", action="corriger")); self.assertEqual((ou, self.w.appuis.count(27)), ([JEU], 0))
        self.ia = ia; self.w.envois.clear(); self.w.brut["Envoyer un message"] = "sa va"; aller = self.w.SetForegroundWindow
        def passer(h): aller(h); self.w.tenues = {27: time.monotonic() + 5} if h == 2 else {}; time.sleep(.06)
        self.w.SetForegroundWindow = passer
        self.assertEqual(self.faire("corrige mon message et envoie-le", action="corriger"), "Arrêté."); self.assertEqual((self.w.envois, self.devant()), ([], JEU))

    def test_echap_tenu_ne_part_pas_dans_discord(self):
        fin = time.monotonic() + .5; self.w.tenues = {27: fin}; quand = []; self.w.pendant = lambda: quand.append(time.monotonic())
        self.assertIn("envoyé", self.faire("corrige mon message et envoie-le", action="corriger")); self.assertGreaterEqual(min(quand), fin)

    def test_il_previent_a_voix_haute(self):
        avant = mains.PATIENCE; mains.PATIENCE = .1; self.addCleanup(setattr, mains, "PATIENCE", avant); dits = []
        self.w.tenues = {ord("Z"): time.monotonic() + .4}
        self.g.demande = Demande("corrige mon message", cerveaux.Arret(), local="ia", corriger=self.ia, dire=dits.append)
        self.assertIn("corrigé", outils.executer(self.g, "corriger_message", {"action": "corriger"})); self.assertEqual(len(dits), 1); self.assertIn("Lâchez", dits[0])

    def test_une_touche_se_glisse_dans_le_message(self):
        n = [0]
        def glisser():
            n[0] += 1
            if n[0] > 1 and self.devant() == 2 and "zz" not in self.w.brut["Envoyer un message"]: self.w.brut["Envoyer un message"] += "zz"
        self.w.pendant = glisser; r = self.faire("corrige mon message et envoie-le", action="corriger")
        self.assertEqual(self.w.envois, [], r); self.assertEqual(self.devant(), JEU)

    def test_le_message_change_juste_avant_l_envoi(self):
        aller = self.w.SetForegroundWindow
        def en_passant(h):
            aller(h)
            if h == 2: self.w.brut["Envoyer un message"] += "zz"
        self.w.SetForegroundWindow = en_passant
        self.assertIn("pas envoyé", self.faire("envoie-le", action="envoyer")); self.assertEqual((self.w.envois, self.devant()), ([], JEU))

    def test_un_message_dicte_qui_ne_part_pas(self):
        self.w.brut["Envoyer un message"] = ""; self.w.__class__ = type("Bloque", (FauxJeu,), {"SendInput": test_ecrit.FauxDiscord.SendInput})  # Entrée ne vide pas le champ
        self.assertIn("pas parti", self.faire("écris bonjour tout le monde dans Discord et envoie", "utiliser_clavier", texte="bonjour tout le monde", fenetre="Discord", valider=True)); self.assertEqual(self.devant(), JEU)

    def test_ecrire_depuis_le_jeu(self):
        self.w.brut["Envoyer un message"] = ""
        r = self.faire("écris j'arrive dans dix minutes dans Discord et envoie", "utiliser_clavier", texte="j'arrive dans dix minutes", fenetre="Discord", valider=True)
        self.assertIn("envoyé", r); self.assertEqual([t for _, t in self.w.envois], ["j'arrive dans dix minutes"]); self.assertEqual((self.devant(), self.w.dans_le_jeu, self.questions), (JEU, [], []))

    def test_ne_melange_pas_deux_messages(self):
        self.assertIn("déjà un message", self.faire("écris ok dans Discord et envoie", "utiliser_clavier", texte="ok", fenetre="Discord", valider=True)); self.assertEqual(self.w.envois, [])

    def test_dernier_message_depuis_le_jeu(self):
        self.w.brut["Envoyer un message"] = ""
        self.assertIn("mon dernier message", self.faire("corrige mon message", action="corriger")); self.assertEqual((self.w.envois, self.devant()), ([], JEU))
        self.assertIn("corrigé dans Discord", self.faire("corrige mon dernier message", action="corriger", envoye=True)); self.assertEqual((self.w.envois, self.devant()), ([("Modifier", "je l'ai dit hier")], JEU))

    def test_la_souris_redevient_un_arret_quand_il_s_en_sert(self):
        with agir.Ordinateur(self.g, Demande("clique", cerveaux.Arret())) as o:
            self.assertTrue(o.mains.jeu and o.mains.fond); o.mains.surveiller(); self.assertFalse(o.mains.jeu or o.mains.fond); self.w.souris = (900, 900); time.sleep(.1); self.assertTrue(o.arret.demande.is_set())

    def test_jamais_dans_le_jeu(self):
        self.assertIn("jamais dedans", self.faire("écris bonjour et envoie", "utiliser_clavier", texte="bonjour", valider=True)); self.assertEqual(self.w.dans_le_jeu, [])
        self.w.brut["Envoyer un message"] = ""; agir._laisse = self.w.souris, JEU, 2  # il vient d'écrire dans Discord : « écris » tout court ne veut pas dire « là-bas »
        self.assertIn("jamais dedans", self.faire("écris bonjour et envoie", "utiliser_clavier", texte="bonjour", valider=True))
        self.assertIn("jamais dedans", self.faire("écris bonjour dans FiveM et envoie", "utiliser_clavier", texte="bonjour", fenetre="FiveM", valider=True)); self.assertEqual((self.w.dans_le_jeu, self.w.envois), ([], []))

    def test_sans_acces_il_demande_avant_de_quitter_le_jeu(self):
        self.g.permettre("messages", "", "demander"); ou = []
        self.g.confirmer = lambda q, a="": ou.append(self.devant()) or False
        self.assertIn("refusé", self.faire("envoie-le", action="envoyer")); self.assertEqual((ou, self.devant(), self.w.envois), ([JEU], JEU, []))

    def test_vous_partez_ailleurs(self):
        self.w.pendant = lambda: self.devant() == 2 and self.w.SetForegroundWindow(4)
        self.faire("corrige mon message et envoie-le", action="corriger"); self.assertEqual((self.w.envois, self.devant()), ([], 4))  # il ne vous ramène pas de force dans le jeu

    def test_pas_un_jeu(self):
        F = mains.Mains.en_jeu
        self.assertTrue(F(self.w.f(JEU))); self.assertFalse(F(self.w.f(2))); self.assertFalse(F(None))
        self.w.changer(JEU, programme="chrome"); self.assertFalse(F(self.w.f(JEU))); self.w.changer(JEU, programme="explorer"); self.assertFalse(F(self.w.f(JEU)))

    def test_un_jeu_en_fenetre(self):
        F = mains.Mains.en_jeu; self.w.changer(JEU, programme="javaw", zone=(300, 200, 1500, 900)); self.assertFalse(F(self.w.f(JEU)))
        self.w.cage = (308, 231, 1492, 892); self.assertTrue(F(self.w.f(JEU)))  # il garde la souris chez lui
        self.w.cage = (0, 0, 3840, 1080); self.w.classes[JEU] = "GLFW30"; self.assertTrue(F(self.w.f(JEU)))
        self.w.classes[2] = "Chrome_WidgetWin_1"; self.assertFalse(F(self.w.f(2)))
        self.assertIn("envoyé", self.faire("corrige mon message et envoie-le", action="corriger")); self.assertEqual((self.devant(), self.w.dans_le_jeu), (JEU, []))

    def test_dicter_en_anglais_depuis_le_jeu(self):
        self.w.brut["Envoyer un message"] = ""; self.ia = lambda t, c="": "I'll be there in 10 minutes" if c == "traduis en anglais" and t.startswith("j'arrive") else "??"
        phrase = "écris j'arrive dans 10 minutes en anglais dans Discord et envoie"; (nom, args), = gestes.lire(phrase, lambda n: "discord" in n.lower())
        r = self.faire(phrase, nom, **args); self.assertIn("envoyé", r); self.assertEqual([t for _, t in self.w.envois], ["i'll be there in 10 minutes".replace("i'll", "I'll")]); self.assertEqual((self.devant(), self.questions), (JEU, []))

    def test_dis_leur_que(self):
        """« Dis-leur… » : l'IA promettait d'envoyer, et rien ne partait."""
        self.ia = lambda t, c="": "I'll be there in five minutes" if c else t
        for phrase, juste in (("Dis-leur en anglais sur Discord que j'arrive dans cinq minutes", "I'll be there in five minutes"), ("Tu peux écrire à mes potes sur Discord que je serai là à 21 h ?", "je serai là à 21 h"),
                              ("préviens-les que le serveur redémarre", "le serveur redémarre"), ("dis-leur : on joue ce soir ?", "on joue ce soir ?"), ("réponds sur Discord que je suis dispo", "je suis dispo"), ("dis-leur bonjour", "bonjour")):
            self.w.envois.clear(); self.w.brut["Envoyer un message"] = ""; (nom, args), = gestes.lire(phrase, lambda n: "discord" in n.lower())
            self.assertIn("envoyé", self.faire(phrase, nom, **args), phrase); self.assertEqual([t for _, t in self.w.envois], [juste]); self.assertEqual((self.devant(), self.questions, self.w.dans_le_jeu), (JEU, [], []))
        phrase = "dis à Paul sur Discord que j'arrive"; (nom, args), = gestes.lire(phrase, lambda n: True); self.w.envois.clear(); self.w.brut["Envoyer un message"] = ""
        self.assertIn("refusé", self.faire(phrase, nom, **args)); self.assertEqual((self.w.envois, len(self.questions)), ([], 1))  # c'est #général qui est ouvert, pas Paul : il demande
        for p in ("dis-lui qu'il est en retard", "dis-leur de venir", "dis à Paul que j'arrive", "dis-moi que tu es là", "dis bonjour", "dis moi l'heure", "envoie un message à Paul sur discord", "dis-leur que je suis là et ferme chrome", "réponds en anglais : quelle heure est-il"):
            self.assertEqual(gestes.lire(p, lambda n: "discord" in n.lower()), [], p)
        self.assertEqual(gestes.lire("dis-leur que j'arrive", lambda n: False), [])

    def test_traduire_et_envoyer_depuis_le_jeu(self):
        self.ia = lambda t, c="": "I haven't seen your message" if c == "traduis en anglais" else "??"
        for phrase in ("traduis mon message en anglais et envoie-le", "corrige et traduis mon message en anglais et envoie", "mets mon message en anglais et envoie-le"):
            self.w.envois.clear(); self.w.brut["Envoyer un message"] = "jai pas vu ton mesage"; (nom, args), = gestes.lire(phrase)
            self.assertIn("traduit en anglais et envoyé", self.faire(phrase, nom, **args), phrase); self.assertEqual([t for _, t in self.w.envois], ["I haven't seen your message"]); self.assertEqual((self.devant(), self.questions), (JEU, []))


for nom in [n for n in dir(TestsAcces) if n.startswith("test_")]:
    if nom not in TestsJeu.__dict__: setattr(TestsJeu, nom, None)


class TestsGrammaire(unittest.TestCase):
    G = {"photos": "f", "voiture": "f", "affaires": "f", "courses": "f", "messages": "m", "problèmes": "m", "armes": "f", "erreur": "f", "gars": "m", "filles": "f", "film": "m", "potes": "m", "fois": "f", "preuve": "f"}
    def genre(self, nom): return self.G.get(nom, "")

    @unittest.skipUnless(dico.proposer("viocei"), "pas de dictionnaire français dans Windows")
    def test_fautes_de_frappe(self):
        for faux, juste in (("viocei le lien", "voici le lien"), ("viocie le lien", "voici le lien"), ("Slaut tout le mnode", "Salut tout le monde"), ("le srevuer est en lgine", "le serveur est en ligne"), ("je sius en retrad", "je suis en retard")):
            self.assertEqual(ecrit.preparer(faux), juste)

    def test_ce_qui_n_est_pas_une_faute_de_frappe(self):
        for t in ("emma et camille arrivent", "wesh bebou, mes reufs veulent pas clasher", "on passe en voice sur le server", "t'as vu Mnode hier ?", "ouvre `donnees` et regrade.fr/mnode stp", "@slaut #mnode", "salut loulou, squeezie est en live"):
            self.assertEqual(ecrit.preparer(t), t)

    def test_l_ip_du_serveur(self):
        """Un vrai message resté faux : « viocei » et « le pied du cerveau »."""
        vous = "eu123.exemple-jeu.com:25775 viocei le pied du cerveau que jai lancé pour la soirée de samedi"
        self.assertIn("l'IP du serveur que", ecrit.preparer(vous)); self.assertNotIn("exemple-jeu", ecrit.preparer(vous))
        fini = ecrit.finir("voici l'IP du serveur que j'ai lancé pour la soirée de samedi", vous)
        self.assertEqual(fini, "eu123.exemple-jeu.com:25775 voici l'IP du serveur que j'ai lancé pour la soirée de samedi"); self.assertTrue(ecrit.fidele(vous, fini))
        for t in ("tu peux te connecter au cerveau", "le cerveau discord est en panne", "j'ai créé un cerveau pour nous"): self.assertIn("serveur", ecrit.preparer(t))
        for t in ("le cerveau humain est complexe", "mon cerveau est plein", "j'ai joué toute la nuit, mon cerveau est mort", "le docteur se connecte pour voir mon cerveau", "j'ai mal au pied", "le pied de la table"): self.assertEqual(ecrit.preparer(t), t)

    @unittest.skipUnless(dico.proposer("viocei"), "pas de dictionnaire français dans Windows")
    def test_son_message_dans_discord(self):
        t = TestsAcces("test_corriger_et_envoyer"); t.setUp(); self.addCleanup(t.doCleanups)
        t.w.brut["Envoyer un message"] = "eu123.exemple-jeu.com:25775 viocei le pied du cerveau que jai lancé pour la soirée de samedi"
        t.ia = lambda x, c="": x.replace("jai", "j'ai")
        t.faire("je veux que tu corrige mon message", action="corriger")
        self.assertEqual(t.w.brut["Envoyer un message"], "eu123.exemple-jeu.com:25775 voici l'IP du serveur que j'ai lancé pour la soirée de samedi"); self.assertEqual(t.w.envois, [])

    def test_les_adresses_ne_bougent_pas(self):
        for vous, ia, fini in (("185.12.33.4 cest ici", "c'est ici", "185.12.33.4 c'est ici"), ("185.12.33.4:30120 cest ici", "c'est ici", "185.12.33.4:30120 c'est ici"), ("cest ici : play.monserv.fr", "c'est ici :", "c'est ici : play.monserv.fr"),
                               ("discord.gg/abc\nvien vite", "viens vite", "discord.gg/abc\nviens vite"), ("https://a.fr/x?y=1", "https://a.fr/x?y=1", "https://a.fr/x?y=1")):
            self.assertEqual(ecrit.finir(ia, vous), fini); self.assertTrue(ecrit.fidele(vous, fini))
        self.assertFalse(ecrit.fidele("va sur play.monserv.fr", "va sur play.monserveur.fr")); self.assertFalse(ecrit.fidele("cest 1.2.3.4:30120", "c'est 1.2.3.5:30120"))

    def test_participe_avec_avoir(self):
        for a, b in (("les photos que j'ai pris hier", "les photos que j'ai prises hier"), ("la voiture que j'ai conduit était lente", "la voiture que j'ai conduite était lente"), ("les affaires que j'avais laissé là", "les affaires que j'avais laissées là"),
                     ("les courses que mon père a fait sont là", "les courses que mon père a faites sont là"), ("les problèmes que j'ai eu hier", "les problèmes que j'ai eus hier"), ("les armes qu'on a vendu hier", "les armes qu'on a vendues hier"), ("les messages qu'elle a écrit", "les messages qu'elle a écrits")):
            self.assertEqual(grammaire.accorder(a, self.genre), b); self.assertEqual(grammaire.accorder(b, self.genre), b)

    def test_participe_a_ne_pas_toucher(self):
        for t in ("j'ai dit à mes potes que j'ai mangé", "la voiture que j'ai fait réparer", "les filles que j'ai vu partir", "je suis sûr que les gars ont fini", "le film que j'ai vu hier", "les filles ont mangé", "la première fois que j'ai gagné", "la preuve que j'ai compris", "c'est la fois que j'ai perdu", "les trucs bizarres que j'ai vu"):
            self.assertEqual(grammaire.accorder(t, self.genre), t)

    def test_votre_style(self):
        for vous, ia, juste in (("jai pas vu", "je n'ai pas vu", "j'ai pas vu"), ("mon zorvako est la", "mon z'orvakou est là", "mon zorvako est là"), ("les joueurs était pas content", "les joueurs n'étaient pas contents", "les joueurs étaient pas contents"), ("je nai pas vu", "je n'ai pas vu", "je n'ai pas vu"),
                                ("arete de me kill", "arrête de me tuer", "arrête de me kill"), ("quelquun peu me tp svp", "quelqu'un peut m'aider svp", "quelqu'un peut me tp svp"), ("cest des gens gentil", "ce sont des gens gentils", "c'est des gens gentils"), ("les bug", "les bugs", "les bugs")):
            self.assertEqual(grammaire.apres(vous, ia), juste)

    def test_regles_sures(self):
        for ia, juste in (("elle s'est rendue compte", "elle s'est rendu compte"), ("elles se sont téléphonées", "elles se sont téléphoné"), ("elle s'est achetée une robe", "elle s'est acheté une robe"), ("c'est moi qui a gagné", "c'est moi qui ai gagné"), ("c'est toi qui a raison", "c'est toi qui as raison"),
                          ("quoiqu'il arrive", "quoi qu'il arrive"), ("les efforts qu'il a dû faire ont payés", "les efforts qu'il a dû faire ont payé"), ("mes potes les ont croisés", "mes potes les ont croisés"), ("les filles que mes potes ont croisées", "les filles que mes potes ont croisées")):
            self.assertEqual(grammaire.apres(ia, ia), juste)
        for a, b in (("vous faite quoi", "vous faites quoi"), ("les gars vous fait quoi", "les gars vous faites quoi"), ("ça vous fait rien", "ça vous fait rien"), ("tu la vu", "tu l'as vu"), ("tu la vois", "tu la vois"), ("quil von gagner", "qu'ils vont gagner"), ("tu ni connais rien", "tu n'y connais rien")):
            self.assertEqual(grammaire.avant(a), b)

    @unittest.skipUnless(sys.platform == "win32", "Windows seulement")
    def test_surnoms(self):
        if dico.connu("zzxqyt"): self.skipTest("pas de dictionnaire français sur ce PC")
        self.assertTrue(dico.connu("bonjour")); self.assertEqual(grammaire.apres("salut bebou tu fait quoi", "salut bébou tu fais quoi"), "salut bebou tu fais quoi")

    def test_sans_dictionnaire(self):
        avant = dico.connu; dico.connu = lambda m: True; self.addCleanup(setattr, dico, "connu", avant)
        self.assertEqual(grammaire.apres("salut bebou sa va", "salut bébou ça va"), "salut bébou ça va")


if __name__ == "__main__":
    unittest.main()
