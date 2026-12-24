"""
Let pytubefix use the Node.js that Notebook+ already runs on.

content-core falls back to pytubefix for YouTube transcripts, and pytubefix
takes its Node.js from the ``nodejs-wheel-binaries`` package: a second, 200 MB
copy. pyproject.toml leaves that package out, and this module stands in for the
one attribute pytubefix reads from it (``nodejs_wheel.executable.ROOT_DIR``).
"""

import importlib.util
import os
import shutil
import sys
from types import ModuleType
from typing import Optional

from loguru import logger


def node_root() -> Optional[str]:
    """The folder pytubefix expects: node.exe in it, or bin/node on Unix."""
    node = shutil.which("node")
    if not node:
        return None
    if os.name == "nt":
        return os.path.dirname(node)
    for path in (node, os.path.realpath(node)):
        folder, name = os.path.split(path)
        if name == "node" and os.path.basename(folder) == "bin":
            return os.path.dirname(folder)
    return None


def provide_node_to_pytubefix() -> None:
    """Register the stand-in, unless the real package is installed."""
    if (
        "nodejs_wheel" in sys.modules
        or importlib.util.find_spec("nodejs_wheel") is not None
    ):
        return
    root = node_root()
    if root is None:
        logger.debug("Node.js is not on PATH: no pytubefix fallback for YouTube")
        return
    package = ModuleType("nodejs_wheel")
    package.__path__ = []
    executable = ModuleType("nodejs_wheel.executable")
    setattr(executable, "ROOT_DIR", root)
    setattr(package, "executable", executable)
    sys.modules["nodejs_wheel"] = package
    sys.modules["nodejs_wheel.executable"] = executable
