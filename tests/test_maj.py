"""Les mises à jour des amis : un faux GitHub sur ce PC, un petit programme à la place de Jarvis."""
import hashlib
import io
import json
import re
import socket
import ssl
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from noyau import maj
from partage import installeur, publier

GRAINE = bytes(range(32))
PUBLIQUE = maj.cle_publique(GRAINE).hex()
BON = b"print('essai reussi')\n"


class FauxGitHub:
    """Sert des octets, et compte ce qui est demandé."""
    def __init__(self):
        ici = self
        self.pages, self.demandes = {}, []

        class Page(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                nom = self.path.strip("/")
                ici.demandes.append(nom)
                o = ici.pages.get(nom)
                self.send_response(200 if o is not None else 404)
                self.send_header("content-length", str(len(o or b"")))
                self.end_headers()
                self.wfile.write(o or b"")
        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Page)
        self.adresse = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, args=(.02,), daemon=True).start()

    def publier(self, n, fichiers, voix=None, graine=GRAINE, archive_voix="voix-1", **autres):
        e = lambda d: {k: [hashlib.sha256(o).hexdigest(), len(o)] for k, o in d.items()}  # noqa: E731
        v = {"version": n, "date": "2026-12-24", "nouveautes": ["Essai."], "fichiers": e(fichiers), "voix": e(voix or {}), "archive_voix": archive_voix, **autres}
        self.pages["version.json"] = maj.emballer_version(v, graine)
        self.pages[f"v{n}"] = self.archive(fichiers)
        if voix:
            self.pages[archive_voix] = self.archive(voix)
        return v

    @staticmethod
    def archive(fichiers):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for k, o in fichiers.items():
                z.writestr(f"jarvis-abc/{k}", o)
        return b.getvalue()


class TestMisesAJour(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.racine = Path(t.name)
        self.appli, self.donnees = self.racine / "jarvis-pc", self.racine / "donnees"
        self.donnees.mkdir()
        (self.donnees / "memoire.json").write_text("mes souvenirs", "utf-8")
        self.g = FauxGitHub()
        self.addCleanup(self.g.serveur.server_close)
        self.addCleanup(self.g.serveur.shutdown)
        self.source = json.dumps({"depot": self.g.adresse, "cle": PUBLIQUE}).encode()
        self.v1 = {"jarvis.py": BON, "personnalite.txt": "Poli.".encode(), "partage/source.json": self.source}
        self.voix = {"voix-francaises/a.safetensors": b"A" * 5000}
        maj.preparer(maj.Source(self.g.adresse, PUBLIQUE), self.g.publier(1, self.v1, self.voix), self.appli)
        self.g.demandes.clear()
        self.dit = []

    def ouvrir(self, port=1):
        return maj.a_l_ouverture(self.donnees, port, self.dit.append, self.appli)

    def numero(self):
        return maj.version(self.appli)["version"]

    def intact(self, raison=""):
        self.assertFalse(self.ouvrir())
        self.assertEqual(self.numero(), 1)
        self.assertEqual((self.appli / "jarvis.py").read_bytes(), BON)
        self.assertFalse(self.appli.with_name("jarvis-pc.nouveau").exists())
        self.assertIn(raison, " ".join(self.dit))

    def test_mise_a_jour(self):
        self.g.publier(2, {**self.v1, "jarvis.py": BON + b"# v2\n", "noyau/neuf.py": b"x = 1\n"}, self.voix)
        self.assertTrue(self.ouvrir())
        self.assertEqual(self.numero(), 2)
        self.assertTrue((self.appli / "noyau/neuf.py").exists())
        self.assertEqual((self.appli / "voix-francaises/a.safetensors").read_bytes(), b"A" * 5000)
        self.assertNotIn("voix-1", self.g.demandes, "les voix n'ont pas changé : pas retéléchargées")
        self.assertEqual(maj.version(self.racine / "jarvis-pc.avant")["version"], 1)
        self.assertEqual((self.donnees / "memoire.json").read_text("utf-8"), "mes souvenirs")
        self.assertFalse(self.ouvrir(), "déjà à jour")

    def test_voix_changees(self):
        self.g.publier(2, self.v1, {"voix-francaises/a.safetensors": b"B" * 5000}, archive_voix="voix-2")
        self.assertTrue(self.ouvrir())
        self.assertEqual((self.appli / "voix-francaises/a.safetensors").read_bytes(), b"B" * 5000)

    def test_caractere_personnalise_garde(self):
        (self.appli / "personnalite.txt").write_text("Le mien.", "utf-8")
        self.g.publier(2, {**self.v1, "personnalite.txt": b"Nouveau."}, self.voix)
        self.assertTrue(self.ouvrir())
        self.assertEqual((self.appli / "personnalite.txt").read_text("utf-8"), "Le mien.")

    def test_caractere_d_origine_suit_la_mise_a_jour(self):
        self.g.publier(2, {**self.v1, "personnalite.txt": b"Nouveau."}, self.voix)
        self.assertTrue(self.ouvrir())
        self.assertEqual((self.appli / "personnalite.txt").read_text("utf-8"), "Nouveau.")

    def test_signature_d_un_autre(self):
        self.g.publier(2, self.v1, self.voix, graine=b"z" * 32)
        self.intact("signature")
        self.assertEqual(self.g.demandes, ["version.json"], "rien n'est téléchargé sans la bonne signature")

    def test_liste_modifiee_apres_signature(self):
        self.g.publier(2, self.v1, self.voix)
        d = json.loads(self.g.pages["version.json"])
        d["contenu"] = d["contenu"].replace('"version": 2', '"version": 3')
        self.g.pages["version.json"] = json.dumps(d).encode()
        self.intact("signature")

    def test_ancienne_version_refusee(self):
        self.g.publier(0, {**self.v1, "jarvis.py": BON + b"# vieux\n"}, self.voix)
        self.intact()

    def test_fichier_modifie_en_route(self):
        self.g.publier(2, self.v1, self.voix)
        self.g.pages["v2"] = self.g.archive({**self.v1, "jarvis.py": BON.replace(b"essai", b"virus")})
        self.intact("pas le bon")

    def test_fichier_en_trop_ignore(self):
        self.g.publier(2, self.v1, self.voix)
        self.g.pages["v2"] = self.g.archive({**self.v1, "../../dehors.txt": b"x", "noyau/en-trop.py": b"x"})
        self.assertTrue(self.ouvrir())
        self.assertFalse((self.appli / "noyau").exists())
        self.assertFalse(list(self.racine.rglob("dehors.txt")))

    def test_archive_abimee(self):
        self.g.publier(2, self.v1, self.voix)
        self.g.pages["v2"] = self.g.pages["v2"][:-60]
        self.intact("abîmée")

    def test_noms_pieges(self):
        for nom in ("../dehors.txt", "/dehors.txt", "C:/dehors.txt", "a\\b.txt", "a/../../b", "jarvis.py.", "a:flux"):
            with self.subTest(nom):
                self.dit.clear()
                self.g.publier(2, {**self.v1, nom: b"x"}, self.voix)
                self.intact("Nom de fichier refusé")

    def test_version_qui_ne_demarre_pas(self):
        for code in (b"raise SystemExit(1)\n", b"ceci n'est pas du python\n", b"print('autre chose')\n"):
            with self.subTest(code):
                self.dit.clear()
                self.g.publier(2, {**self.v1, "jarvis.py": code}, self.voix)
                self.intact("ne démarre pas")

    def test_liste_incomplete(self):
        self.g.pages["version.json"] = maj.emballer_version({"version": 2, "fichiers": {}, "voix": {}}, GRAINE)
        self.g.pages["v2"] = self.g.archive({"rien": b""})
        self.intact("Pas de mise à jour")
        self.g.pages["version.json"] = maj.emballer_version({"version": 2}, GRAINE)
        self.intact("Pas de mise à jour")

    def test_sans_internet(self):
        self.g.serveur.shutdown()
        self.g.serveur.server_close()
        self.intact("joindre")

    def test_reglage_coupe(self):
        self.g.publier(2, self.v1, self.voix)
        (self.donnees / "reglages.json").write_text('{"maj_auto": false}', "utf-8")
        self.intact()
        self.assertEqual(self.g.demandes, [], "coupé : aucune connexion")

    def test_version_de_travail_intouchee(self):
        self.g.publier(2, self.v1, self.voix)
        (self.appli / ".git").mkdir()
        self.intact()
        self.assertEqual(self.g.demandes, [])

    def test_jarvis_deja_ouvert(self):
        self.g.publier(2, self.v1, self.voix)
        with socket.create_server(("127.0.0.1", 0)) as s:
            self.assertFalse(self.ouvrir(s.getsockname()[1]))
        self.assertEqual(self.numero(), 1)

    def test_dossier_occupe(self):
        self.g.publier(2, self.v1, self.voix)
        with (self.appli / "jarvis.py").open("rb"):  # un programme tient un fichier : Windows refuse de déplacer le dossier
            self.intact("utilisé par un autre programme")
        self.assertTrue(self.ouvrir(), "à la prochaine ouverture, elle passe")

    def test_version_en_panne_pas_reproposee(self):
        self.g.publier(2, self.v1, self.voix)
        self.assertTrue(self.ouvrir())
        self.appli.rename(self.racine / "jarvis-pc.panne")  # ce que fait le lanceur quand on revient en arrière
        (self.racine / "jarvis-pc.avant").rename(self.appli)
        self.intact()
        self.g.publier(3, self.v1, self.voix)
        self.assertTrue(self.ouvrir())
        self.assertEqual(self.numero(), 3)

    def test_adresses(self):
        s = maj.Source("compte/nom", PUBLIQUE)
        self.assertEqual(s.adresse("version.json"), "https://raw.githubusercontent.com/compte/nom/main/version.json")
        self.assertEqual(s.adresse("v3"), "https://codeload.github.com/compte/nom/zip/refs/tags/v3")
        for x in ("http://pirate.example/x", "https://127.0.0.1:1", "a/b/c", "a", "http://127.0.0.1:80/x"):
            with self.assertRaises(maj.MajImpossible):
                maj.Source(x, PUBLIQUE)


class TestCertificats(unittest.TestCase):
    """Windows garde de vieux certificats périmés ; Python en choisissait un, et refusait le vrai GitHub."""
    def test_sans_les_perimes_et_toujours_severe(self):
        c, d = maj.certificats(), ssl.create_default_context()
        self.assertEqual((c.verify_mode, c.check_hostname, c.verify_flags), (ssl.CERT_REQUIRED, True, d.verify_flags))
        self.assertTrue(c.get_ca_certs()); self.assertFalse([x for x in c.get_ca_certs() if ssl.cert_time_to_seconds(x["notAfter"]) < time.time()])

    def test_aucun_telechargement_oublie(self):
        for p in [*(maj.APPLI / "noyau").glob("*.py"), maj.APPLI / "partage" / "installeur.py"]:
            for l in p.read_text("utf-8").splitlines():
                if re.search(r"urlopen\(|do_open\(_\w*Https", l) and not re.search(r"127\.0\.0\.1|SERVEUR_IA|urlopen\(q, timeout=120\)", l):
                    self.assertIn("certificats()", l, p.name)


class TestSignature(unittest.TestCase):
    def test_vecteur_officiel(self):
        """RFC 8032, essai 2."""
        g = bytes.fromhex("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb")
        p = bytes.fromhex("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c")
        s = bytes.fromhex("92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")
        self.assertEqual(maj.cle_publique(g), p)
        self.assertEqual(maj.signer(g, b"\x72"), s)
        self.assertTrue(maj.signature_ok(p, b"\x72", s))
        for faux in (s[:63], bytes(64), s[:32] + bytes(32), s[:10] + bytes([s[10] ^ 1]) + s[11:], s[:32] + (int.from_bytes(s[32:], "little") + maj._L).to_bytes(32, "little")):
            self.assertFalse(maj.signature_ok(p, b"\x72", faux))
        self.assertFalse(maj.signature_ok(p, b"\x73", s))


class TestPartage(unittest.TestCase):
    def test_rien_de_personnel(self):
        with self.assertRaises(publier.Arret) as e:
            publier.fouiller({"a.py": b"x = 'Zebulon'", "b.txt": b"sk-" + b"a" * 20}, [b"zebulon"])
        self.assertIn("a.py", str(e.exception))
        self.assertIn("b.txt", str(e.exception))
        publier.fouiller({"a.py": b"zebulonesque", "b.txt": "tâche sk-ip".encode()}, [b"zebulon"])

    def test_installeur_lisible_et_complet(self):
        racine = Path(publier.__file__).parent.parent
        f = {n: (racine / n).read_bytes() for n in ("partage/installeur.bat", "partage/installeur.py", "noyau/maj.py")}
        t = publier.fichier_installeur("compte/nom", PUBLIQUE, f).decode()
        self.assertNotIn("@PYTHON", t)
        self.assertNotIn("ExecutionPolicy", t)
        self.assertNotRegex(t, r"(?<!\r)\n")
        morceaux = dict(m.split("\r\n", 1) for m in t.split("\r\n#=== ")[1:])
        self.assertEqual(json.loads(morceaux["source.json"]), {"depot": "compte/nom", "cle": PUBLIQUE})
        for n in ("maj.py", "installeur.py"):
            compile(morceaux[n], n, "exec")
        self.assertTrue(t.split("\r\n#=== ")[0].isascii(), "la partie .bat reste sans accent : elle s'affiche bien partout")

    def test_dossiers_refuses(self):
        with tempfile.TemporaryDirectory(dir=Path.home(), prefix="jarvis-essai-", ignore_cleanup_errors=True) as t:
            t = Path(t)
            self.assertEqual(installeur.refus(t / "Jarvis été (1)"), "")
            (t / "x.txt").write_text("à moi")
            self.assertIn("autre chose", installeur.refus(t))
            self.assertIn("signe", installeur.refus(t / "100%"))
        for d in (Path("C:/"), Path("C:/Windows/Jarvis"), Path("C:/Program Files/Jarvis"), Path.home() / "AppData/Local/Jarvis"):
            self.assertTrue(installeur.refus(d), d)


if __name__ == "__main__":
    unittest.main()
