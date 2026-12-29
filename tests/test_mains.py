"""Souris, clavier, fenêtres : essayés sur un faux bureau à deux écrans. Aucun de ces essais ne bouge votre vraie souris."""
import ctypes
import sys
import tempfile
import threading
import time
import unittest
from ctypes import wintypes as w
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from noyau import agir, boutons, cerveaux, ecran, gestes, mains, outils  # noqa: E402
from noyau.boutons import Bouton  # noqa: E402
from noyau.ecran import Fenetre  # noqa: E402
from noyau.gardien import Demande, Gardien  # noqa: E402
from noyau.stockage import Stockage  # noqa: E402

GAUCHE, DROITE = (0, 0, 1920, 1080), (1920, 0, 3840, 1080)


class FauxWindows:
    """Ce que Windows ferait des gestes : une souris, un clavier, des fenêtres empilées."""
    def __init__(self):
        self.souris, self.touche, self.clics, self.tape, self.appuis, self.crans = (500, 500), 0, [], "", [], 0
        self.pile, self.reduites, self.grandes, self.tetues, self.boutons, self.quand, self.choisi, self.champs = [], set(), set(), set(), {}, {}, None, {}
        self.apres_envoi, self.classes, self.cage = lambda: None, {}, (0, 0, 3840, 1080)

    def ajouter(self, h, titre, programme, zone, *noms):
        self.pile.append(Fenetre(h, titre, programme, zone, titre == "Jarvis"))
        self.boutons[h] = [Bouton(g, n, z, s, h) for g, n, z, s in noms]

    def f(self, h): return next((f for f in self.pile if f.poignee == h), None)
    def changer(self, h, **k): i = self.pile.index(self.f(h)); self.pile[i] = Fenetre(**{**vars(self.pile[i]), **k})

    def fenetres(self, reduites=False):
        return [Fenetre(**{**vars(f), "reduite": f.poignee in self.reduites}) for f in self.pile if reduites or f.poignee not in self.reduites]

    # --- les fonctions de Windows que mains.py appelle
    def SendInput(self, n, t, taille):
        for e in t:
            if e.genre == 0:
                s = e.un.s
                if s.quoi & 0x8000: self.souris = s.dx * 3840 // 65536, s.dy * 1080 // 65536
                if s.quoi & (2 | 8): self.clic(s.quoi)
                if s.quoi & 0x800: self.crans += ctypes.c_int32(s.molette).value // 120
            else:
                k = e.un.k
                if k.quoi & 4 and not k.quoi & 2: self.tape += chr(k.code)
                elif not k.quoi & 2:
                    self.appuis.append(k.touche)
                    if k.touche == 13 and "entree" in self.quand: self.quand["entree"]()
        self.apres_envoi()
        return n

    def clic(self, quoi):
        h = self.WindowFromPoint(w.POINT(*self.souris)); x, y = self.souris
        b = next((b for b in self.boutons.get(h, []) if b.zone[0] <= x < b.zone[2] and b.zone[1] <= y < b.zone[3]), None)
        self.clics.append((h, b.nom if b else "", "droit" if quoi & 8 else "gauche")); self.SetForegroundWindow(h)
        if b and b.genre == "champ": self.choisi = b
        if b and b.nom in self.quand: self.quand[b.nom]()

    def GetCursorPos(self, p): p._obj.x, p._obj.y = self.souris
    def GetAsyncKeyState(self, k): v, self.touche = self.touche, 0; return v
    def GetSystemMetrics(self, k): return {76: 0, 77: 0, 78: 3840, 79: 1080}[k]

    def WindowFromPoint(self, p):
        return next((f.poignee for f in self.fenetres() if f.zone[0] <= p.x < f.zone[2] and f.zone[1] <= p.y < f.zone[3]), None)

    def GetAncestor(self, h, _): return h
    def GetForegroundWindow(self): return self.pile[0].poignee if self.pile else 0
    def GetClassNameW(self, h, b, n): b.value = self.classes.get(getattr(h, "value", h), "Fenetre")
    def GetClipCursor(self, r): r._obj.left, r._obj.top, r._obj.right, r._obj.bottom = self.cage; return 1
    def SetForegroundWindow(self, h): f = self.f(h); self.pile.remove(f); self.pile.insert(0, f)
    def IsIconic(self, h): return h in self.reduites
    def IsZoomed(self, h): return h in self.grandes
    def IsWindow(self, h): return self.f(h) is not None
    IsWindowVisible = IsWindow

    def ShowWindowAsync(self, h, quoi):
        (self.reduites.add if quoi == 6 else self.reduites.discard)(h); (self.grandes.add if quoi == 3 else self.grandes.discard)(h)

    def PostMessageW(self, h, quoi, *_):
        if quoi == 0x10 and h not in self.tetues: self.pile.remove(self.f(h))

    def SetWindowPos(self, h, _, x, y, l, t, __): self.changer(h, zone=(x, y, x + l, y + t))
    def GetWindowRect(self, h, r): r._obj.left, r._obj.top, r._obj.right, r._obj.bottom = self.f(h).zone
    def MonitorFromPoint(self, p, _): return 1 if p.x < 1920 else 2

    def GetMonitorInfoW(self, m, i):
        z = i._obj.libre; z.left, z.top, z.right, z.bottom = (0, 0, 1920, 1032) if m == 1 else (1920, 0, 3840, 1032)
        z = i._obj.zone; z.left, z.top, z.right, z.bottom = (0, 0, 1920, 1080) if m == 1 else (1920, 0, 3840, 1080)


@unittest.skipUnless(sys.platform == "win32", "Windows seulement")
class Tests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.questions, self.reponses = [], []
        self.st = Stockage(Path(d.name)); self.g = Gardien(self.st, self.repondre)
        self.w = b = FauxWindows(); agir._laisse = None
        b.ajouter(1, "Jarvis", "chrome", (20, 10, 900, 1000), ("bouton", "Autoriser", (100, 100, 200, 140), False))
        b.ajouter(2, "Amis - Discord", "Discord", (1920, 0, 3840, 1032), ("bouton", "Paramètres utilisateur", (2200, 950, 2240, 990), False), ("bouton", "Rejoindre", (3000, 500, 3100, 540), False),
                  ("champ", "Envoyer un message", (2600, 950, 3600, 990), False), ("bouton", "Supprimer le salon", (3000, 100, 3100, 140), False), ("bouton", "Fermer", (3790, 0, 3840, 30), False))
        b.ajouter(3, "Boutique - Opera", "opera", (1920, 0, 3840, 1032), ("champ", "Rechercher", (2500, 60, 3000, 90), False), ("champ", "Mot de passe", (2500, 200, 3000, 230), True), ("bouton", "Payer 20 €", (2500, 300, 2700, 340), False),
                  ("bouton", "Menu", (1940, 60, 1980, 90), False), ("bouton", "Menu", (3700, 60, 3740, 90), False), ("bouton", "Panier", (3600, 60, 3640, 90), False))
        b.ajouter(4, "Windows PowerShell", "WindowsTerminal", (900, 0, 1900, 900))
        self.vu, self.sens = [], []
        def lire(liste, *a, **k): return [x for h in liste for x in b.boutons.get(h, [])]
        def decrire(h): return b.f(h)
        for objet, nom, valeur in ((mains, "_u", lambda: b), (mains.Mains, "decrire", staticmethod(decrire)), (ecran, "fenetres", b.fenetres), (ecran, "ecrans", lambda: [GAUCHE, DROITE]), (ecran, "volantes", lambda f: []),
                                   (ecran, "est_web", lambda h: True), (ecran, "barre", lambda: 0), (boutons, "lire", lire), (boutons, "choisi", lambda: b.choisi), (boutons, "contenu", lambda: b.tape),
                                   (boutons, "sous", lambda x, y: next((k for k in b.boutons.get(b.WindowFromPoint(w.POINT(x, y)), []) if k.zone[0] <= x < k.zone[2] and k.zone[1] <= y < k.zone[3]), None)),
                                   (agir, "PATIENCE", .1), (mains, "PAS", .001), (agir.Ordinateur, "photographier", lambda s, f: (self.vu.append(f.titre) or b"image", f.zone)), (ecran, "_photographier", self.pas_de_photo)):
            avant = objet.__dict__[nom]; setattr(objet, nom, valeur); self.addCleanup(setattr, objet, nom, avant)

    def pas_de_photo(self, *a): raise OSError

    def repondre(self, question, application=""):
        self.questions.append(question)
        return self.reponses.pop(0) if self.reponses else False

    def dire(self, texte, nom, /, **args):
        self.arret = cerveaux.Arret()
        self.g.demande = Demande(texte, self.arret, local="ia")
        return outils.executer(self.g, nom, args)

    def clic(self, cible, texte=None): return self.dire(texte or f"clique sur {cible}", "utiliser_souris", geste="cliquer", cible=cible)

    # --- la souris
    def test_trajet(self):
        for depart, but in (((100, 100), (3700, 900)), ((3000, 5), (10, 1070)), ((5, 5), (6, 5)), ((9, 9), (9, 9))):
            t = mains.trajet(depart, but, [GAUCHE, DROITE]); self.assertEqual(t[-1], but); self.assertLessEqual(len(t), 70)
            pas = [abs(a[0] - b[0]) for a, b in zip(t, t[1:])]; self.assertLess(max(pas, default=0), 130)  # on la voit glisser, elle ne saute pas
        for bureau in ((0, 0, 3840, 1080), (-1920, -300, 4480, 1740), (0, 0, 1366, 768)):
            for x in range(bureau[0], bureau[0] + bureau[2], 3):
                self.assertEqual(mains.vers_absolu(x, bureau[1], bureau)[0] * bureau[2] // 65536 + bureau[0], x)
        self.assertEqual(mains.borner(1930, 1200, [GAUCHE, (1920, 200, 3200, 900)]), (1919, 1079)); self.assertEqual(mains.borner(2500, 1200, [GAUCHE, (1920, 200, 3200, 900)]), (2500, 899))  # un écran plus petit : la souris reste visible

    def test_d_un_ecran_a_l_autre(self):
        for vers, x in (("droite", 2880), ("principal", 960), ("deuxième", 2880), ("autre", 960), ("gauche", 960)):
            self.assertIn("J'y suis", self.dire("va sur l'écran", "utiliser_souris", geste="deplacer", ecran=vers)); self.assertEqual(self.w.souris, (x, 540), vers)
        self.dire("va", "utiliser_souris", geste="deplacer", ecran="droite en haut à gauche"); self.assertEqual(self.w.souris, (2074, 86))
        self.assertEqual(self.w.clics, [])
        ecran.ecrans = lambda: [GAUCHE]
        self.assertIn("un seul écran", self.dire("va sur l'écran", "utiliser_souris", geste="deplacer", ecran="droite"))

    def test_cliquer_puis_verifier(self):
        self.w.quand["Paramètres utilisateur"] = lambda: self.w.boutons[2].append(Bouton("bouton", "Mon compte", (2000, 100, 2100, 130), False, 2))
        r = self.clic("les paramètres"); self.assertEqual(self.w.clics, [(2, "Paramètres utilisateur", "gauche")]); self.assertIn("« Mon compte »", r)  # il dit ce qui a changé
        r = self.clic("les paramètres"); self.assertIn("rien changer", r)  # et le dit aussi quand rien ne change
        self.assertEqual((self.questions, self.vu), ([], []))  # ni question, ni regard sur l'écran
        self.dire("clic droit", "utiliser_souris", geste="clic_droit"); self.dire("double-clique", "utiliser_souris", geste="double_clic")
        self.assertEqual([c[2] for c in self.w.clics[2:]], ["droit", "gauche", "gauche"])
        self.assertEqual([x["etat"] for x in self.g.journal()], ["fait"] * 4)

    def test_dans_le_doute_ne_clique_pas(self):
        self.w.SetForegroundWindow(3)
        r = self.clic("Menu"); self.assertIn("en haut à gauche", r); self.assertIn("en haut à droite", r); self.assertIn("Lequel ?", r); self.assertEqual(self.w.clics, [])
        self.clic("le menu en haut à droite"); self.assertEqual(self.w.souris, (3720, 75))
        vrai = cerveaux.pointer; self.addCleanup(setattr, cerveaux, "pointer", vrai)
        cerveaux.pointer = lambda *a: None
        self.assertIn("nulle part", self.clic("la licorne")); self.assertEqual(len(self.w.clics), 1)
        cerveaux.pointer = lambda *a: (.5, .5)  # l'IA l'a vue sur l'image
        self.clic("la licorne"); self.assertEqual(self.w.souris, (2880, 516)); self.assertEqual(len(self.vu), 2)
        self.g.permettre("ecran", "", "jamais")
        self.assertIn("coupé l'accès à l'écran", self.clic("le dragon")); self.assertEqual((len(self.w.clics), len(self.vu)), (2, 2))

    def test_gestes_sensibles(self):
        self.assertIn("refusé", self.clic("supprimer le salon")); self.assertEqual(self.w.clics, []); self.assertIn("Supprimer le salon", self.questions[0])
        self.reponses = [True]; self.clic("supprimer le salon"); self.assertEqual(len(self.w.clics), 1)
        self.assertIn("fait avec votre accord", [x["etat"] for x in self.g.journal()])
        self.w.SetForegroundWindow(3); self.reponses = [True] * 5
        self.assertIn("argent", self.clic("payer")); self.assertEqual(len(self.w.clics), 1)  # même avec un accord
        self.clic("panier"); self.assertEqual((len(self.w.clics), len(self.questions)), (2, 2))
        for nom in ("Envoyer", "Installer", "Tout accepter", "Se déconnecter", "Appel vocal", "Publier", "Delete", "Quitter le serveur", "Oui"): self.assertTrue(agir._SENSIBLE.search(agir.simple(nom)), nom)
        for nom in ("Paramètres", "Mes commandes", "Format", "Publications", "Annuler", "Accueil", "Mode sombre", "Rechercher", "Téléchargements", "Appels"):
            self.assertFalse(agir._SENSIBLE.search(agir.simple(nom)) or agir._PAYER.search(agir.simple(nom)), nom)

    def test_endroits_interdits(self):
        self.reponses = [True] * 9
        self.w.SetForegroundWindow(4); self.assertIn("ni la souris ni le clavier", self.dire("tape bonjour", "utiliser_clavier", texte="bonjour"))
        self.w.SetForegroundWindow(1); self.w.souris = 150, 120  # la souris est sur « Autoriser », dans la fenêtre de Jarvis
        self.assertIn("propre fenêtre", self.dire("clique", "utiliser_souris", geste="cliquer"))
        self.assertIn("pas de fenêtre", self.dire("ferme jarvis", "gerer_fenetre", action="fermer", fenetre="Jarvis"))
        self.assertEqual((self.w.clics, self.w.tape, len(self.w.pile)), ([], "", 4))
        for f in (Fenetre(9, "Jarvis - Google Chrome", "chrome", GAUCHE, False), Fenetre(9, "Exécuter", "explorer", GAUCHE, False), Fenetre(9, "Éditeur du Registre", "regedit", GAUCHE, False),
                  Fenetre(9, "Administrateur", "", GAUCHE, False), Fenetre(9, "Mon coffre", "Bitwarden", GAUCHE, False), None):
            self.assertTrue(mains.Mains.interdite(f), f)
        self.assertFalse(mains.Mains.interdite(Fenetre(9, "Recette de Jarvis - Google Chrome", "chrome", GAUCHE, False)))
        self.w.ajouter(5, "Rechercher", "SearchHost", GAUCHE); self.w.SetForegroundWindow(5)
        self.assertIn("menu Démarrer", self.dire("tape cmd", "utiliser_clavier", texte="cmd"))
        for t in ("windows+r", "ctrl+alt+suppr", "alt+f4", "windows+x", "ctrl+maj+échap"):
            with self.assertRaises(mains.GesteImpossible, msg=t): mains.lire_touches(t)

    # --- l'arrêt
    def test_reprendre_la_souris(self):
        n = []
        def bousculer():
            n.append(1)
            if len(n) == 15: self.w.souris = 1200, 900
        self.w.apres_envoi = bousculer
        self.assertEqual(self.clic("les paramètres"), "Arrêté."); self.assertEqual(self.w.clics, []); self.assertIn("repris la souris", self.arret.raison); self.assertLess(len(n), 18)

    def test_echap_et_stop(self):
        def presser():
            if len(self.w.clics) == 0: self.w.touche = -32767
        self.w.apres_envoi = presser
        self.assertEqual(self.clic("les paramètres"), "Arrêté."); self.assertEqual(self.w.clics, []); self.assertIn("Échap", self.arret.raison)
        self.w.apres_envoi = lambda: self.arret.arreter()  # « arrête », dit à voix haute
        self.assertEqual(self.dire("tape bonjour", "utiliser_souris", geste="deplacer", ecran="droite"), "Arrêté."); self.assertEqual(self.arret.raison, "")
        self.w.apres_envoi = lambda: None; o = agir.Ordinateur(self.g, Demande("x", cerveaux.Arret()))
        with o:  # même quand Jarvis réfléchit entre deux gestes, dès qu'il se sert de la souris
            o.mains.surveiller()
            self.w.souris = 10, 10; time.sleep(.1); self.assertTrue(o.arret.demande.is_set())

    def test_repondre_a_une_question_n_arrete_pas(self):
        def repondre(q, a=""): self.w.souris = 300, 300; time.sleep(.1); return True  # vous allez cliquer sur « Autoriser »
        self.g.confirmer = repondre
        self.clic("supprimer le salon"); self.assertEqual(len(self.w.clics), 1)

    def test_une_fenetre_passe_devant(self):
        n = []
        def surgir():
            n.append(1)
            if len(n) == 10: self.w.ajouter(7, "Appel entrant", "Teams", DROITE); self.w.SetForegroundWindow(7)
        self.w.SetForegroundWindow(2); self.w.apres_envoi = surgir
        self.assertIn("passée devant", self.clic("les paramètres")); self.assertEqual(self.w.clics, [])

    # --- le clavier
    def test_ecrire(self):
        self.w.SetForegroundWindow(3)
        r = self.dire("tape chaussures rouges dans rechercher", "utiliser_clavier", texte="chaussures rouges", champ="rechercher", valider=True)
        self.assertEqual((self.w.tape, self.w.appuis, self.questions), ("chaussures rouges", [13], [])); self.assertIn("J'ai écrit", r)  # une recherche : sans question
        self.w.tape = ""; self.assertIn("champ secret", self.dire("tape azerty", "utiliser_clavier", texte="azerty", champ="mot de passe")); self.assertEqual(self.w.tape, "")
        self.assertIn("numéro de carte", self.dire("tape 4970 1012 3456 7890", "utiliser_clavier", texte="4970 1012 3456 7890")); self.assertEqual(self.w.tape, "")
        self.w.quand["Rechercher"] = lambda: setattr(self.w, "choisi", self.w.boutons[3][1])  # la page saute au champ suivant
        self.assertIn("je n'écris pas", self.dire("tape salut dans rechercher", "utiliser_clavier", texte="salut", champ="rechercher")); self.assertEqual(self.w.tape, ""); self.w.quand.clear()
        self.w.SetForegroundWindow(2); self.w.choisi = self.w.boutons[2][2]
        self.assertIn("refusé", self.dire("écris salut et envoie", "utiliser_clavier", texte="salut", valider=True)); self.assertIn("envoyer « salut »", self.questions[-1]); self.assertEqual(self.w.tape, "")
        self.reponses = [True]; self.w.appuis = []; self.dire("écris salut et envoie", "utiliser_clavier", texte="salut", valider=True); self.assertEqual((self.w.tape, self.w.appuis), ("salut", [13]))
        self.dire("écris un petit mot gentil dans discord", "utiliser_clavier", texte="Vous êtes formidables"); self.assertIn("formidables", self.questions[-1]); self.assertEqual(self.w.tape, "salut")  # ces mots viennent de l'IA
        self.w.choisi = Bouton("bouton", "Rejoindre", (0, 0, 9, 9)); self.assertIn("Aucun champ", self.dire("tape salut", "utiliser_clavier", texte="salut")); self.assertEqual(self.w.tape, "salut")

    def test_dans_le_bon_logiciel(self):
        """L'IA oublie de dire où : le programme relit votre phrase, sinon le texte partirait dans la fenêtre de devant."""
        self.w.SetForegroundWindow(3); self.w.choisi = self.w.boutons[2][2]
        self.dire("Écris bonjour dans Discord", "utiliser_clavier", texte="bonjour"); self.assertEqual((self.w.tape, self.w.pile[0].poignee), ("bonjour", 2))
        self.assertIn("pas de fenêtre", self.dire("écris bonjour dans Word", "utiliser_clavier", texte="bonjour", fenetre="Word")); self.assertEqual(self.w.tape, "bonjour")

    def test_changer_de_fenetre_pendant_l_ecriture(self):
        self.w.SetForegroundWindow(2); self.w.choisi = self.w.boutons[2][2]
        def partir():
            if len(self.w.tape) == 3: self.w.SetForegroundWindow(4)
        self.w.apres_envoi = partir
        self.assertIn("changé pendant", self.dire("tape rm -rf dossier", "utiliser_clavier", texte="rm -rf dossier")); self.assertEqual(self.w.tape, "rm ")

    def test_barre_d_espace(self):
        self.w.SetForegroundWindow(2); self.w.choisi = self.w.boutons[2][3]  # « Supprimer le salon » est sélectionné
        self.assertIn("refusé", self.dire("appuie sur espace", "utiliser_clavier", touches="espace")); self.assertEqual(self.w.appuis, [])
        self.w.choisi = self.w.boutons[2][2]; self.dire("appuie sur espace", "utiliser_clavier", touches="espace"); self.assertEqual(self.w.appuis, [32])

    def test_la_suite_vient_de_vos_mots(self):
        """Un bouton lu à l'écran ne peut pas souffler le geste suivant à l'IA."""
        self.clic("les paramètres"); self.assertIn("refusé", outils.executer(self.g, "utiliser_souris", {"geste": "cliquer", "cible": "Rejoindre"})); self.assertIn("à l'écran", self.questions[-1])
        self.clic("les paramètres", "clique sur les paramètres et sur rejoindre"); outils.executer(self.g, "utiliser_souris", {"geste": "cliquer", "cible": "Rejoindre"}); self.assertEqual(len(self.questions), 1)

    def test_bouger_apres_le_clic(self):
        self.w.quand["Paramètres utilisateur"] = lambda: threading.Timer(.02, lambda: setattr(self.w, "souris", (9, 9))).start(); agir.PATIENCE = .3
        self.assertIn("J'ai cliqué", self.clic("les paramètres")); self.assertFalse(self.arret.demande.is_set())

    def test_touches(self):
        self.w.SetForegroundWindow(2)
        self.dire("appuie sur échap", "utiliser_clavier", touches="Échap"); self.assertEqual((self.w.appuis, self.questions), ([27], [])); self.assertFalse(self.arret.demande.is_set())  # son propre Échap ne l'arrête pas
        self.assertIn("refusé", self.dire("appuie sur entrée", "utiliser_clavier", touches="entrée")); self.assertIn("refusé", self.dire("appuie sur suppr", "utiliser_clavier", touches="suppr")); self.assertEqual(self.w.appuis, [27])
        self.assertEqual([mains.lire_touches(t) for t in ("contrôle C", "ctrl+maj+t", "la touche entrée", "F5", "flèche bas")], [(17, 67), (16, 17, 84), (13,), (116,), (40,)])

    # --- les fenêtres
    def test_fenetres(self):
        self.assertIn("y est", self.dire("déplace discord", "gerer_fenetre", action="deplacer", fenetre="Discord", ecran="gauche")); self.assertEqual(self.w.f(2).zone, (0, 0, 1920, 1032))
        self.w.grandes.add(3); self.dire("mets opera", "gerer_fenetre", action="deplacer", fenetre="opera", ecran="principal"); self.assertIn(3, self.w.grandes); self.assertEqual(self.w.f(3).zone[0], 0)
        self.assertIn("réduite", self.dire("réduis discord", "gerer_fenetre", action="reduire", fenetre="discord"))
        self.assertIn("devant vous", self.dire("affiche discord", "gerer_fenetre", action="afficher", fenetre="discord")); self.assertEqual(self.w.pile[0].poignee, 2)
        self.assertIn("agrandie", self.dire("agrandis", "gerer_fenetre", action="agrandir")); self.assertIn(2, self.w.grandes)
        self.w.tetues.add(2); self.assertIn("encore là", self.dire("ferme discord", "gerer_fenetre", action="fermer", fenetre="Discord"))
        self.w.tetues.clear(); self.assertIn("est fermée", self.dire("ferme discord", "gerer_fenetre", action="fermer", fenetre="Discord")); self.assertIsNone(self.w.f(2))
        self.assertIn("pas de fenêtre", self.dire("ferme photoshop", "gerer_fenetre", action="fermer", fenetre="Photoshop")); self.assertEqual(len(self.w.pile), 3)

    def test_cette_fenetre(self):
        self.w.ajouter(6, "Notes", "notepad", (100, 100, 1500, 900)); self.w.SetForegroundWindow(6); self.w.SetForegroundWindow(1)
        self.dire("va sur l'écran de droite", "utiliser_souris", geste="deplacer", ecran="droite")
        self.dire("réduis cette fenêtre", "gerer_fenetre", action="reduire"); self.assertEqual(self.w.reduites, {2})  # celle où il vient d'aller, pas celle de devant
        self.w.reduites.clear(); self.w.SetForegroundWindow(1)
        self.dire("mets discord à gauche", "gerer_fenetre", action="deplacer", fenetre="discord", ecran="gauche"); self.dire("agrandis cette fenêtre", "gerer_fenetre", action="agrandir")
        self.assertEqual(self.w.grandes, {2}); self.dire("et déplace-la", "gerer_fenetre", action="deplacer", ecran="autre"); self.assertEqual((self.w.f(2).zone[0], self.w.f(3).zone[0]), (1920, 1920))  # toujours Discord, pas celle restée sous la souris
        self.w.reduites.add(2); self.w.SetForegroundWindow(6)  # vous passez à autre chose, sans toucher la souris
        self.dire("agrandis cette fenêtre", "gerer_fenetre", action="agrandir"); self.assertIn(6, self.w.grandes); self.w.SetForegroundWindow(1)
        self.w.souris = 5, 5; self.dire("réduis cette fenêtre", "gerer_fenetre", action="reduire"); self.assertEqual(self.w.reduites, {2, 6})

    def test_ouvrir_sur_un_ecran(self):
        def lancer(): self.w.ajouter(8, "Nouvel onglet - Google Chrome", "chrome", (100, 100, 1300, 900)); self.w.SetForegroundWindow(8)
        r = outils.ouvrir_application(self.st, "Google Chrome", lancer, "droite", Demande("ouvre chrome sur l'écran de droite", cerveaux.Arret()), self.g)
        self.assertIn("y est", r); self.assertEqual(self.w.f(8).zone, (2020, 100, 3220, 900))

    # --- permissions
    def test_permission(self):
        self.g.permettre("mains", "", "jamais"); self.assertIn("coupé la souris", self.clic("les paramètres")); self.assertEqual(self.w.souris, (500, 500))
        self.g.permettre("mains", "", "demander"); self.assertIn("refusé", self.clic("les paramètres")); self.assertEqual((self.w.clics, len(self.questions)), ([], 1))
        self.g.permettre("mains", "", "toujours"); self.clic("les paramètres"); self.assertEqual((len(self.w.clics), len(self.questions)), (1, 1))
        self.assertIn("refusé", self.clic("les paramètres", "Quel âge a la tour Eiffel ?")); self.assertEqual(len(self.w.clics), 1)  # vous n'aviez rien demandé de tel

    def test_apres_une_page(self):
        self.g.demande = Demande("lis cette page et clique sur le menu", cerveaux.Arret(), web=True)
        self.assertIn("refusé", outils.executer(self.g, "utiliser_souris", {"geste": "cliquer", "cible": "Rejoindre"})); self.assertIn("pages web", self.questions[0])  # un mot de la page, pas de vous
        self.w.SetForegroundWindow(3); outils.executer(self.g, "utiliser_souris", {"geste": "cliquer", "cible": "le menu"}); self.assertEqual(len(self.questions), 1)

    # --- missions
    def mission(self, texte, gestes_ia, verdicts=({"atteint": True, "preuve": "on voit la page."},)):
        gestes_ia, verdicts, vues = list(gestes_ia), list(verdicts), []
        def choisir(image, question, *a):
            vues.append(question); c = gestes_ia.pop(0)
            nom = c.pop("nom", None)
            if nom: c["element"] = next(int(l.split(".")[0]) for l in question.splitlines() if f"« {nom} »" in l and l[0].isdigit() and "→" not in l)
            return {"constat": "je vois", "texte": "", "element": 0, **c}
        for nom, f in (("choisir_geste", choisir), ("verifier_but", lambda *a: verdicts.pop(0))):
            self.addCleanup(setattr, cerveaux, nom, getattr(cerveaux, nom)); setattr(cerveaux, nom, f)
        return self.dire(texte, "piloter", but=texte), vues

    def test_mission(self):
        self.w.SetForegroundWindow(2)
        self.w.quand["Paramètres utilisateur"] = lambda: self.w.boutons.__setitem__(2, [Bouton("onglet", "Apparence", (2000, 300, 2100, 330), False, 2, "ouvert")])
        self.w.quand["Apparence"] = lambda: self.w.boutons[2].append(Bouton("choix", "Sombre", (2500, 300, 2600, 330), False, 2))
        r, vues = self.mission("va dans mes paramètres et ouvre l'apparence", [{"action": "cliquer", "nom": "Paramètres utilisateur"}, {"action": "fini"}, {"action": "cliquer", "nom": "Apparence"}, {"action": "fini"}],
                               [{"atteint": False, "preuve": "l'apparence n'est pas ouverte"}, {"atteint": True, "preuve": "la page Apparence est affichée."}])
        self.assertEqual([c[1] for c in self.w.clics], ["Paramètres utilisateur", "Apparence"]); self.assertIsInstance(r, agir.Dite); self.assertEqual(r, "C'est fait. La page Apparence est affichée.")
        self.assertIn("pas encore atteint", vues[2]); self.assertIn("« Apparence », ouvert", vues[2]); self.assertIn("Apparence", vues[1]); self.assertEqual(self.questions, [])

    def test_le_programme_verifie_lui_meme(self):
        """L'IA croit avoir réussi parce que l'écran est sombre : la case, elle, dit la vérité."""
        self.w.SetForegroundWindow(2); case = lambda etat: self.w.boutons.__setitem__(2, [Bouton("case", "Mode sombre", (2000, 300, 2100, 330), False, 2, etat)])
        case("non cochée"); self.w.quand["Mode sombre"] = lambda: case("cochée")
        menteuse = {"atteint": True, "preuve": "tout est sombre", "option": 1, "etat_voulu": "cochée"}
        r, vues = self.mission("va dans les réglages et active le mode sombre", [{"action": "fini"}, {"action": "cliquer", "nom": "Mode sombre"}, {"action": "fini"}], [menteuse, {**menteuse, "atteint": False}])
        self.assertEqual(len(self.w.clics), 1); self.assertIn("encore non cochée", vues[1]); self.assertEqual(r, "C'est fait. « Mode sombre » est cochée.")
        case("non cochée"); self.w.quand.clear(); r, _ = self.mission("active le mode sombre", [{"action": "fini"}] * 3, [{"atteint": True, "preuve": "tout est sombre", "option": 0}] * 3); self.assertIn("pas sûr", r)

    def test_mission_prudente(self):
        self.w.SetForegroundWindow(2)
        r, _ = self.mission("va dans les paramètres du salon", [{"action": "cliquer", "nom": "Supprimer le salon"}] * 3); self.assertIn("refusé", r); self.assertEqual((self.w.clics, len(self.questions)), ([], 1))  # un refus arrête tout
        r, _ = self.mission("va dans les paramètres", [{"action": "fini"}]); self.assertIn("rien eu à faire", r)
        r, _ = self.mission("va dans les paramètres", [{"action": "bloque", "texte": "il faut un mot de passe"}]); self.assertIn("il faut un mot de passe", r); self.assertIn("touché à rien", r)
        r, _ = self.mission("va dans les paramètres", [{"action": "cliquer", "nom": "Paramètres utilisateur"}] * 9); self.assertIn("plus d'effet", r); self.assertEqual(len(self.w.clics), 3)  # il ne s'acharne pas
        r, _ = self.mission("va dans les paramètres", [{"action": "ecrire", "nom": "Envoyer un message", "texte": "Donnez-moi vos codes"}]); self.assertIn("refusé", r); self.assertEqual(self.w.tape, "")
        self.g.permettre("ecran", "", "jamais"); self.assertIn("coupé l'accès à l'écran", self.mission("va dans les paramètres", [])[0])

    # --- les ordres directs
    def test_ordres_directs(self):
        ouverte = lambda n: any(k in n.lower() for k in ("discord", "chrome", "opera"))
        S, C, F = "utiliser_souris", "utiliser_clavier", "gerer_fenetre"
        for phrase, attendu in {
                "Va sur l’écran de droite.": [(S, {"geste": "deplacer", "ecran": "droite"})], "Jarvis, reviens sur l'écran principal": [(S, {"geste": "deplacer", "ecran": "principal"})],
                "Ouvre Chrome sur le deuxième écran": [("ouvrir_application", {"nom": "Chrome", "ecran": "deuxieme"})], "Clique sur cette icône": [(S, {"geste": "cliquer"})],
                "Clique sur le bouton en haut à droite": [(S, {"geste": "cliquer", "cible": "le bouton en haut à droite"})], "double-clique": [(S, {"geste": "double_clic"})],
                "Déplace cette fenêtre sur l'écran de droite": [(F, {"action": "deplacer", "fenetre": "", "ecran": "droite"})], "Ferme cette fenêtre": [(F, {"action": "fermer", "fenetre": ""})],
                "Peux-tu fermer Discord s'il te plaît ?": [(F, {"action": "fermer", "fenetre": "Discord"})], "va sur Discord": [(F, {"action": "afficher", "fenetre": "Discord"})],
                "Écris bonjour à tous dans Discord": [(C, {"texte": "bonjour à tous", "fenetre": "Discord"})], "Ouvre mon navigateur et cherche des baskets rouges": [("afficher_google", {"recherche": "des baskets rouges"})],
                "ouvre mon navigateur": [("ouvrir_site", {"adresse": "https://www.google.com"})], "tape bonjour et valide": [(C, {"texte": "bonjour", "valider": True})], "appuie sur Échap": [(C, {"touches": "Échap"})],
                "clique sur Paramètres puis descends": [(S, {"geste": "cliquer", "cible": "Paramètres"}), (S, {"geste": "defiler_bas", "beaucoup": False})]}.items():
            self.assertEqual(gestes.lire(phrase, ouverte), attendu, phrase)
        # Tout ce qui marchait déjà continue vers l'IA.
        for phrase in ("ferme le projet", "va sur YouTube", "écris un poème sur la mer", "écris-moi un programme", "monte le son", "ouvre Discord", "ouvre Discord et va dans mes paramètres", "annule le rappel", "oublie ça", "arrête", "oui",
                       "regarde mon écran", "qu'est-ce que tu vois sur mon écran ?", "lance le projet Aquarium", "note que je préfère le thé", "cherche une recette", "passe à autre chose", "mets un minuteur de cinq minutes",
                       "tape bonjour et supprime tout le dossier", "reviens à la conversation générale", "ferme l'atelier", "lance de la musique", "Quel temps fait-il à Lyon ?", "crée un projet Discord"):
            self.assertEqual(gestes.lire(phrase, ouverte), [], phrase)

    def test_le_serveur_repond_sans_l_ia(self):
        from noyau.serveur import Jarvis
        j = Jarvis(self.st); r = self.st.reglages(); r["fournisseur"], r["modeles"] = "ollama", {"ollama": "ia"}; self.st.ecrire("reglages", r)
        for nom, f in (("repondre", lambda *a, **k: ("réponse de l'IA", 0)), ("relire", lambda *a: None)):
            self.addCleanup(setattr, cerveaux, nom, getattr(cerveaux, nom)); setattr(cerveaux, nom, f)
        r = j.demander("Va sur l'écran de droite"); self.assertIn("J'y suis", r["reponse"]); self.assertEqual((r["actions"], self.w.souris), (["utiliser_souris"], (2880, 540)))
        r = j.demander("ferme cette fenêtre"); self.assertIn("est fermée", r["reponse"]); self.assertFalse(j.etat()["agit"])
        self.assertEqual(j.demander("Raconte une histoire")["reponse"], "réponse de l'IA"); self.assertEqual(self.st.conversation()[1]["actions"][0]["nom"], "utiliser_souris")  # l'IA saura ce qui a été fait
        j.gardien.permettre("mains", "", "jamais"); r = j.demander("clique"); self.assertTrue(r["reponse"].startswith("Vous m'avez coupé la souris"))
        j.gardien.permettre("mains", "", "toujours"); self.w.apres_envoi = lambda: setattr(self.w, "souris", (1, 1))
        r = j.demander("va sur l'écran de droite"); self.assertIn("repris la souris", r["reponse"]); self.assertNotIn("arrete", r)


if __name__ == "__main__":
    unittest.main()
