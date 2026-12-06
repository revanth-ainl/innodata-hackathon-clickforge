"""Access to the target repository checkout: cloning, API mapping, novelty search, patching."""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .config import settings


def git(*args: str, cwd: Path, check: bool = True) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def ensure_clone() -> Path:
    """Clone the target repository (full history, needed for the novelty check) and pin the base commit."""
    path = settings.click_dir
    if not (path / ".git").exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", settings.repo_url, str(path)], check=True)
    else:
        git("fetch", "-q", "origin", cwd=path, check=False)
    git("checkout", "-q", "--detach", settings.base_commit, cwd=path)
    head = git("rev-parse", "HEAD", cwd=path).strip()
    if head != settings.base_commit:
        raise RuntimeError(f"expected {settings.base_commit}, got {head}")
    return path


def upstream_ref(repo: Path) -> str:
    """Newest upstream code to check novelty against (origin/main if present)."""
    for ref in ("origin/main", "origin/HEAD", "HEAD"):
        if git("rev-parse", "--verify", "-q", ref, cwd=repo, check=False).strip():
            return ref
    return "HEAD"


def read(repo: Path, rel: str) -> str:
    return (repo / rel).read_text()


def source_files(repo: Path) -> list[str]:
    return sorted(str(p.relative_to(repo)) for p in (repo / settings.target.source_dir).rglob("*.py"))


def api_summary(repo: Path) -> str:
    """Compact outline of the public API: classes, methods and functions with signatures."""
    lines: list[str] = []
    for rel in source_files(repo):
        tree = ast.parse(read(repo, rel))
        mod_lines: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                bases = ", ".join(ast.unparse(b) for b in node.bases)
                mod_lines.append(f"class {node.name}({bases})")
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                        not item.name.startswith("_") or item.name == "__init__"
                    ):
                        mod_lines.append(f"    def {item.name}({_args(item)})")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                mod_lines.append(f"def {node.name}({_args(node)})")
        if mod_lines:
            lines.append(f"# {rel}")
            lines.extend(mod_lines)
    return "\n".join(lines)


def _args(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    text = ast.unparse(fn.args)
    return text if len(text) < 160 else text[:157] + "..."


def search_upstream(repo: Path, terms: list[str]) -> dict[str, list[str]]:
    """Look for proposed API identifiers in the newest upstream source, docs and changelog."""
    ref = upstream_ref(repo)
    hits: dict[str, list[str]] = {}
    for term in terms:
        term = term.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{3,}", term):
            continue
        out = git(
            "grep", "-n", "-w", "-I", "-e", term, ref, "--", *settings.target.novelty_paths,
            cwd=repo, check=False,
        )
        matches = [line for line in out.splitlines() if line.strip()]
        if matches:
            hits[term] = matches[:5]
    return hits


@contextmanager
def worktree():
    """A throwaway copy of the repository at the base commit."""
    tmp = Path(tempfile.mkdtemp(prefix="clickforge-wt-"))
    target = tmp / settings.target.name
    git("worktree", "add", "-q", "--detach", str(target), settings.base_commit, cwd=settings.click_dir)
    try:
        yield target
    finally:
        git("worktree", "remove", "--force", str(target), cwd=settings.click_dir, check=False)
        shutil.rmtree(tmp, ignore_errors=True)


class EditError(ValueError):
    pass


def apply_edits(root: Path, edits: list[dict]) -> None:
    """Apply search/replace edits. An empty search string creates (or overwrites) a file."""
    for edit in edits:
        rel = edit["file"].strip().lstrip("/")
        if rel.startswith("tests/") or ".." in rel:
            raise EditError(f"solution may not touch {rel}")
        path = root / rel
        search, replace = edit["search"], edit["replace"]
        if not search.strip():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(replace)
            continue
        if not path.exists():
            raise EditError(f"{rel} does not exist")
        text = path.read_text()
        count = text.count(search)
        if count == 0:
            raise EditError(f"search block not found in {rel}:\n{search[:400]}")
        if count > 1:
            raise EditError(f"search block matches {count} times in {rel}; make it unique:\n{search[:400]}")
        path.write_text(text.replace(search, replace, 1))


def diff_against_base(root: Path) -> str:
    git("add", "-A", cwd=root)
    return git("diff", "--cached", "--binary", settings.base_commit, "--", ".", ":(exclude)tests", cwd=root)


def build_patch(edits: list[dict]) -> str:
    with worktree() as wt:
        apply_edits(wt, edits)
        patch = diff_against_base(wt)
    if not patch.strip():
        raise EditError("edits produced an empty patch")
    return patch


def apply_patch_to(root: Path, patch: str) -> None:
    proc = subprocess.run(
        ["git", "apply", "--whitespace=nowarn", "-"], input=patch, text=True, cwd=root, capture_output=True
    )
    if proc.returncode != 0:
        raise EditError(f"patch does not apply: {proc.stderr}")
