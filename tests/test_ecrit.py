"""Corriger un message : essayé sur un faux Discord, sans IA ni vraie souris. Rien ne doit partir tout seul, et rien d'autre que les fautes ne doit bouger."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import test_mains  # noqa: E402
from noyau import agir, boutons, cerveaux, ecran, ecrit, gestes, mains, outils  # noqa: E402
from noyau.boutons import Bouton, Ecrit  # noqa: E402
from noyau.calcul import CalculImpossible, calculer  # noqa: E402
from noyau.gardien import Demande, Gardien  # noqa: E402
from noyau.stockage import Stockage  # noqa: E402

CORRIGES = {"jai pas vu ton mesage": "j'ai pas vu ton message", "jai pas vu ton message": "j'ai pas vu ton message",  # Windows a pu déjà réparer « mesage »
            "sa va": "ça va", "a demin": "à demain", "je les di hier": "je l'ai dit hier", "ok super": "ok super"}


class FauxDiscord(test_mains.FauxWindows):
    """Des champs de texte où l'on peut choisir des mots et taper, comme dans Discord. « brut » : ce que Windows en dit, marques comprises."""
    def __init__(self):
        super().__init__()
        self.brut, self.curseur, self.envois, self.ici = {}, (0, 0), [], ""
        self.envoye, self.majuscule, self.decale, self.precis = "je les di hier", False, False, True

    def ecrire(self, neuf):
        a, b = self.curseur; t = self.brut[self.ici]
        self.brut[self.ici] = t[:a] + neuf + t[b:]; self.curseur = (a + len(neuf),) * 2

    def SendInput(self, n, t, taille):
        for e in t:
            if e.genre != 1: continue
            k = e.un.k; haut = k.quoi & 2
            if k.quoi & 4:
                if not haut: self.ecrire(chr(k.code))
            elif k.touche == 16: self.majuscule = not haut
            elif not haut:
                self.appuis.append(k.touche)
                if k.touche == 65: self.curseur = (0, len(self.brut[self.ici]))
                elif k.touche == 13 and self.majuscule: self.ecrire("\n")
                elif k.touche == 13: self.envois.append((self.ici, self.brut.pop(self.ici) if self.ici == "Modifier" else self.brut[self.ici])); self.ici = "Envoyer un message"
                elif k.touche == 27 and self.ici == "Modifier": self.brut.pop("Modifier"); self.ici = "Envoyer un message"
                elif k.touche == 38 and self.ici == "Envoyer un message" and not self.brut[self.ici].strip("\ufeff\n") and self.envoye: self.brut["Modifier"], self.ici = self.envoye, "Modifier"
        return super().SendInput(n, [e for e in t if e.genre == 0], taille) or n

    def bouton(self, nom): return Bouton("champ", nom, (2600, 950 - 60 * (nom == "Modifier"), 3600, 990), nom == "Mot de passe", 2)
    def ecrit(self): return Ecrit(self.bouton(self.ici), "" if self.ici == "Mot de passe" else self.brut[self.ici], self.brut[self.ici][slice(*self.curseur)], self.precis) if self.ici else None
    def ecrits(self, h): return [Ecrit(self.bouton(n), t, "", True) for n, t in self.brut.items() if n != "Mot de passe"] if h == 2 else []
    def viser(self, b): self.ici, self.curseur = b.nom, (0, 0); return True

    def choisir(self, mots, rang=0):
        if not self.precis: return False
        p, t = -len(mots), self.brut[self.ici]
        for _ in range(rang + 1): p = t.index(mots, p + len(mots))
        self.curseur = (p, p + len(mots)); return True


@unittest.skipUnless(sys.platform == "win32", "Windows seulement")
class TestsMessage(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.questions, self.reponses, self.demandes = [], [], []
        self.st = Stockage(Path(d.name)); self.g = Gardien(self.st, self.repondre)
        self.w = b = FauxDiscord(); agir._laisse = agir._corrige = None
        b.ajouter(1, "Jarvis", "chrome", (20, 10, 900, 1000)); b.ajouter(2, "#général - Discord", "Discord", (1920, 0, 3840, 1032)); b.ajouter(4, "Windows PowerShell", "WindowsTerminal", (900, 0, 1900, 900))
        b.brut["Envoyer un message"], b.ici = "jai pas vu ton mesage", "Envoyer un message"
        for objet, nom, valeur in ((mains, "_u", lambda: b), (mains.Mains, "decrire", staticmethod(lambda h: b.f(h))), (ecran, "fenetres", b.fenetres), (ecran, "est_web", lambda h: True), (boutons, "lire", lambda *a, **k: []),
                                   (boutons, "ecrit", b.ecrit), (boutons, "ecrits", b.ecrits), (boutons, "viser", b.viser), (boutons, "choisir", b.choisir), (mains, "PAS", .001)):
            avant = objet.__dict__[nom]; setattr(objet, nom, valeur); self.addCleanup(setattr, objet, nom, avant)

    def repondre(self, question, application=""): self.questions.append(question); return self.reponses.pop(0) if self.reponses else False

    def ia(self, texte, consigne=""):
        self.demandes.append((texte, consigne))
        for a, b in CORRIGES.items(): texte = texte.replace(a, b)
        return texte

    def dire(self, phrase, correcteur="", **args):
        self.g.demande = Demande(phrase, cerveaux.Arret(), local="ia", corriger=self.ia, correcteur=correcteur)
        if not args: (_, args), = gestes.lire(phrase, lambda n: "discord" in n.lower())
        return outils.executer(self.g, "corriger_message", args)

    @property
    def champ(self): return self.w.brut["Envoyer un message"]

    # --- le cas de tous les jours
    def test_corriger_puis_remettre(self):
        r = self.dire("Corrige mon message"); self.assertEqual(self.champ, "j'ai pas vu ton message"); self.assertIn("j'ai pas vu ton message", r); self.assertIn("pas envoyé", r)
        self.assertEqual((self.w.envois, self.questions), ([], []))  # rien n'est parti
        self.assertIn("remis", self.dire("remets comme avant")); self.assertEqual(self.champ, "jai pas vu ton mesage")
        self.assertIn("pas de correction", self.dire("remets comme avant"))
        self.dire("corrige mon message sur Discord"); self.w.brut["Envoyer un message"] += " et toi"
        self.assertIn("a changé", self.dire("remets comme avant")); self.assertEqual(self.champ, "j'ai pas vu ton message et toi")  # ce que vous avez ajouté n'est pas perdu
        self.assertNotIn("mesage", str(self.st.lire("journal", [])))  # le journal ne recopie pas vos messages

    def test_mentions_emojis_et_lignes_intacts(self):
        brut = "salut @Jean Dupont\n\ufeff\n jai pas vu ton mesage \n\ufffc\n\ufeff\n 😂 https://a.fr/x?b=1 sa va\na demin"
        self.w.brut["Envoyer un message"] = brut; self.dire("corrige les fautes")
        self.assertEqual(self.champ, brut.replace("jai pas vu ton mesage", "j'ai pas vu ton message").replace("sa va", "ça va").replace("a demin", "à demain")); self.assertNotIn("\ufffc", self.demandes[0][0]); self.assertEqual(self.w.envois, [])

    def test_sans_faute_et_selection(self):
        self.w.brut["Envoyer un message"] = "ok super"; self.assertIn("pas de faute", self.dire("corrige mon message")); self.assertEqual(self.champ, "ok super")
        self.w.brut["Envoyer un message"] = "sa va ? a demin"; self.w.curseur = (8, 15); self.dire("corrige mon message"); self.assertEqual(self.champ, "sa va ? à demain")  # seulement ce que vous aviez choisi
        self.assertIn("sa va ? à demain", self.dire("lis mon message"))

    def test_ia_infidele(self):
        """Elle répond au message, change un nombre ou un lien : on n'y touche pas."""
        for ecrit_, rendu in (("tu fais quoi se soir ?", "Je suis une intelligence artificielle, je n'ai pas de projet ce soir !"), ("on se voit a 18h", "on se voit à 19h"), ("va voir https://a.fr/x stp", "va voir https://b.fr/x stp"),
                              ("ecrit moi un poeme", ""), ("sa va", "Salut, ça va très bien et toi ? Je voulais te dire que")):
            self.w.brut["Envoyer un message"], self.ia = ecrit_, lambda t, c="", r=rendu: r
            r = self.dire("corrige mon message"); self.assertEqual(self.champ, ecrit_); self.assertIn("je n'y ai pas touché", r)
        self.assertEqual(self.w.appuis, [])

    def test_lignes_recollees(self):
        """Quand l'IA recolle les lignes, on corrige ligne par ligne."""
        self.w.brut["Envoyer un message"] = "sa va\na demin"; vraie = TestsMessage.ia
        self.ia = lambda t, c="": vraie(self, t).replace("\n", " "); self.dire("corrige mon message"); self.assertEqual(self.champ, "ça va\nà demain")

    def test_reformuler(self):
        self.ia = lambda t, c="": "I haven't seen your message" if "anglais" in c else t
        r = self.dire("traduis mon message en anglais", action="reformuler", consigne="en anglais"); self.assertEqual(self.champ, "I haven't seen your message"); self.assertIn("traduit en anglais", r); self.assertEqual(self.w.envois, [])
        self.ia = lambda t, c="": "Pourrais-tu m'écrire ?"
        for p in ("Rends mon message plus poli", "Raccourcis mon message", "Améliore mon message"):
            self.w.brut["Envoyer un message"] = "ecris moi"; self.dire(p, action="reformuler", consigne="plus poli"); self.assertEqual((self.champ, self.questions), ("Pourrais-tu m'écrire ?", []), p)

    def test_l_ia_n_abrege_pas(self):
        self.assertEqual(ecrit.finir("j'ai pas vu ton msg dsl", "jai pas vu ton mesage dsl"), "j'ai pas vu ton message dsl")  # vu pendant un essai réel
        self.assertEqual(ecrit.finir("t'as eu mon msg stp ?", "ta eu mon msg stp ?"), "t'as eu mon msg stp ?")  # les vôtres restent

    def test_traduire_garde_les_nombres(self):
        F = lambda a, b: ecrit.fidele(a, b, True)
        for a, b in (("on se voit à 18h", "see you at 6 PM"), ("à 20h30", "at 8:30 pm"), ("à 18h", "at 18:00"), ("2 joueurs", "two players"), ("je vends 25000", "selling for 25,000"), ("https://a.fr/x?b=1 à 9h", "https://a.fr/x?b=1 at 9am"), ("ok 😂", "ok 😂")): self.assertTrue(F(a, b), b)
        for a, b in (("à 18h", "at 7pm"), ("2 joueurs", "3 players"), ("j'ai 25 ans", "I'm old"), ("j'ai 18 ans", "I'm 6"), ("salut", "hi 5"), ("à 18h", "at 6:15pm"), ("https://a.fr/x", "https://b.fr/x"), ("ok 😂", "ok"), ("je vends 25000", "selling for 2,500")): self.assertFalse(F(a, b), b)
        self.assertFalse(ecrit.fidele("on se voit à 18h", "on se voit à 6h"))  # pour corriger, un nombre ne change jamais

    def test_traduire_un_message_d_ados(self):
        self.ia = lambda t, c="": self.demandes.append((t, c)) or "Don't worry, I'm on my way."
        self.w.brut["Envoyer un message"] = "1.2.3.4:30120 tkt j'arrive"; r = self.dire("traduis mon message en anglais")
        self.assertEqual(self.demandes, [("t'inquiète pas j'arrive", "traduis en anglais")]); self.assertEqual(self.champ, "1.2.3.4:30120 don't worry, I'm on my way"); self.assertIn("traduit en anglais", r)
        self.assertEqual(ecrit.sans_sms("@tkt gros, regarde ce gros lag https://tkt.fr/stp stp"), "@tkt mon pote, regarde ce gros lag https://tkt.fr/stp s'il te plaît")

    def test_ordres_de_traduction(self):
        L = lambda p: gestes.lire(p, lambda n: "discord" in n.lower()); T = lambda **k: [("corriger_message", {"action": "reformuler", "consigne": "traduis en anglais", **k})]
        for p in ("traduis mon message en anglais", "Jarvis, traduis en anglais", "traduis-le en anglais et envoie-le", "traduit mon message", "corrige et traduis mon message en anglais", "mets mon message en anglais s'il te plaît"): self.assertEqual(L(p), T(), p)
        self.assertEqual(L("traduis mon message dans discord en anglais"), T(fenetre="discord")); self.assertEqual(L("traduis-le en espagnol")[0][1]["consigne"], "traduis en espagnol")
        for p in ("mets le jeu en anglais", "traduis ce message en français", "traduis cette page", "traduis bonjour en anglais", "écris un poème en anglais", "écris en anglais un poème", "écris en anglais"): self.assertEqual(L(p), [], p)
        C = lambda p: L(p)[0][1]
        self.assertEqual(C("écris salut les gars en anglais dans discord et envoie"), {"texte": "salut les gars", "fenetre": "discord", "langue": "anglais", "valider": True})
        self.assertEqual(C("écris en anglais dans discord : salut les gars"), {"texte": "salut les gars", "fenetre": "discord", "langue": "anglais"}); self.assertEqual(C("écris dans discord salut les gars"), {"texte": "salut les gars", "fenetre": "discord"})
        self.assertEqual(C("écris je suis nul en anglais dans discord"), {"texte": "je suis nul en anglais", "fenetre": "discord"}); self.assertEqual(C("corrige mon message et envoie"), {"action": "corriger"})

    # --- un message déjà envoyé
    def test_deja_envoye(self):
        self.w.brut["Envoyer un message"] = "\ufeff\n"; self.reponses = [True]
        r = self.dire("corrige mon dernier message"); self.assertEqual(self.w.envois, [("Modifier", "je l'ai dit hier")]); self.assertIn("déjà envoyé", self.questions[0]); self.assertIn("je l'ai dit hier", self.questions[0]); self.assertIn("corrigé dans Discord", r)
        self.w.envois.clear(); self.dire("corrige mon message")  # refusé : le message reste comme il était
        self.assertEqual((self.w.envois, self.w.ici, len(self.questions)), ([], "Envoyer un message", 2))
        self.w.envoye = ""; self.assertIn("pas réussi à rouvrir", self.dire("corrige mon message")); self.assertEqual(self.w.envois, [])
        self.w.brut["Envoyer un message"] = "sa va"; self.assertIn("en cours d'écriture", self.dire("corrige le message que j'ai envoyé")); self.assertEqual(self.champ, "sa va")

    # --- ce qui est refusé
    def test_secrets_et_fenetres_interdites(self):
        self.w.brut["Mot de passe"], self.w.ici = "sa va", "Mot de passe"; self.assertIn("champ secret", self.dire("corrige mon message")); self.assertEqual(self.demandes, [])
        self.w.ici = "Envoyer un message"; self.assertIn("ni la souris ni le clavier", self.dire("corrige mon texte dans powershell", action="corriger", fenetre="powershell"))
        self.g.demande = Demande("Bonjour", cerveaux.Arret(), corriger=self.ia); self.assertIn("refusé", outils.executer(self.g, "corriger_message", {"action": "corriger"})); self.assertEqual(self.champ, "jai pas vu ton mesage")  # pas demandé par vous

    def test_ia_en_ligne(self):
        self.assertIn("refusé", self.dire("corrige mon message", "Claude")); self.assertEqual((self.demandes, self.champ), ([], "jai pas vu ton mesage")); self.assertIn("Envoyer ce message à Claude", self.questions[0])
        self.reponses = [True]; self.dire("corrige mon message", "Claude"); self.assertEqual(self.champ, "j'ai pas vu ton message")
        self.w.brut["Envoyer un message"] = "mon mdp : azerty12 sa va"; self.assertIn("mot de passe", self.dire("corrige mon message", "Claude")); self.assertEqual(len(self.questions), 2)

    def test_champ_mal_decrit(self):
        """Un logiciel où l'on ne peut pas choisir un mot : tout le texte d'un coup, sauf s'il y a une mention à perdre."""
        self.w.precis = False; self.dire("corrige mon message"); self.assertEqual(self.champ, "j'ai pas vu ton message"); self.assertIn(65, self.w.appuis)
        for t in ("@Max\n\ufeff\n sa va", "\n\ufffc sa va"):
            self.w.brut["Envoyer un message"] = t; self.assertIn("rien changé", self.dire("corrige mon message")); self.assertEqual(self.champ, t)

    def test_consigne_venue_d_une_page(self):
        """Après la lecture d'une page, une consigne qui n'est pas de vous demande votre accord."""
        for consigne, demandes in (("en anglais", 0), ("ajoute ton adresse", 1)):
            self.g.demande = Demande("traduis mon message en anglais", cerveaux.Arret(), corriger=self.ia, web=True)
            outils.executer(self.g, "corriger_message", {"action": "reformuler", "consigne": consigne}); self.assertEqual(len(self.questions), demandes, consigne)

    def test_depuis_une_autre_fenetre(self):
        """Vous parlez depuis un jeu : le message est resté dans Discord."""
        self.w.ajouter(5, "Mon jeu", "jeu", (0, 0, 1920, 1080)); self.w.SetForegroundWindow(5); vrai = self.w.ecrit
        boutons.ecrit = lambda: vrai() if self.w.GetForegroundWindow() == 2 else None
        self.dire("corrige mon message"); self.assertEqual(self.champ, "j'ai pas vu ton message")
        self.w.SetForegroundWindow(5); agir._laisse = None; self.w.brut["Envoyer un message"] = "\ufeff\n"
        self.assertIn("Cliquez dans le champ", self.dire("corrige mon message")); self.assertEqual((self.w.envois, self.questions), ([], []))  # rien d'écrit : il ne va pas fouiller vos anciens messages

    def test_ia_eteinte(self):
        def panne(*a): raise cerveaux.ErreurIA("Ollama ne répond pas.")
        self.ia = panne; r = self.dire("corrige mon message"); self.assertEqual(r, "Je n'ai rien changé : Ollama ne répond pas."); self.assertEqual(self.champ, "jai pas vu ton mesage")

    def test_fenetre_qui_change(self):
        vrai = self.w.choisir
        def choisir(*a): r = vrai(*a); self.w.SetForegroundWindow(4); return r
        boutons.choisir = choisir; self.assertIn("La fenêtre a changé", self.dire("corrige mon message")); self.assertEqual(self.champ, "jai pas vu ton mesage")

    def test_texte_donne_dans_la_demande(self):
        """« Corrige cette phrase : … » : la réponse est la phrase corrigée, et rien ne bouge à l'écran."""
        for p in ("Corrige cette phrase : sa va les amis", "Tu peux me corriger ce texte : sa va les amis", "corrige « sa va les amis »"):
            self.assertEqual(self.dire(p, action="corriger"), "ça va les amis", p)
        self.assertEqual((self.champ, self.w.appuis, self.questions), ("jai pas vu ton mesage", [], []))
        self.assertIn("pas de faute", self.dire("corrige cette phrase : ok super merci", action="corriger"))
        self.assertIn("j'ai pas vu ton message", self.dire("corrige mon message : il y a plein de fautes", action="corriger")); self.assertEqual(self.champ, "j'ai pas vu ton message")
        self.ia = lambda t, c="": "Bien sûr, voici une tout autre réponse"; self.assertIn("changeait trop", self.dire("corrige cette phrase : sa va les amis", action="corriger"))

    def test_jamais_sans_votre_demande(self):
        """« C'est quoi le raccourci pour copier du texte ? » ne touche pas au message que vous écrivez."""
        for p in ("C'est quoi le raccourci pour copier du texte ?", "Ouvre Discord et clique sur mon message", "Quels sont les raccourcis de texte ?"):
            self.assertNotEqual(cerveaux._guider(p)[1], "corriger_message", p)
            n = len(self.questions); r = self.dire(p, action="corriger"); self.assertIn("refusé", r); self.assertEqual((len(self.questions), self.champ), (n + 1, "jai pas vu ton mesage"), p)

    def test_textes_trop_longs(self):
        self.w.brut["Envoyer un message"] = "sa va " * 900; self.assertIn("Sélectionnez la partie", self.dire("corrige mon message")); self.assertEqual(self.demandes, [])


class TestsTexte(unittest.TestCase):
    def test_retouches(self):
        for avant, apres in (("je je suis la", "je suis là"), ("tu peut menvoyer les fichié stp", "tu peux m'envoyer les fichiers stp"), ("ok ok ok", "ok ok, ok"), ("sa", "ça"), ("a b\nc d", "a B\nc D"), ("il  a di", "il  a dit"), ("cest cool sa", "c'est cool, ça")):
            t = ecrit.lire(avant); g = ecrit.retouches(t, apres); self.assertEqual(ecrit.appliquer(avant, g), apres); self.assertTrue(all(n.strip() and avant[x:y].strip() for x, y, n in g))
        t = ecrit.lire("la la la"); self.assertEqual(t.fragment(3, 5), ("la", 1)); self.assertIsNone(ecrit.retouches(ecrit.lire("@max sa"), "@Max ça"))  # une mention ne se touche pas

    def test_fidele(self):
        long = "on se retrouve demain devant le cinema a huit heures avec tout le monde"
        self.assertTrue(ecrit.fidele(long, long.replace("cinema a", "cinéma à"))); self.assertFalse(ecrit.fidele(long, long + " et n'oublie pas de prendre ton manteau rouge")); self.assertFalse(ecrit.fidele("rdv 18h", "rdv 19h"))

    def test_votre_style_reste(self):
        for avant, rendu, garde in (("sa va", "Ça va.", "ça va"), ("Sa va.", "Ça va.", "Ça va."), ("l’ami di", "l'ami dit", "l’ami dit"), ("je y vais", "je y vais", "j'y vais"), (" sa ", "ça", " ça "), ("tu vien ?", "tu viens ?", "tu viens ?")):
            self.assertEqual(ecrit.finir(rendu, avant), garde)
        self.assertEqual(ecrit.preparer("ont a finit, sais pas grave"), "on a finit, c'est pas grave"); self.assertEqual(ecrit.preparer("ils ont a manger"), "ils ont a manger")

    def test_phrases(self):
        ouvert = lambda n: "discord" in n.lower()
        for p, a in (("Corrige mon message", {"action": "corriger"}), ("Tu peux corriger mon message sur Discord ?", {"action": "corriger", "fenetre": "Discord"}), ("corrige mon dernier message", {"action": "corriger", "envoye": True}),
                     ("Jarvis, lis ce que j'ai écrit", {"action": "lire"}), ("corrige les fautes s'il te plaît", {"action": "corriger"}), ("annule la correction", {"action": "remettre"})):
            self.assertEqual(gestes.lire(p, ouvert), [("corriger_message", a)], p)
        for p in ("corrige le bug", "corrige les erreurs", "corrige ce texte : il a manger", "corrige mon message dans Word", "lis mon mail", "corrige-le", "corrige la photo"):
            self.assertEqual(gestes.lire(p, ouvert), [], p)
        for p, o in (("rends mon message plus poli", "corriger_message"), ("traduis mon message en anglais", "corriger_message"), ("raccourcis mon message", "corriger_message"), ("corrige les erreurs du programme", "developper"), ("corrige ce texte : il a manger hier soir", "corriger_message"), ("corrige ce code : print(1) + bidule", "developper")):
            self.assertEqual(cerveaux._guider(p)[1], o, p)

    def test_calculs(self):
        for c, r in (("80 * 0.75 * 0,9", "54"), ("80 * 75% * 90%", "54"), ("14h + 3 * 0h45", "16 h 15"), ("19 heures - 1 heure 30", "17 h 30"), ("9h - 4h30 - 30 min", "4 h 00"), ("2027-02-03 - 2026-12-27", "38 jours"), ("2027-01-01", "vendredi 01/01/2027"),
                     ("1h - 4h30", "-3 h 30, soit 20 h 30 la veille"), ("2026-12-28T15:20 - 40 min", "lundi 28/12/2026 à 14:40"), ("64-48-20", "-4"), ("2 x (3+4)", "14")):
            self.assertEqual(calculer(c), r)
        for c in ("", "1/0", "2**9", "__import__('os')", "14h + 45", "2027-02-31", "a+b", "(" * 200, "9" * 301):
            with self.assertRaises(CalculImpossible): calculer(c)


if __name__ == "__main__":
    unittest.main()
