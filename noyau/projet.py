"""Comprendre un projet de programmation avant d'y toucher : arborescence, langages, points d'entrée, liens entre les fichiers.

Ce module ne fait que lire, et seulement à travers la fonction de lecture qu'on lui donne (celle du gardien).
Limites : Python est analysé précisément ; pour les autres langages, les repères sont cherchés dans le texte.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Callable

from .web import simple

IGNORES = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build", ".idea", ".vscode", "target", "obj",
           ".next", ".cache", "coverage", ".mypy_cache", ".pytest_cache", ".gradle", "site-packages", ".tmp"}
LANGAGES = {".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".html": "HTML",
            ".css": "CSS", ".java": "Java", ".kt": "Kotlin", ".cs": "C#", ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++", ".rs": "Rust", ".go": "Go", ".php": "PHP", ".rb": "Ruby",
            ".lua": "Lua", ".sql": "SQL", ".sh": "Shell", ".ps1": "PowerShell", ".bat": "Batch", ".vue": "Vue", ".svelte": "Svelte", ".swift": "Swift", ".dart": "Dart", ".gd": "Godot"}
TEXTES = {*LANGAGES, ".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".md", ".txt", ".xml", ".csv", ".svg", ".gradle", ".properties", ".gitignore", ""}
MAX_FICHIERS, MAX_FICHIER, MAX_TOTAL = 3000, 2**20, 100 * 2**20
_TEST = re.compile(r"(^|/)(test_[^/]+|[^/]+_test)\.py$|\.(test|spec)\.[cm]?[jt]sx?$|(^|/)(tests?|__tests__)/[^/]+\.[cm]?[jt]sx?$", re.I)
_ENTREE = re.compile(r"(^|/)(main|app|index|server|serveur|bot|manage|run|lancer|program|jeu|game)\.(py|[cm]?js|ts|tsx|html|java|cs|cpp|c|go|rs|php|rb|lua)$", re.I)
_DEFINITIONS = re.compile(r"^[ \t]*(?:export\s+)?(?:default\s+)?(?:pub(?:lic)?\s+|private\s+|protected\s+|static\s+|async\s+|final\s+|abstract\s+|virtual\s+|override\s+)*"
                          r"(?:(?:function\*?|func|fn|fun|def|class|interface|struct|enum|trait)\s+([A-Za-z_$][\w$]*)|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:function|\([^)\n]*\)\s*=>|[\w$]+\s*=>))", re.M)
_IMPORT_JS = re.compile(r"""(?:from\s+|import\s+|require\(\s*|import\(\s*)["']([^"'\n]+)["']""")
_LIENS_HTML = re.compile(r"""(?:src|href)\s*=\s*["']([^"'#?\n]+\.(?:m?js|css|html))["']""", re.I)


def texte(octets: bytes) -> str | None:
    """Le contenu d'un fichier de texte ; None si ce n'en est pas un."""
    if b"\0" in octets[:4096]:
        return None
    for code in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return octets.decode(code).replace("\r\n", "\n")
        except UnicodeDecodeError:
            pass
    return None


def lister(racine: Path, protege: Callable[[Path], bool] = lambda p: False) -> tuple[list[str], list[str]]:
    """Les fichiers de texte du projet (chemins relatifs, avec des /), et ce qui a été laissé de côté."""
    trouves, laisses, total = [], [], 0
    for ici, dossiers, fichiers in os.walk(racine):
        base = Path(ici)
        for d in list(dossiers):  # un raccourci pourrait mener hors du projet
            if d.lower() in IGNORES or (base / d).is_symlink() or (base / d).is_junction() or protege(base / d):
                dossiers.remove(d)
                laisses.append((base / d).relative_to(racine).as_posix() + "/")
        dossiers.sort()
        for n in sorted(fichiers):
            f = base / n
            rel = f.relative_to(racine).as_posix()
            if f.is_symlink() or protege(f) or Path(n).suffix.lower() not in TEXTES or f.stat().st_size > MAX_FICHIER:
                laisses.append(rel)
                continue
            total += f.stat().st_size
            if len(trouves) >= MAX_FICHIERS or total > MAX_TOTAL:
                return trouves, [*laisses, "la suite du projet, trop grand"]
            trouves.append(rel)
    return trouves, laisses


def est_test(nom: str) -> bool:
    return bool(_TEST.search(nom))


def definitions(nom: str, code: str) -> list[str]:
    """Les fonctions et les classes d'un fichier."""
    if nom.endswith(".py"):
        try:
            arbre = ast.parse(code)
        except (SyntaxError, ValueError):
            return ["(erreur de syntaxe)"]
        res = []
        for n in arbre.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                res.append(f"{n.name}({', '.join(a.arg for a in n.args.args)})")
            elif isinstance(n, ast.ClassDef):
                m = [x.name for x in n.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and not x.name.startswith("__")]
                res.append(f"class {n.name}" + (f" [{', '.join(m[:12])}]" if m else ""))
        return res
    return list(dict.fromkeys(a or b for a, b in _DEFINITIONS.findall(code)))


def liens(nom: str, code: str, noms: set[str]) -> tuple[set[str], set[str]]:
    """Les fichiers du projet dont celui-ci se sert, et les bibliothèques extérieures."""
    dedans, dehors, dossier = set(), set(), PurePosixPath(nom).parent
    if nom.endswith(".py"):
        try:
            arbre = ast.parse(code)
        except (SyntaxError, ValueError):
            return dedans, dehors
        for n in ast.walk(arbre):
            modules = [a.name for a in n.names] if isinstance(n, ast.Import) else []
            if isinstance(n, ast.ImportFrom):
                base = dossier
                for _ in range(max(0, n.level - 1)):
                    base = base.parent
                prefixe = ((base.as_posix() + "/").replace("./", "") if n.level else "") + (n.module or "").replace(".", "/")
                modules = [f"{prefixe.strip('/')}", *(f"{prefixe.strip('/')}/{a.name}".strip("/") for a in n.names)]
            for m in modules:
                m = m.replace(".", "/")
                vus = {c for c in (f"{m}.py", f"{m}/__init__.py", (dossier / f"{m}.py").as_posix(), (dossier / m / "__init__.py").as_posix()) if c in noms}
                dedans |= vus
                tete = m.split("/")[0]
                if not vus and tete and not (isinstance(n, ast.ImportFrom) and (n.level or m != modules[0].replace(".", "/"))) \
                        and tete not in sys.stdlib_module_names and not any(x.startswith((tete + "/", f"{dossier.as_posix()}/{tete}/")) for x in noms):
                    dehors.add(tete)
        return dedans, dehors
    motifs = _LIENS_HTML if nom.endswith((".html", ".vue", ".svelte")) else _IMPORT_JS if LANGAGES.get(PurePosixPath(nom).suffix) in ("JavaScript", "TypeScript") else None
    for m in motifs.findall(code) if motifs else ():
        if motifs is _LIENS_HTML or m.startswith("."):
            if "://" in m:
                continue
            p = os.path.normpath((dossier / m.lstrip("/")).as_posix()).replace("\\", "/")
            dedans |= {c for c in (p, *(p + e for e in (".js", ".mjs", ".ts", ".tsx", ".jsx", "/index.js", "/index.ts"))) if c in noms}
        elif not m.startswith("node:"):
            dehors.add("/".join(m.split("/")[:2 if m.startswith("@") else 1]))
    return dedans, dehors


def _declarees(nom: str, code: str) -> tuple[list[str], list[str]]:
    """Les bibliothèques et les commandes déclarées par le projet."""
    try:
        if nom.endswith("package.json"):
            d = json.loads(code)
            return [*d.get("dependencies", {}), *d.get("devDependencies", {})], [f"npm run {k} : {v}" for k, v in d.get("scripts", {}).items()]
        if nom.endswith("pyproject.toml"):
            return [re.split(r"[\s<>=!~\[;]", x)[0] for x in tomllib.loads(code).get("project", {}).get("dependencies", [])], []
        if re.search(r"(^|/)requirements[^/]*\.txt$", nom):
            return [re.split(r"[\s<>=!~\[;]", l)[0] for l in code.splitlines() if re.match(r"\w", l)], []
    except (ValueError, AttributeError, TypeError):
        pass
    return [], []


def analyser(noms: list[str], lire: Callable[[str], str | None]) -> dict:
    """Tout ce que le programme peut dire du projet sans deviner."""
    ensemble, codes = set(noms), {n: t for n in noms if (t := lire(n)) is not None}
    langages = Counter()
    for n, t in codes.items():
        if l := LANGAGES.get(PurePosixPath(n).suffix.lower()):
            langages[l] += t.count("\n") + 1
    utilise, dehors, declarees, commandes = {}, set(), [], []
    for n, t in codes.items():
        d, e = liens(n, t, ensemble)
        utilise[n] = d - {n}
        dehors |= e
        a, b = _declarees(n, t)
        declarees += a
        commandes += b
    appeles = set().union(*utilise.values()) if utilise else set()
    entrees = [n for n, t in codes.items() if not est_test(n) and (_ENTREE.search(n) or (n.endswith(".py") and re.search(r"^if __name__\s*==", t, re.M)))]
    tests = [n for n in noms if est_test(n)]
    code = [n for n in codes if LANGAGES.get(PurePosixPath(n).suffix.lower()) in ("Python", "JavaScript", "TypeScript")]
    seuls = [n for n in code if n not in appeles and n not in entrees and n not in tests and not utilise[n] & appeles
             and PurePosixPath(n).name not in ("__init__.py", "setup.py", "conftest.py") and not re.search(r"\.config\.[cm]?[jt]s$|(^|/)coeur|worker", n)]
    return {"noms": noms, "codes": codes, "langages": langages, "utilise": utilise, "dehors": sorted(dehors | set(declarees)), "commandes": commandes,
            "entrees": entrees, "tests": tests, "seuls": seuls if len(code) > 1 else [], "definitions": {n: definitions(n, t) for n, t in codes.items() if n in set(code) | {
                x for x in codes if PurePosixPath(x).suffix.lower() in LANGAGES}}}


def arborescence(noms: list[str], limite: int = 120) -> str:
    lignes, vus = [], set()
    for n in noms:
        p = PurePosixPath(n)
        for k, d in enumerate(p.parts[:-1]):
            if (cle := p.parts[:k + 1]) not in vus:
                vus.add(cle)
                lignes.append("  " * k + d + "/")
        lignes.append("  " * (len(p.parts) - 1) + p.name)
    return "\n".join(lignes[:limite]) + (f"\n… et {len(lignes) - limite} autres lignes" if len(lignes) > limite else "")


def resumer(a: dict, laisses: list[str] = (), limite: int = 6500) -> str:
    """L'analyse en mots, pour l'IA et pour vous."""
    if not a["noms"]:
        return "Projet vide."
    total = sum(a["langages"].values())
    parties = [f"{len(a['noms'])} fichiers. Langages : " + (", ".join(f"{l} ({n} lignes)" for l, n in a["langages"].most_common(6)) or "aucun code") + f". Total : {total} lignes.",
               "Arborescence :\n" + arborescence(a["noms"], 80)]
    if a["entrees"]:
        parties.append("Points d'entrée : " + ", ".join(a["entrees"][:10]))
    if a["commandes"]:
        parties.append("Commandes déclarées : " + " ; ".join(a["commandes"][:8]))
    parties.append("Bibliothèques extérieures : " + (", ".join(a["dehors"][:25]) or "aucune"))
    parties.append("Tests : " + (", ".join(a["tests"][:12]) or "aucun"))
    if l := [f"{n} → {', '.join(sorted(d))}" for n, d in a["utilise"].items() if d]:
        parties.append("Qui utilise quoi :\n" + "\n".join(l[:30]))
    if a["seuls"]:
        parties.append("Peut-être inutiles, car aucun fichier ne les appelle (à vérifier) : " + ", ".join(a["seuls"][:12]))
    if laisses:
        parties.append("Laissés de côté (trop gros, protégés ou sans texte) : " + ", ".join(laisses[:12]) + ("…" if len(laisses) > 12 else ""))
    lisez = next((n for n in a["codes"] if re.fullmatch(r"(readme|lisez[-_]?moi)(\.\w+)?", n, re.I)), None)
    if lisez:
        parties.append(f"Début de {lisez} :\n" + a["codes"][lisez][:900])
    if d := [f"{n} : {', '.join(x[:14])}" for n, x in a["definitions"].items() if x and n not in a["tests"]]:
        parties.append("Fonctions et classes :\n" + "\n".join(d))
    r = "\n\n".join(parties)
    return r if len(r) <= limite else r[:limite] + "\n[…]"


def chercher(codes: dict[str, str], quoi: str, limite: int = 40) -> str:
    """Où se trouve une fonctionnalité : les lignes qui contiennent ces mots, sans tenir compte des accents."""
    mots = [m for m in simple(quoi).split() if len(m) > 1]
    if not mots:
        return "Donnez au moins un mot."
    res = []
    for complet in (True, False):
        for n, t in codes.items():
            for k, l in enumerate(t.split("\n"), 1):
                s = simple(l)
                if (all(m in s for m in mots) if complet else sum(m in s for m in mots) >= max(1, len(mots) // 2)):
                    res.append(f"{n}:{k}: {l.strip()[:180]}")
        if res:
            break
    return "\n".join(res[:limite]) + (f"\n… et {len(res) - limite} autres lignes" if len(res) > limite else "") if res else f"Rien trouvé pour « {quoi} »."
