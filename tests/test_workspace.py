"""Exercise native workspace setup in isolation without changing the checkout."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.fixture
def project(tmp_path):
    root = tmp_path / 'project'
    (root / 'scripts').mkdir(parents=True)
    script = Path(__file__).resolve().parents[1] / 'scripts/workspace.sh'
    shutil.copy(script, root / 'scripts')
    (root / 'legacy').symlink_to('scripts')
    source = root / 'ros2_ws/src'
    source.mkdir(parents=True)
    (source / 'world').write_text('base')
    return root


def prepare(project, workspace=''):
    return subprocess.run(
        ['bash', '-ec', 'source legacy/workspace.sh; prepare_workspace_source'],
        cwd=project, env=dict(os.environ, SITP_RESEARCH_WS=str(workspace)),
        capture_output=True, text=True, check=True)


def test_default_workspace_shares_source_and_survives_move(project):
    prepare(project)
    prepare(project)
    moved = project.rename(project.with_name(project.name + '-moved'))
    source = moved / 'ros2_ws/src'
    assert (source / 'world').read_text() == 'base'
    assert not (moved / 'runtime').exists()
    prepare(moved)


def test_independent_workspace_keeps_private_sources_and_extra_files(project):
    workspace = project / 'isolated/ros2_ws'
    prepare(project, workspace)
    src = workspace / 'src'
    (src / 'world').write_text('changed')
    assert (project / 'ros2_ws/src/world').read_text() == 'base'
    (src / 'extra').touch()
    prepare(project, workspace)
    assert (src / 'extra').exists()


def test_unrelated_source_link_is_never_written_through(project):
    workspace = project / 'isolated/ros2_ws'
    workspace.mkdir(parents=True)
    other = project / 'other'
    other.mkdir()
    (workspace / 'src').symlink_to(other)
    with pytest.raises(subprocess.CalledProcessError):
        prepare(project, workspace)
    assert not list(other.iterdir())


def test_workspace_paths_from_legacy_link(project):
    for selected, expected in [('', project / 'ros2_ws'), ('custom', project / 'custom')]:
        result = subprocess.run(
            ['bash', '-ec', 'source legacy/workspace.sh; echo "$research_workspace"'],
            cwd=project, env=dict(os.environ, SITP_RESEARCH_WS=selected),
            text=True, capture_output=True, check=True)
        assert Path(result.stdout.strip()) == expected.resolve()
