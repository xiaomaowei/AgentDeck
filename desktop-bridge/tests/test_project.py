from pathlib import Path

import agentdeck_bridge.models as models
from agentdeck_bridge.models import resolve_project


def test_git_root_resolution(tmp_path: Path) -> None:
    repo = tmp_path / "AgentDeck"
    git_dir = repo / ".git"
    git_dir.mkdir(parents=True)
    nested_dir = repo / "android-app" / "app"
    nested_dir.mkdir(parents=True)

    project_id, name = resolve_project(str(nested_dir))
    assert project_id == str(repo.resolve())
    assert name == "AgentDeck"


def test_temporary_dir_skipped(tmp_path: Path) -> None:
    temp_dir = tmp_path / "Codex" / "2026-08-07" / "an"
    temp_dir.mkdir(parents=True)

    project_id, name = resolve_project(str(temp_dir))
    assert project_id is None
    assert name == "an"


def test_non_git_formal_project(tmp_path: Path) -> None:
    py_project = tmp_path / "my_py_app"
    py_project.mkdir(parents=True)
    (py_project / "pyproject.toml").touch()

    sub_dir = py_project / "src" / "sub"
    sub_dir.mkdir(parents=True)

    project_id, name = resolve_project(str(sub_dir))
    assert project_id == str(py_project.resolve())
    assert name == "my_py_app"


def test_sln_formal_project(tmp_path: Path) -> None:
    dotnet_project = tmp_path / "DotNetApp"
    dotnet_project.mkdir(parents=True)
    (dotnet_project / "App.sln").touch()

    project_id, name = resolve_project(str(dotnet_project))
    assert project_id == str(dotnet_project.resolve())
    assert name == "DotNetApp"


def test_codex_internal_directory_is_not_a_project(tmp_path: Path, monkeypatch) -> None:
    codex_root = tmp_path / ".codex"
    memories_dir = codex_root / "memories"
    (memories_dir / ".git").mkdir(parents=True)
    monkeypatch.setattr(models, "CODEX_INTERNAL_ROOT", codex_root)

    project_id, name = resolve_project(str(memories_dir))

    assert project_id is None
    assert name == "memories"
