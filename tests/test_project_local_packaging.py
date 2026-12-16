"""An archive inside the project must not include itself or generated workspaces."""
import importlib.util
import json
from pathlib import Path
import sys
import tarfile

import pytest

spec=importlib.util.spec_from_file_location('project_packaging',Path(__file__).resolve().parents[1]/'scripts/package_simulation_v2.py')
packaging=importlib.util.module_from_spec(spec);spec.loader.exec_module(packaging)


def fixture_project(tmp_path,monkeypatch):
    project = tmp_path / 'project'
    (project / 'scripts').mkdir(parents=True)
    (project/'source.py').write_text('fixture source\n')
    monkeypatch.setattr(packaging,'__file__',str(project/'scripts/package_simulation_v2.py'))
    return project


def test_in_project_release_excludes_old_bundles_and_keeps_native_install(tmp_path,monkeypatch):
    project = fixture_project(tmp_path,monkeypatch)
    native=project/'runtime/ros2_ws/install';native.mkdir(parents=True);(native/'runtime.txt').write_text('fixture runtime')
    for folder in ('archive', 'ros2_ws/install', 'local_runs', 'results/local_runs'):
        path = project / folder
        path.mkdir(parents=True)
        (path / 'exclude_me').touch()
    old=project/'local_artifacts/prior_release';old.mkdir(parents=True);(old/'bundle.tar.gz').write_bytes(b'fixture old archive')
    output=project/'archives/new_release';evidence=project/'results/release'
    monkeypatch.setattr(sys,'argv',['package','--output',str(output),'--evidence-root',str(evidence),
                                   '--native-install',str(native),'--runtime-scope','full'])
    packaging.main()
    with tarfile.open(output/'source_and_results.tar.gz') as archive:
        names=archive.getnames()
    assert not any(name.endswith('exclude_me') for name in names)
    assert 'source.py' in names
    assert 'results/release/sha256_manifest.json' in names
    assert not any(name.startswith(('archives/','runtime/','local_artifacts/')) for name in names)
    with tarfile.open(output/'native_ros_install.tar.gz') as archive:
        assert archive.extractfile('runtime.txt').read()==b'fixture runtime'
    indexed=json.loads((evidence/'sha256_manifest.json').read_text())['files']
    assert not any(name.startswith(('archives/','runtime/','local_artifacts/')) for name in indexed)


def test_project_root_cannot_be_an_archive_destination(tmp_path,monkeypatch):
    project = fixture_project(tmp_path,monkeypatch)
    monkeypatch.setattr(sys,'argv',['package','--output',str(project),'--evidence-root',str(project/'results/release')])
    with pytest.raises(ValueError,match='project root'):packaging.main()
    assert not (project/'source_and_results.tar.gz').exists()
