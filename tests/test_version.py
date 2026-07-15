import tomllib
from pathlib import Path

from app.version import DISPLAY_TITLE, __version__


def test_version_sources_are_consistent():
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as handle:
        project_version = tomllib.load(handle)["project"]["version"]
    assert (root / "VERSION").read_text(encoding="utf-8").strip() == __version__
    assert project_version == __version__
    assert f"pfBlocker Portal v{__version__}" == DISPLAY_TITLE
