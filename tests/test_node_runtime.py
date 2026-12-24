"""pytubefix works without its own copy of Node.js."""

import io
import json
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


def test_pytubefix_reads_captions_without_node(no_node_package, monkeypatch, tmp_path):
    """The YouTube fallback works on a computer that has no Node.js."""
    for name in [n for n in sys.modules if n.split(".")[0] == "pytubefix"]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setenv("PATH", str(tmp_path))
    node_runtime.provide_node_to_pytubefix()

    from pytubefix import YouTube, request

    track = {
        "baseUrl": "https://example.com/captions?v=1",
        "name": {"simpleText": "English"},
        "languageCode": "en",
        "vssId": ".en",
    }
    player = {
        "playabilityStatus": {"status": "OK"},
        "captions": {"playerCaptionsTracklistRenderer": {"captionTracks": [track]}},
    }
    monkeypatch.setattr(
        request,
        "_execute_request",
        lambda *args, **kwargs: io.BytesIO(json.dumps(player).encode()),
    )
    captions = YouTube("https://www.youtube.com/watch?v=dQw4w9WgXcQ").captions
    assert [caption.code for caption in captions] == ["en"]
