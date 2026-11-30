"""Build a Notebook+ download-and-run bundle for Linux or Windows.

    python release/make_bundle.py --target linux-x64 --version v1.0.0 [--out dist]

Run it after `npm run build` in frontend/ (on the target OS: the web UI's
server includes native packages). The bundle holds the Python app, the built
web UI, SurrealDB, Node.js and uv; uv installs Python and the Python packages
on first start. See release/README.txt for what users get.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import shutil
import stat
import subprocess
import tarfile
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RELEASE = REPO / "release"

NODE_VERSION = "22.23.5"
SURREAL_VERSION = "2.7.0"
UV_VERSION = "0.13.9"

TARGETS = {
    "linux-x64": {
        "node": f"node-v{NODE_VERSION}-linux-x64.tar.xz",
        "surreal": f"surreal-v{SURREAL_VERSION}.linux-amd64.tgz",
        "uv": "uv-x86_64-unknown-linux-gnu.tar.gz",
        "archive": "tar.gz",
    },
    "windows-x64": {
        "node": f"node-v{NODE_VERSION}-win-x64.zip",
        "surreal": f"surreal-v{SURREAL_VERSION}.windows-amd64.exe",
        "uv": "uv-x86_64-pc-windows-msvc.zip",
        "archive": "zip",
    },
}

# The Python app: what run_api.py needs, nothing else from the repository.
APP_PATHS = [
    "api",
    "open_notebook",
    "commands",
    "prompts",
    "run_api.py",
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    "LICENSE",
    "scripts/setup_check.py",
]

CACHE = Path(
    os.environ.get(
        "NOTEBOOK_PLUS_BUNDLE_CACHE", Path.home() / ".cache" / "notebook-plus-bundle"
    )
)


def download(url: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / url.rsplit("/", 1)[-1]
    if not cached.exists():
        print(f"  downloading {url}")
        request = urllib.request.Request(
            url, headers={"User-Agent": "notebook-plus-release"}
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            cached.write_bytes(response.read())
    return cached.read_bytes()


def checked(url: str, expected: str | None) -> bytes:
    data = download(url)
    if expected:
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected:
            (CACHE / url.rsplit("/", 1)[-1]).unlink(missing_ok=True)
            raise SystemExit(f"checksum mismatch for {url}: {actual} != {expected}")
    return data


def node_sha(name: str) -> str:
    sums = download(f"https://nodejs.org/dist/v{NODE_VERSION}/SHASUMS256.txt").decode()
    for line in sums.splitlines():
        digest, _, file = line.partition("  ")
        if file.strip() == name:
            return digest
    raise SystemExit(f"{name} is not in Node's SHASUMS256.txt")


def tracked(path: str) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", path], cwd=REPO, capture_output=True, check=True
    )
    return [p for p in out.stdout.decode().split("\0") if p]


def copy_app(app: Path) -> None:
    for path in APP_PATHS:
        for file in tracked(path):
            target = app / file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / file, target)


def copy_frontend(app: Path) -> None:
    built = REPO / "frontend" / ".next"
    standalone = built / "standalone"
    if not (standalone / "server.js").exists():
        raise SystemExit(
            "Build the web UI first: cd frontend && npm ci && npm run build"
        )
    dest = app / "frontend"
    shutil.copytree(
        standalone,
        dest,
        symlinks=False,
        ignore=shutil.ignore_patterns(".env", ".env.*", "data"),
    )
    shutil.rmtree(dest / ".next" / "static", ignore_errors=True)
    shutil.copytree(built / "static", dest / ".next" / "static")
    shutil.rmtree(dest / "public", ignore_errors=True)
    shutil.copytree(REPO / "frontend" / "public", dest / "public")


def unpack_member(archive_bytes: bytes, kind: str, wanted: str, dest: Path) -> None:
    """Extract one file (by base name) from a tar/zip into dest."""
    if kind == "zip":
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as z:
            for name in z.namelist():
                if name.rsplit("/", 1)[-1] == wanted:
                    dest.write_bytes(z.read(name))
                    return
    else:
        with tarfile.open(fileobj=io.BytesIO(archive_bytes)) as t:
            for member in t.getmembers():
                if member.isfile() and member.name.rsplit("/", 1)[-1] == wanted:
                    dest.write_bytes(t.extractfile(member).read())  # type: ignore[union-attr]
                    return
    raise SystemExit(f"{wanted} not found in the download")


def add_runtimes(root: Path, target: str) -> None:
    spec = TARGETS[target]
    windows = target.startswith("windows")
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)

    uv_url = (
        f"https://github.com/astral-sh/uv/releases/download/{UV_VERSION}/{spec['uv']}"
    )
    uv_sha = download(uv_url + ".sha256").decode().split()[0]
    uv_bytes = checked(uv_url, uv_sha)
    for tool in ("uv", "uvx"):
        name = tool + (".exe" if windows else "")
        unpack_member(uv_bytes, "zip" if windows else "tar", name, bin_dir / name)

    surreal = download(
        f"https://download.surrealdb.com/v{SURREAL_VERSION}/{spec['surreal']}"
    )
    if windows:
        (bin_dir / "surreal.exe").write_bytes(surreal)
    else:
        unpack_member(surreal, "tar", "surreal", bin_dir / "surreal")

    node_url = f"https://nodejs.org/dist/v{NODE_VERSION}/{spec['node']}"
    node_bytes = checked(node_url, node_sha(spec["node"]))
    node_dir = bin_dir / "node"
    node_dir.mkdir(exist_ok=True)
    if windows:
        unpack_member(node_bytes, "zip", "node.exe", node_dir / "node.exe")
        (node_dir / "LICENSE").write_text(
            "Node.js licence: https://github.com/nodejs/node/blob/main/LICENSE\n"
        )
    else:
        (node_dir / "bin").mkdir(exist_ok=True)
        unpack_member(node_bytes, "tar", "node", node_dir / "bin" / "node")
        unpack_member(node_bytes, "tar", "LICENSE", node_dir / "LICENSE")


def make_executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=sorted(TARGETS), required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", default="dist")
    args = parser.parse_args()

    version = args.version.lstrip("v")
    name = f"notebook-plus-{version}-{args.target}"
    out = Path(args.out).resolve()
    root = out / name
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    print(f"Building {name}")

    copy_app(root / "app")
    copy_frontend(root / "app")
    add_runtimes(root, args.target)
    for file in ("launcher.py", "README.txt"):
        shutil.copy2(RELEASE / file, root / file)
    shutil.copy2(REPO / "LICENSE", root / "LICENSE")
    if args.target.startswith("windows"):
        shutil.copy2(RELEASE / "Notebook+.cmd", root / "Notebook+.cmd")
    else:
        shutil.copy2(RELEASE / "notebook-plus", root / "notebook-plus")
        shutil.copytree(RELEASE / "linux", root / "linux")
        for exe in (
            root / "notebook-plus",
            root / "linux" / "notebook-plus-window",
            root / "bin" / "uv",
            root / "bin" / "uvx",
            root / "bin" / "surreal",
            root / "bin" / "node" / "bin" / "node",
        ):
            make_executable(exe)

    if TARGETS[args.target]["archive"] == "zip":
        archive = out / f"{name}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for entry in sorted(root.rglob("*")):
                if entry.is_file():
                    z.write(entry, Path(name) / entry.relative_to(root))
    else:
        archive = out / f"{name}.tar.gz"
        with tarfile.open(archive, "w:gz", compresslevel=6) as t:
            t.add(root, arcname=name)
    size = archive.stat().st_size / 1e6
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (out / f"{archive.name}.sha256").write_text(f"{digest}  {archive.name}\n")
    print(f"Wrote {archive} ({size:.0f} MB)")


if __name__ == "__main__":
    main()
