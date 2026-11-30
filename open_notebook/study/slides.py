"""Export slide decks (Marp Markdown) to PDF and PowerPoint with Marp CLI.

Marp CLI is a Node tool. From source it lives in scripts/marp
(`npm ci --prefix scripts/marp`); elsewhere set MARP_CLI or put `marp` on
PATH. It renders with a Chromium-family browser: set MARP_BROWSER_PATH (or
CHROME_PATH), or have chromium, google-chrome, brave or microsoft-edge on PATH.

The deck is model-generated, so Marp runs without --html and without
--allow-local-files: raw HTML is sanitised and local files can't be read.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
from pathlib import Path
from typing import Literal, Optional

from loguru import logger

from open_notebook.exceptions import ConfigurationError, ExternalServiceError

ROOT = Path(__file__).resolve().parents[2]
THEME_PATH = Path(__file__).resolve().parent / "marp" / "open-notebook.css"
EXPORT_TIMEOUT_SECONDS = 180

ExportFormat = Literal["pdf", "pptx"]

_BROWSERS = (
    "chromium",
    "chromium-browser",
    "google-chrome",
    "google-chrome-stable",
    "brave",
    "brave-browser",
    "microsoft-edge",
)


def theme_css() -> str:
    return THEME_PATH.read_text(encoding="utf-8")


def find_marp() -> str:
    configured = os.environ.get("MARP_CLI", "").strip()
    if configured:
        return configured
    local = ROOT / "scripts" / "marp" / "node_modules" / ".bin" / "marp"
    if local.exists():
        return str(local)
    on_path = shutil.which("marp")
    if on_path:
        return on_path
    raise ConfigurationError(
        "Exporting slides needs Marp CLI. From source run "
        "`npm ci --prefix scripts/marp`, or set MARP_CLI."
    )


def find_browser() -> Optional[str]:
    for variable in ("MARP_BROWSER_PATH", "CHROME_PATH"):
        value = os.environ.get(variable, "").strip()
        if value:
            return value
    for name in _BROWSERS:
        path = shutil.which(name)
        if path:
            return path
    return None


async def export_deck(markdown: str, fmt: ExportFormat) -> bytes:
    """Render a Marp deck to PDF or PPTX bytes."""
    marp = find_marp()
    env = dict(os.environ)
    browser = find_browser()
    if browser:
        env["CHROME_PATH"] = browser
    with tempfile.TemporaryDirectory(prefix="slides-") as tmp:
        deck = Path(tmp) / "deck.md"
        output = Path(tmp) / f"deck.{fmt}"
        deck.write_text(markdown, encoding="utf-8")
        # The deck goes first: --theme-set takes several values and would
        # swallow a path that follows it.
        command = [
            marp,
            str(deck),
            "--no-stdin",
            f"--{fmt}",
            "-o",
            str(output),
            "--theme-set",
            str(THEME_PATH),
        ]
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=tmp,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await asyncio.wait_for(
                process.communicate(), timeout=EXPORT_TIMEOUT_SECONDS
            )
        except TimeoutError as e:
            process.kill()
            await process.wait()
            raise ExternalServiceError("Exporting the slides took too long.") from e
        if process.returncode != 0 or not output.exists():
            detail = stderr.decode("utf-8", "replace").strip().splitlines()[-3:] or [
                "Marp produced no file"
            ]
            logger.error(f"Marp export failed ({process.returncode}): {detail}")
            hint = (
                ""
                if browser
                else " No Chrome, Chromium, Brave or Edge was found; set MARP_BROWSER_PATH."
            )
            raise ExternalServiceError(
                f"Exporting the slides failed: {' '.join(detail)[:300]}{hint}"
            )
        return output.read_bytes()
