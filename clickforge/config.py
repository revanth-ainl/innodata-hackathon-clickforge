"""Central configuration for the ClickForge pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


def _project_root() -> Path:
    """Source checkout when run from the repo; otherwise the current directory."""
    if os.environ.get("CLICKFORGE_HOME"):
        return Path(os.environ["CLICKFORGE_HOME"]).resolve()
    if (PACKAGE_DIR.parent / "pyproject.toml").exists():
        return PACKAGE_DIR.parent
    return Path.cwd()


PROJECT_ROOT = _project_root()
TEMPLATES_DIR = PACKAGE_DIR / "templates"
PROMPTS_DIR = PACKAGE_DIR / "prompts"

TARGETS_DIR = PACKAGE_DIR / "targets"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader so API keys never need to be exported by hand."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(PROJECT_ROOT / ".env")


@dataclass
class Target:
    """One repository the factory can generate tasks for (see targets/*.toml)."""

    name: str
    description: str
    repo_url: str
    repository: str
    license: str
    language: str
    release: str
    base_commit: str
    source_dir: str
    tests_dir: str
    style_example: str
    omit_from_proposals: list[str]
    novelty_paths: list[str]
    apt_packages: list[str]
    test_requirements: list[str]
    testing_tools: str
    test_fixtures: str
    error_types: str
    generic_words: list[str]
    default_focus: list[str]
    focus: dict[str, dict]

    @property
    def example_file(self) -> str:
        """A real source file, used in the edit-format examples of the prompts."""
        for info in self.focus.values():
            if info["files"]:
                return info["files"][0]
        return f"{self.source_dir}/__init__.py"

    def prompt_fields(self) -> dict[str, str]:
        return {
            "project": self.name,
            "project_description": self.description,
            "source_dir": self.source_dir,
            "testing_tools": self.testing_tools,
            "test_fixtures": self.test_fixtures,
            "error_types": self.error_types,
            "example_file": self.example_file,
            "release": self.release,
            "commit": self.base_commit,
        }


def load_target(spec: str | None = None) -> Target:
    """Load a target profile by name (clickforge/targets/<name>.toml) or by path."""
    import tomllib

    spec = spec or os.environ.get("CLICKFORGE_TARGET", "click")
    path = Path(spec)
    if not path.suffix:
        path = TARGETS_DIR / f"{spec}.toml"
    data = tomllib.loads(path.read_text())
    return Target(**data["target"], focus=data.get("focus", {}))


@dataclass
class Settings:
    work_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("CLICKFORGE_WORK_DIR", PROJECT_ROOT / "work"))
    )
    tasks_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("CLICKFORGE_TASKS_DIR", PROJECT_ROOT / "tasks"))
    )
    evidence_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("CLICKFORGE_EVIDENCE_DIR", PROJECT_ROOT / "evidence"))
    )
    target: Target = field(default_factory=load_target)
    max_repair_rounds: int = int(os.environ.get("CLICKFORGE_MAX_REPAIRS", "4"))
    min_feature_tests: int = 6

    @property
    def base_commit(self) -> str:
        return self.target.base_commit

    @property
    def base_release(self) -> str:
        return self.target.release

    @property
    def repo_url(self) -> str:
        return self.target.repo_url

    @property
    def click_dir(self) -> Path:
        """Checkout of the target repository (named for the default target)."""
        return self.work_dir / self.target.name

    @property
    def runs_dir(self) -> Path:
        return self.work_dir / "runs"

    @property
    def image_tag(self) -> str:
        return f"clickforge-base:{self.base_commit[:12]}"


settings = Settings()
