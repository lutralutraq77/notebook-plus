"""Pure helpers of scripts/setup_check.py (model-name matching)."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "setup_check", Path(__file__).parent.parent / "scripts" / "setup_check.py"
)
assert _spec and _spec.loader
setup_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(setup_check)


def test_ollama_latest_tag_is_implicit():
    assert (
        setup_check.missing_models(
            ["mxbai-embed-large"], ["mxbai-embed-large:latest"], "ollama"
        )
        == []
    )
    assert setup_check.missing_models(["qwen3:latest"], ["qwen3"], "ollama") == []


def test_ollama_other_tags_must_match_exactly():
    assert setup_check.missing_models(["qwen3:32b"], ["qwen3:30b"], "ollama") == [
        "qwen3:32b"
    ]
    assert setup_check.missing_models(["qwen3"], ["qwen3:32b"], "ollama") == ["qwen3"]


def test_openai_compatible_names_match_exactly():
    available = ["speaches-ai/Kokoro-82M-v1.0-ONNX"]
    assert setup_check.missing_models(available, available, "openai_compatible") == []
    assert setup_check.missing_models(
        ["speaches-ai/kokoro-82m-v1.0-onnx"], available, "openai_compatible"
    ) == ["speaches-ai/kokoro-82m-v1.0-onnx"]


def test_close_matches_suggest_the_same_family():
    assert setup_check.close_matches("qwen3:32b", ["qwen3:30b", "llama3"]) == [
        "qwen3:30b"
    ]


def test_pick_follows_preference_order():
    assert setup_check.pick(["opus", "sonnet"], ["haiku", "sonnet"]) == "sonnet"
    assert setup_check.pick(["opus"], ["haiku"]) is None
