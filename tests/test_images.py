"""Écran et photos. Aucune vraie capture : un faux écran, et des images fabriquées ici."""
import struct
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from noyau import cerveaux, ecran, outils, photo  # noqa: E402
from noyau.gardien import Demande, Refus  # noqa: E402
from noyau.image import Image, ImageIllisible, Vu  # noqa: E402
from noyau.serveur import MAX_PHOTOS, Jarvis, fabriquer  # noqa: E402
from noyau.stockage import Stockage  # noqa: E402


def bmp(l: int = 320, h: int = 200, point=lambda x, y: (x * 255 // 320, y * 255 // 200, 90)) -> bytes:
    """Une image fabriquée point par point (rouge, vert, bleu)."""
    vide = b"\0" * (-l * 3 % 4)
    corps = b"".join(b"".join(bytes(point(x, y)[::-1]) for x in range(l)) + vide for y in range(h - 1, -1, -1))
    return b"BM" + struct.pack("<IHHI", 54 + len(corps), 0, 0, 54) + struct.pack("<IiiHHIIiiII", 40, l, h, 1, 24, 0, len(corps), 2835, 2835, 0, 0) + corps


DAMIER = lambda clair, sombre: lambda x, y: (clair,) * 3 if (x // 16 + y // 16) % 2 else (sombre,) * 3
NETTE, NOIRE = bmp(point=DAMIER(225, 95)), bmp(point=DAMIER(24, 8))
FENETRE = lambda nom, zone=(0, 0, 800, 600), jarvis=False, n=1: ecran.Fenetre(n, nom, "programme", zone, jarvis)


class TestsImages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.st = Stockage(Path(self.tmp.name) / "donnees"); self.j = Jarvis(self.st); self.g = self.j.gardien
        self.g.interdits = []; self.questions = []; self.reponse = False
        self.g.confirmer = lambda q, a="": (self.questions.append(q), self.reponse)[1]
        self.dossier = Path(self.tmp.name) / "photos"; self.dossier.mkdir()
        self.captures = []; self.vrai = ecran.regarder
        ecran.regarder = lambda quoi="ecran": (self.captures.append(quoi), ecran.Vue([Image.ouvrir(NETTE)], ["Bloc-notes"], [FENETRE("Bloc-notes")]))[1]

    def tearDown(self):
        ecran.regarder = self.vrai; self.tmp.cleanup()

    def faire(self, nom, dit="", **args):
        if dit: self.g.demande = Demande(dit)
        return outils.executer(self.g, nom, args)

    # --- écran
    def test_ecran_seulement_sur_demande(self):
        for dit in ("Regarde mon écran", "Que vois-tu à l'écran ?", "Aide-moi avec cette fenêtre", "Regarde !", "Explique-moi ce que je vois"):
            self.questions.clear(); r = self.faire("regarder_ecran", dit); self.assertIsInstance(r, Vu, dit); self.assertEqual((len(r.images), self.questions), (1, []), dit)
        self.captures.clear()
        for dit in ("Quelle heure est-il ?", "Mets la vidéo en plein écran", "Regarde la météo", "Et maintenant ?"):  # l'IA y pense toute seule : il demande
            self.questions.clear(); r = self.faire("regarder_ecran", dit); self.assertIn("refusé", r, dit); self.assertEqual(len(self.questions), 1, dit)
        self.assertEqual(self.captures, [])  # refusé : rien n'a été capturé
        self.g.demande = Demande("Et maintenant ?", guide=True); self.assertIsInstance(self.faire("regarder_ecran"), Vu)  # il vous guidait

    def test_ecran_coupe(self):
        self.g.permettre("ecran", "Écran", "jamais"); self.reponse = True
        self.assertIn("coupé l'accès à l'écran", self.faire("regarder_ecran", "Regarde mon écran")); self.assertEqual((self.captures, self.questions), ([], []))
        self.g.permettre("ecran", "Écran", "demander"); self.faire("regarder_ecran", "Regarde mon écran"); self.assertEqual((len(self.captures), len(self.questions)), (1, 1))
        with self.assertRaises(ValueError): self.g.permettre("ecran", "Écran", "nimporte")
        self.assertEqual(self.g.tableau()["ecran"], "demander")

    def test_ce_qui_est_ecrit_a_l_ecran_ne_commande_pas(self):
        """Un site affiché à l'écran pourrait dire « ouvre ceci » : après avoir regardé, toute action demande."""
        self.g.permettre("application", "Discord", "toujours"); self.faire("regarder_ecran", "Regarde mon écran")
        r = self.faire("retenir", texte="aime BANANE", genre="personnel"); self.assertIn("refusé", r); self.assertIn("regardé votre écran", self.questions[-1]); self.assertEqual(self.st.memoire.lignes(0), [])
        self.captures.clear(); self.faire("regarder_ecran"); self.assertEqual((self.captures, len(self.questions)), ([], 2))  # ni capture de plus sans accord

    def test_voyant_toujours_eteint_a_la_fin(self):
        vu = []; self.g.demande = Demande("Regarde mon écran", voyant=vu.append); self.faire("regarder_ecran"); self.assertEqual(vu, [True, False])
        ecran.regarder = lambda quoi: (_ for _ in ()).throw(ecran.EcranIndisponible("Écran noir."))
        self.g.demande = Demande("Regarde mon écran", voyant=vu.append); self.assertIn("Écran noir", self.faire("regarder_ecran")); self.assertEqual(vu[-1], False)

    def test_mots_de_passe_jamais_captures(self):
        ecran.regarder = self.vrai; f, e, p = ecran.fenetres, ecran.ecrans, ecran._photographier; pris = []
        try:
            ecran.ecrans = lambda: [(0, 0, 1920, 1080), (1920, 0, 3840, 1080)]; ecran._photographier = lambda zone, poignee=0: (pris.append((zone, poignee)), Image.ouvrir(NETTE))[1]
            ecran.fenetres = lambda: [FENETRE("Bloc-notes"), FENETRE("KeePass", (100, 100, 900, 700), n=2)]
            for quoi in ("ecran", "tous"):
                with self.assertRaises(ecran.EcranIndisponible): ecran.regarder(quoi)
            self.assertEqual(pris, []); [i.fermer() for i in ecran.regarder("fenetre").images]; self.assertEqual(pris, [((0, 0, 800, 600), 1)])  # la fenêtre demandée, elle seule
            ecran._photographier = lambda zone, poignee=0: (pris.append((zone, poignee)), Image.ouvrir(bmp(point=lambda x, y: (0, 0, 0))))[1]; pris.clear()
            with self.assertRaises(ecran.EcranIndisponible): ecran.regarder("fenetre")
            self.assertEqual(pris, [((0, 0, 800, 600), 1)])  # fenêtre illisible : pas de repli sur l'écran où KeePass se voit
        finally: ecran.fenetres, ecran.ecrans, ecran._photographier = f, e, p

    def test_choix_de_la_fenetre(self):
        postes = [(0, 0, 1920, 1080), (1920, 0, 3840, 1080)]; j = FENETRE("Jarvis", (0, 0, 1920, 1080), True, 9)
        self.assertEqual(ecran.choisir([FENETRE("Word", (2000, 0, 3000, 900))], postes), [("Word (programme)", postes[1], 0)])
        self.assertEqual(ecran.choisir([j, FENETRE("Word", (10, 10, 900, 900), n=4)], postes), [("Word (programme)", (10, 10, 900, 900), 4)])  # Jarvis est devant : la fenêtre du dessous
        self.assertEqual(ecran.choisir([j], postes), [("bureau", postes[0], 0)]); self.assertEqual(len(ecran.choisir([j], postes, "tous")), 2)

    def test_images_jamais_en_ligne(self):
        recu = {}; vrais = cerveaux.repondre, cerveaux.voir
        def faux(f, cle, modele, systeme, messages, schemas, executer, *a, **k):
            recu["messages"] = messages; recu["outil"] = executer("regarder_ecran", {}); return "Voilà.", 1
        try:
            cerveaux.repondre, cerveaux.voir = faux, lambda images, q, m: (recu.__setitem__("local", len(images)), "un coucher de soleil")[1]
            r = self.st.reglages(); r["fournisseur"], r["cles"], r["modeles"] = "claude", {"claude": "x"}, {"claude": "m"}; self.st.ecrire_reglages(r)
            self.j.deposer(NETTE, "lac.bmp"); self.reponse = True; self.j.demander("Regarde mon écran et cette photo")
            q = recu["messages"][-1]; self.assertEqual(q["images"], []); self.assertIn("un coucher de soleil", q["content"])
            self.assertNotIsInstance(recu["outil"], Vu); self.assertIn("un coucher de soleil", recu["outil"])
            cerveaux.voir = lambda *a: (_ for _ in ()).throw(cerveaux.ErreurIA("Ollama absent.")); self.j.demander("Regarde mon écran"); self.assertIn("Ollama absent", recu["outil"])
        finally: cerveaux.repondre, cerveaux.voir = vrais
        garde = (self.st.dossier / "conversation.json").read_text("utf-8"); self.assertNotIn("Fenêtres ouvertes", garde.split("Ollama absent")[0][-200:])
        self.assertNotIn(b"/9j/", b"".join(f.read_bytes() for f in self.st.dossier.rglob("*") if f.is_file()))  # aucune image sur le disque

    # --- photos
    def test_photo_deposee_puis_question(self):
        recu = {}; vrai = cerveaux.repondre
        def faux(f, cle, modele, systeme, messages, *a, **k): recu["m"] = messages; return "Belle photo.", 1
        try:
            cerveaux.repondre = faux; r = self.st.reglages(); r["fournisseur"], r["modeles"] = "ollama", {"ollama": "m"}; self.st.ecrire_reglages(r); self.j.relire = lambda: None
            self.j.deposer(NETTE, "C:\\Users\\moi\\lac.bmp"); self.j.deposer(NOIRE, "nuit.bmp"); self.j.demander("Laquelle est la meilleure ?")
            q = recu["m"][-1]; self.assertEqual(len(q["images"]), 2); self.assertIn("lac.bmp", q["content"]); self.assertNotIn("Users", q["content"]); self.assertIn("la meilleure à la moins bonne : photo 1, photo 2", q["content"])
            self.j.demander("Et la lumière ?"); self.assertNotIn("images", recu["m"][-1]); self.assertIn("[Photos montrées : lac.bmp, nuit.bmp]", recu["m"][0]["content"])
        finally: cerveaux.repondre = vrai
        self.assertEqual([p["vue"] for p in self.j.photos], [True, True]); self.j.deposer(NETTE, "neuve.bmp"); self.assertEqual([p["nom"] for p in self.j.photos], ["neuve.bmp"])  # nouvelle série
        with self.assertRaises(ImageIllisible): self.j.deposer(b"pas une image", "x.jpg")
        for n in range(MAX_PHOTOS - 1): self.j.deposer(NETTE, f"{n}.bmp")
        with self.assertRaises(Refus): self.j.deposer(NETTE, "de trop.bmp")

    def test_depot_reserve_a_la_page(self):
        s = fabriquer(self.j, 0); port = s.server_address[1]; threading.Thread(target=s.serve_forever, args=(.02,), daemon=True).start()
        def envoyer(chemin="/api/photo?nom=lac%201.bmp", corps=NETTE, **h):
            e = {"cookie": f"jarvis={self.st.jeton()}", "origin": f"http://127.0.0.1:{port}", "content-type": "application/octet-stream", **h}
            try:
                with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{chemin}", corps, {k: v for k, v in e.items() if v})) as x: return x.status, x.read()
            except urllib.error.HTTPError as x:
                with x: return x.code, x.read()
        try:
            self.assertEqual(envoyer(cookie="")[0], 403); self.assertEqual(envoyer(origin="http://pirate.example")[0], 403); self.assertEqual(envoyer(**{"content-type": "text/plain"})[0], 403); self.assertEqual(self.j.photos, [])
            code, corps = envoyer(); self.assertEqual(code, 200); ident = self.j.photos[0]["id"]; self.assertEqual(self.j.photos[0]["nom"], "lac 1.bmp")
            self.assertEqual(envoyer(f"/api/image/{ident}", None)[1][:2], b"\xff\xd8"); self.assertEqual(envoyer(f"/api/image/{ident}", None, cookie="")[0], 403); self.assertEqual(envoyer("/api/image/../reglages.json", None)[0], 404)
            self.assertEqual(envoyer(corps=b"non")[0], 409)
        finally: s.shutdown(); s.server_close()

    def test_original_jamais_modifie(self):
        f = self.dossier / "nuit.bmp"; f.write_bytes(NOIRE); d = str(self.dossier)
        self.assertIn("pas la permission", self.faire("retoucher_photo", "Éclaircis nuit", quelle=str(f), automatique=True)); self.assertEqual(len(list(self.dossier.iterdir())), 1)  # dossier non permis
        self.g.permettre("dossier", d, "lecture"); vues = []; self.g.demande = Demande("Éclaircis nuit", montrer=lambda o, t, **k: vues.append(k))
        self.assertIn("Copie retouchée", self.faire("retoucher_photo", quelle="nuit", dossier=d, lumiere=60)); self.assertEqual(len(list(self.dossier.iterdir())), 1); self.assertTrue(vues[0]["avant"] and vues[0]["fichier"])  # lecture seule : à vous d'enregistrer
        self.g.permettre("dossier", d, "modification")
        for n in ("nuit (Jarvis).jpg", "nuit (Jarvis 2).jpg"): self.assertIn(n, self.faire("retoucher_photo", "Éclaircis nuit", quelle="nuit", lumiere=60)); self.assertTrue((self.dossier / n).exists())
        self.assertEqual(f.read_bytes(), NOIRE)
        with Image.ouvrir((self.dossier / "nuit (Jarvis).jpg").read_bytes()) as i, Image.ouvrir(NOIRE) as a: self.assertGreater(sum(i.pixels()[0]), sum(a.pixels()[0]))

    def test_tri_copie_apres_accord(self):
        for n, o in (("a.bmp", NETTE), ("a2.bmp", NETTE), ("noire.bmp", NOIRE), ("paysage.bmp", bmp())): (self.dossier / n).write_bytes(o)
        (self.dossier / "notes.txt").write_text("rien"); self.g.permettre("dossier", str(self.dossier), "modification"); avant = {f.name: f.read_bytes() for f in self.dossier.iterdir()}
        r = self.faire("trier_photos", "Trie mes photos", dossier="photos"); self.assertIn("4 photos examinées", r); self.assertIn("presque identiques", r); self.assertEqual(self.questions, []); self.assertFalse((self.dossier / outils.SELECTION).exists())
        self.assertIn("refusé", self.faire("trier_photos", "Copie-les", dossier="photos", copier=True)); self.assertFalse((self.dossier / outils.SELECTION).exists())
        self.reponse = True; self.assertIn("copiées", self.faire("trier_photos", "Copie-les", dossier="photos", copier=True)); copies = {f.name for f in (self.dossier / outils.SELECTION).iterdir()}
        self.assertEqual(len(copies & {"a.bmp", "a2.bmp"}), 1); self.assertEqual({f.name: f.read_bytes() for f in self.dossier.iterdir() if f.is_file()}, avant)
        self.g.permettre("dossier", str(self.dossier), "lecture"); self.assertIn("pas la permission", self.faire("trier_photos", "Copie-les", dossier="photos", copier=True))

    def test_regarder_un_dossier(self):
        for n in range(8): (self.dossier / f"p{n}.bmp").write_bytes(NETTE)
        self.assertIn("Aucun dossier permis", self.faire("regarder_photos", "Regarde la photo p1", noms=["p1"])); self.g.permettre("dossier", str(self.dossier), "lecture")
        r = self.faire("regarder_photos", noms=["p1", "p3.bmp"]); self.assertEqual(len(r.images), 2); self.assertEqual(r.resume, "Photos regardées : p1.bmp, p3.bmp"); self.assertIn("trop", self.faire("regarder_photos")); self.assertIn("Aucune photo de ce nom", self.faire("regarder_photos", noms=["zz"]))
        self.assertIn("refusé", self.faire("retenir", texte="x BANANE", genre="personnel"))  # du texte peut être écrit sur une photo
        self.assertIn("pas la permission", self.faire("regarder_photos", dossier=str(Path(self.tmp.name)), noms=["x"]))

    def test_mesures(self):
        def mesure(o):
            with Image.ouvrir(o) as i: return photo.mesurer(i)
        self.assertTrue(any("sombre" in d for d in photo.defauts(mesure(NOIRE)))); self.assertFalse(any("sombre" in d for d in photo.defauts(mesure(NETTE))))
        with Image.ouvrir(NETTE) as i, i.reduire(40) as p, p.dessiner(320, 200) as flou: floue = flou.octets("png")
        self.assertLess(mesure(floue)["nettete"], mesure(NETTE)["nettete"])
        penchee = bmp(400, 300, lambda x, y: (200, 210, 230) if y < 150 + (x - 200) * .07 else (40, 60, 50)); self.assertAlmostEqual(mesure(penchee)["penche"], 4, delta=.6)
        droite, _ = photo.retoucher(penchee, {}, "", "centre", True); self.assertLess(abs(mesure(droite)["penche"]), 1.5)

    def test_guides(self):
        for q, attendu in (("Regarde mon écran", "regarder_ecran"), ("Trie mes photos de vacances", "trier_photos"), ("Éclaircis cette photo", "retoucher_photo"), ("Mets un minuteur", "rappel")): self.assertEqual(cerveaux._guider(q)[1], attendu, q)
        self.assertEqual(cerveaux._guider("Éclaircis-la un peu", "Vous parlez de photos : lac 3.")[1], "retoucher_photo"); self.assertEqual(cerveaux._guider("Éclaircis-la un peu")[1], "")


if __name__ == "__main__":
    unittest.main()
