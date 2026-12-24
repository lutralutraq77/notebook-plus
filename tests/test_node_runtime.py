"""pytubefix runs on the Node.js on PATH instead of a second copy."""

import os
import sys

import pytest

from open_notebook.utils import node_runtime


@pytest.fixture
def no_node_package(monkeypatch):
    for name in ("nodejs_wheel", "nodejs_wheel.executable"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setattr(node_runtime.importlib.util, "find_spec", lambda name: None)
    yield
    for name in ("nodejs_wheel", "nodejs_wheel.executable"):
        sys.modules.pop(name, None)


@pytest.mark.skipif(os.name == "nt", reason="Unix folder layout")
def test_pytubefix_gets_the_node_on_path(no_node_package, monkeypatch, tmp_path):
    node = tmp_path / "bin" / "node"
    node.parent.mkdir()
    node.write_text("#!/bin/sh\n")
    node.chmod(0o755)
    monkeypatch.setenv("PATH", str(node.parent))
    node_runtime.provide_node_to_pytubefix()

    import nodejs_wheel.executable  # type: ignore[import-not-found]

    assert nodejs_wheel.executable.ROOT_DIR == str(tmp_path)


def test_without_node_nothing_is_registered(no_node_package, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    node_runtime.provide_node_to_pytubefix()
    assert "nodejs_wheel" not in sys.modules
