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

CLICK_REPO_URL = "https://github.com/pallets/click.git"
BASE_RELEASE = "8.5.1"
BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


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
class Settings:
    work_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("CLICKFORGE_WORK_DIR", PROJECT_ROOT / "work"))
    )
    tasks_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("CLICKFORGE_TASKS_DIR", PROJECT_ROOT / "tasks"))
    )
    evidence_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "evidence")
    base_commit: str = BASE_COMMIT
    base_release: str = BASE_RELEASE
    repo_url: str = CLICK_REPO_URL
    max_repair_rounds: int = int(os.environ.get("CLICKFORGE_MAX_REPAIRS", "4"))
    min_feature_tests: int = 6

    @property
    def click_dir(self) -> Path:
        return self.work_dir / "click"

    @property
    def runs_dir(self) -> Path:
        return self.work_dir / "runs"

    @property
    def image_tag(self) -> str:
        return f"clickforge-base:{self.base_commit[:12]}"


settings = Settings()
