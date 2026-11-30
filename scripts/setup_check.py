"""Check (and optionally set up) a self-hosted Open Notebook.

    uv run python scripts/setup_check.py              # check only
    uv run python scripts/setup_check.py --configure  # set up Claude Code, then check

Run it from the repository root while the app is running (for example after
``scripts/run-local.sh start``). It reads ``.env`` for the password and talks
to the API at ``OPEN_NOTEBOOK_API`` (default ``http://127.0.0.1:5055``).

What it checks:

- the API answers and requires a password;
- no ``ANTHROPIC_API_KEY`` is set (it would take priority over a Claude plan);
- Claude Code is signed in with a Claude plan, and every Claude Code model
  registered in Open Notebook is one the plan offers;
- default models are assigned, and the default chat model answers;
- for any Ollama or OpenAI-compatible server (Speaches, LM Studio...) set up
  in Manage → Models: the server answers, and every registered model name
  exactly matches one the server has (mismatched names are the most common
  local-setup failure).

``--configure`` only fills gaps: it adds a Claude Code configuration and its
models if there is none, assigns defaults that are empty (Opus for chat,
Sonnet for transformations and tools, Sonnet as the plan-limit fallback), and
turns off embedding for new sources when no embedding model is set. It never
changes a choice you made in the UI.

Exit status is 0 when nothing failed.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CLAUDE_CODE = "claude_code"
CONFIG_NAME = "Claude Code (subscription)"
# Defaults --configure assigns when empty: (slot, preferred model names).
DEFAULT_PLAN = (
    ("default_chat_model", ("opus", "sonnet")),
    ("default_transformation_model", ("sonnet", "haiku")),
    ("default_tools_model", ("sonnet",)),
)

OK, WARN, FAIL, INFO = "ok", "warn", "FAIL", "info"
_MARK = {OK: "✓", WARN: "!", FAIL: "✗", INFO: "·"}


class Report:
    def __init__(self) -> None:
        self.failures = 0

    def line(self, status: str, message: str, hint: str = "") -> None:
        if status == FAIL:
            self.failures += 1
        print(f" {_MARK[status]} {message}")
        if hint:
            for row in hint.splitlines():
                print(f"     {row}")


# ---------------------------------------------------------------------------
# Pure helpers (unit-tested in tests/test_setup_check.py)
# ---------------------------------------------------------------------------


def ollama_name_variants(name: str) -> set[str]:
    """Names Ollama treats as the same model: `x` is `x:latest`."""
    name = name.strip()
    if ":" in name:
        base, tag = name.rsplit(":", 1)
        return {name, base} if tag == "latest" else {name}
    return {name, f"{name}:latest"}


def missing_models(
    registered: Sequence[str], available: Sequence[str], provider: str
) -> List[str]:
    """Registered model names the server does not have."""
    if provider == "ollama":
        have: set[str] = set()
        for name in available:
            have |= ollama_name_variants(name)
        return [n for n in registered if not (ollama_name_variants(n) & have)]
    have_exact = {a.strip() for a in available}
    return [n for n in registered if n.strip() not in have_exact]


def close_matches(name: str, available: Sequence[str]) -> List[str]:
    """Installed names that look like what was meant (same family)."""
    family = name.split(":")[0].split("/")[-1].lower()
    return [a for a in available if family and family in a.lower()][:3]


def pick(preferences: Sequence[str], names: Sequence[str]) -> Optional[str]:
    for preferred in preferences:
        if preferred in names:
            return preferred
    return None


# ---------------------------------------------------------------------------
# API access
# ---------------------------------------------------------------------------


def load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover
        return
    load_dotenv(ROOT / ".env", override=False)


class Api:
    def __init__(self, base: str, password: str) -> None:
        headers = {"Authorization": f"Bearer {password}"} if password else {}
        self.client = httpx.AsyncClient(base_url=base, headers=headers, timeout=120)

    async def get(self, path: str) -> Any:
        r = await self.client.get(path)
        r.raise_for_status()
        return r.json()

    async def post(self, path: str, body: Optional[dict] = None) -> Any:
        r = await self.client.post(path, json=body or {})
        r.raise_for_status()
        return r.json()

    async def put(self, path: str, body: dict) -> Any:
        r = await self.client.put(path, json=body)
        r.raise_for_status()
        return r.json()


# ---------------------------------------------------------------------------
# Configure
# ---------------------------------------------------------------------------


async def configure(api: Api, report: Report) -> None:
    print("Configure")
    creds = await api.get("/api/credentials")
    cred = next((c for c in creds if c["provider"] == CLAUDE_CODE), None)
    if cred is None:
        cred = await api.post(
            "/api/credentials",
            {"name": CONFIG_NAME, "provider": CLAUDE_CODE, "modalities": ["language"]},
        )
        report.line(OK, f"Added the '{CONFIG_NAME}' configuration")

    models = await api.get("/api/models")
    have = {m["name"] for m in models if m["provider"] == CLAUDE_CODE}
    discovered = await api.post(f"/api/credentials/{cred['id']}/discover")
    new = [
        {"name": m["name"], "provider": CLAUDE_CODE, "model_type": "language"}
        for m in discovered.get("discovered", [])
        if m["name"] not in have
    ]
    if new:
        await api.post(
            f"/api/credentials/{cred['id']}/register-models", {"models": new}
        )
        report.line(OK, "Registered " + ", ".join(m["name"] for m in new))

    models = await api.get("/api/models")
    by_name = {
        m["name"]: m["id"]
        for m in models
        if m["provider"] == CLAUDE_CODE and m["type"] == "language"
    }
    defaults = await api.get("/api/models/defaults")
    model_ids = {m["id"] for m in models}
    updates: Dict[str, str] = {}
    for slot, preferences in DEFAULT_PLAN:
        if defaults.get(slot) in model_ids:
            continue
        choice = pick(preferences, list(by_name))
        if choice:
            updates[slot] = by_name[choice]
    chat_id = updates.get("default_chat_model") or defaults.get("default_chat_model")
    if not defaults.get("fallback_model") and chat_id == by_name.get("opus"):
        if "sonnet" in by_name:
            updates["fallback_model"] = by_name["sonnet"]
    if updates:
        await api.put("/api/models/defaults", updates)
        names = {v: k for k, v in by_name.items()}
        report.line(
            OK,
            "Assigned "
            + ", ".join(f"{slot} → {names[mid]}" for slot, mid in updates.items()),
        )

    if not defaults.get("default_embedding_model"):
        settings = await api.get("/api/settings")
        if settings.get("default_embedding_option") != "never":
            await api.put("/api/settings", {"default_embedding_option": "never"})
            report.line(
                OK, "No embedding model: new sources won't be queued for embedding"
            )
    print()


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


async def check_local_server(
    api: Api, report: Report, cred: dict, models: List[dict]
) -> None:
    provider = cred["provider"]
    base = (cred.get("base_url") or "").rstrip("/")
    if not base:
        report.line(WARN, f"'{cred['name']}' has no base URL")
        return
    url = f"{base}/api/tags" if provider == "ollama" else f"{base}/models"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(url)
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        report.line(
            FAIL,
            f"'{cred['name']}' doesn't answer at {url}",
            f"{type(e).__name__}: {str(e)[:120]}\n"
            "Is the server running, and is this URL reachable from where the API runs?",
        )
        return
    if provider == "ollama":
        available = [m.get("name", "") for m in data.get("models", [])]
    else:
        available = [m.get("id", "") for m in data.get("data", [])]
    registered = [m["name"] for m in models if m.get("credential") == cred["id"]]
    report.line(OK, f"'{cred['name']}' answers ({len(available)} models installed)")
    for name in missing_models(registered, available, provider):
        near = close_matches(name, available)
        report.line(
            FAIL,
            f"'{name}' is registered but not installed on '{cred['name']}'",
            ("Installed names like it: " + ", ".join(near))
            if near
            else (
                f"Install it (ollama pull {name})"
                if provider == "ollama"
                else "Download it on that server, or remove it in Manage → Models"
            ),
        )


async def run_checks(api: Api, report: Report) -> None:
    print("Open Notebook")
    try:
        await api.get("/health")
    except Exception as e:
        report.line(
            FAIL,
            f"The API doesn't answer at {api.client.base_url}",
            f"{type(e).__name__}. Start it: scripts/run-local.sh start",
        )
        return
    report.line(OK, f"API answers at {api.client.base_url}")

    auth = await api.get("/api/auth/status")
    if auth.get("auth_enabled"):
        report.line(OK, "A password is required")
    else:
        report.line(FAIL, "No password is set", "Set OPEN_NOTEBOOK_PASSWORD in .env")
    try:
        await api.get("/api/notebooks")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 401:
            report.line(FAIL, "The password in .env is not accepted by the API")
            return
        raise

    if os.environ.get("ANTHROPIC_API_KEY"):
        report.line(
            WARN,
            "ANTHROPIC_API_KEY is set",
            "Claude Code (subscription) ignores it, but an API key takes priority\n"
            "over a Claude plan in other tools. Unset it unless you need it.",
        )

    print("\nClaude Code (subscription)")
    from open_notebook.ai.claude_code import check_login, list_models

    ok, message = await check_login()
    report.line(OK if ok else FAIL, message)

    creds = await api.get("/api/credentials")
    models = await api.get("/api/models")
    defaults = await api.get("/api/models/defaults")
    claude_creds = [c for c in creds if c["provider"] == CLAUDE_CODE]
    claude_models = [m for m in models if m["provider"] == CLAUDE_CODE]
    if not claude_creds:
        report.line(
            WARN,
            "No Claude Code configuration in Manage → Models",
            "Run this script with --configure, or add one in Manage → Models",
        )
    if ok and claude_models:
        offered = [m["name"] for m in await list_models()]
        for m in claude_models:
            if m["name"] not in offered:
                report.line(
                    FAIL,
                    f"Claude model '{m['name']}' is not offered by your plan",
                    "Offered: " + ", ".join(offered),
                )
        report.line(OK, f"{len(claude_models)} Claude models registered")

    print("\nDefault models")
    names = {m["id"]: f"{m['provider']}/{m['name']}" for m in models}
    slots = (
        ("default_chat_model", "Chat", True),
        ("default_transformation_model", "Transformations", False),
        ("default_tools_model", "Tools", False),
        ("large_context_model", "Large context", False),
        ("fallback_model", "Plan-limit fallback", False),
        ("default_embedding_model", "Embedding", False),
        ("default_text_to_speech_model", "Text to speech", False),
    )
    for slot, label, required in slots:
        value = defaults.get(slot)
        if value and value in names:
            report.line(OK, f"{label}: {names[value]}")
        elif value:
            report.line(FAIL, f"{label}: points at a model that no longer exists")
        elif required:
            report.line(FAIL, f"{label}: not set", "Run with --configure")
        elif slot == "default_embedding_model":
            report.line(
                INFO,
                "Embedding: not set. Search by meaning and Ask are off; keyword "
                "search, chat,\n   transformations and study outputs still work.",
            )
        elif slot in ("default_transformation_model", "default_tools_model"):
            report.line(INFO, f"{label}: not set (uses the chat model)")
        else:
            report.line(INFO, f"{label}: not set")

    chat = defaults.get("default_chat_model")
    if chat in names:
        try:
            result = await api.post(f"/api/models/{chat}/test")
        except httpx.HTTPStatusError as e:
            result = {"success": False, "message": e.response.text[:200]}
        report.line(
            OK if result.get("success") else FAIL,
            f"Chat model answers: {result.get('message', '')[:80]}"
            if result.get("success")
            else f"Chat model test failed: {result.get('message', '')}",
        )

    settings = await api.get("/api/settings")
    report.line(
        INFO,
        "Quoted citations: "
        + (
            "on"
            if settings.get("quoted_citations")
            else "off (Settings → Quoted citations)"
        ),
    )

    print("\nSlide export (PDF and PowerPoint)")
    from open_notebook.exceptions import ConfigurationError
    from open_notebook.study.slides import find_browser, find_marp

    try:
        report.line(OK, f"Marp CLI: {find_marp()}")
    except ConfigurationError as e:
        report.line(WARN, "Marp CLI not found; slide decks can't be exported", str(e))
    browser = find_browser()
    if browser:
        report.line(OK, f"Browser for rendering: {browser}")
    else:
        report.line(
            WARN,
            "No Chrome, Chromium, Brave or Edge found for slide export",
            "Install one, or set MARP_BROWSER_PATH to its executable",
        )

    local = [c for c in creds if c["provider"] in ("ollama", "openai_compatible")]
    if local:
        print("\nLocal model servers")
        for cred in local:
            await check_local_server(api, report, cred, models)


async def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--configure",
        action="store_true",
        help="set up Claude Code and fill empty defaults before checking",
    )
    args = parser.parse_args(argv)
    load_env()
    base = os.environ.get("OPEN_NOTEBOOK_API", "http://127.0.0.1:5055")
    api = Api(base, os.environ.get("OPEN_NOTEBOOK_PASSWORD", ""))
    report = Report()
    try:
        if args.configure:
            await configure(api, report)
        await run_checks(api, report)
    except httpx.HTTPError as e:
        report.line(FAIL, f"Request failed: {type(e).__name__}: {str(e)[:200]}")
    finally:
        await api.client.aclose()
    print()
    if report.failures:
        print(f"{report.failures} problem(s) found.")
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
