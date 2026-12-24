"""
Built-in local embeddings: small ONNX models run on the CPU through fastembed.

The model downloads once into ``data/embedding-models`` and then works offline.
It leaves memory after a few idle minutes and reloads in a fraction of a second.
Any language model can be paired with it, since embeddings are a separate
setting from chat (Claude Code and Codex cannot embed).

Switching models is a settings change: pick another model below, make it the
default embedding model, and rebuild embeddings. Each model reads a fixed
number of tokens, so ``max_chunk_tokens()`` tells the chunker how large chunks
may be for that model; rebuilding re-chunks every source to fit.
"""

import asyncio
import ctypes
import gc
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from esperanto.common_types import Model
from esperanto.providers.embedding.base import EmbeddingModel
from loguru import logger

from open_notebook.config import DATA_FOLDER
from open_notebook.exceptions import ConfigurationError

PROVIDER = "local"


@dataclass(frozen=True)
class LocalModelInfo:
    # Tokens the model reads per text (its own tokenizer); the rest is ignored.
    max_tokens: int
    dimensions: int
    download_mb: int
    description: str


# Models whose queries and passages are embedded the same way (no prefixes),
# so Notebook+ can use them without per-model instructions.
LOCAL_MODELS: Dict[str, LocalModelInfo] = {
    "sentence-transformers/all-MiniLM-L6-v2": LocalModelInfo(
        256, 384, 90, "Fast and light (default). English."
    ),
    "BAAI/bge-small-en-v1.5": LocalModelInfo(
        512, 384, 67, "Better search, about half the speed of MiniLM. English."
    ),
    "BAAI/bge-base-en-v1.5": LocalModelInfo(
        512, 768, 210, "Best search of these, slowest. English."
    ),
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2": LocalModelInfo(
        128, 384, 220, "50+ languages. Uses short chunks."
    ),
}
DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# Chunk sizes are counted with o200k tokens; these models count WordPiece
# tokens, which run up to ~1.35x as many for 99% of chunks (measured on prose
# and Markdown). Two tokens per text are taken by [CLS] and [SEP].
_TOKEN_RATIO = 1.35
_SPECIAL_TOKENS = 2
# Texts per ONNX run: keeps peak memory near 0.5 GB on a laptop CPU.
_BATCH_SIZE = 16

_DEFAULT_IDLE_SECONDS = 300.0

_loaded: Dict[str, Any] = {}
_load_lock = threading.Lock()
_unload_timer: Optional[threading.Timer] = None


def idle_seconds() -> float:
    """How long an unused model stays in memory; 0 keeps it loaded."""
    raw = os.getenv("OPEN_NOTEBOOK_EMBEDDING_IDLE_SECONDS", "").strip()
    try:
        return max(0.0, float(raw)) if raw else _DEFAULT_IDLE_SECONDS
    except ValueError:
        return _DEFAULT_IDLE_SECONDS


def unload_models() -> None:
    """Drop loaded models. A run in progress keeps its own reference."""
    with _load_lock:
        if not _loaded:
            return
        _loaded.clear()
    gc.collect()
    try:
        # glibc keeps freed memory for itself unless asked to return it.
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass  # not glibc (Windows, macOS, musl)
    logger.debug("Local embedding model unloaded after being idle")


def _restart_unload_timer() -> None:
    global _unload_timer
    with _load_lock:
        if _unload_timer is not None:
            _unload_timer.cancel()
            _unload_timer = None
        delay = idle_seconds()
        if delay and _loaded:
            _unload_timer = threading.Timer(delay, unload_models)
            _unload_timer.daemon = True
            _unload_timer.start()


def models_dir() -> Path:
    """Where downloaded models live (kept across restarts, unlike fastembed's /tmp default)."""
    configured = os.getenv("OPEN_NOTEBOOK_EMBEDDING_MODELS_DIR", "").strip()
    return Path(configured) if configured else Path(DATA_FOLDER) / "embedding-models"


def model_info(model_name: str) -> LocalModelInfo:
    info = LOCAL_MODELS.get(model_name)
    if info is None:
        choices = ", ".join(LOCAL_MODELS)
        raise ConfigurationError(
            f"'{model_name}' is not a built-in local embedding model. Choose one of: {choices}."
        )
    return info


def chunk_budget(model_name: str) -> int:
    """Largest chunk, in Notebook+ (o200k) tokens, that the model reads in full."""
    info = model_info(model_name)
    return int((info.max_tokens - _SPECIAL_TOKENS) / _TOKEN_RATIO)


def _load(model_name: str) -> Any:
    model_info(model_name)
    with _load_lock:
        if model_name in _loaded:
            return _loaded[model_name]
        try:
            from fastembed import TextEmbedding
        except ImportError as e:
            raise ConfigurationError(
                "Local embeddings need the fastembed package. Run `uv sync` in the Notebook+ folder."
            ) from e
        cache = models_dir()
        cache.mkdir(parents=True, exist_ok=True)
        # Without ONNX's memory arena, which holds on to its peak size: half the
        # memory (250 instead of 490 MB with MiniLM) at the same speed.
        options: Dict[str, Any] = {
            "cache_dir": str(cache),
            "enable_cpu_mem_arena": False,
        }
        try:
            # Already downloaded: load without touching the network.
            model = TextEmbedding(model_name, local_files_only=True, **options)
        except Exception:
            logger.info(
                f"Downloading local embedding model {model_name} "
                f"(~{LOCAL_MODELS[model_name].download_mb} MB, once) into {cache}"
            )
            model = TextEmbedding(model_name, **options)
        _loaded[model_name] = model
        return model


class LocalEmbeddingModel(EmbeddingModel):
    """Esperanto embedding model backed by a fastembed ONNX model on this machine."""

    def __post_init__(self) -> None:
        super().__post_init__()
        self.model_name = self.model_name or DEFAULT_MODEL
        model_info(self.model_name)

    @property
    def provider(self) -> str:
        return PROVIDER

    def max_chunk_tokens(self) -> int:
        return chunk_budget(self.get_model_name())

    def embed(self, texts: List[str], **kwargs: Any) -> List[List[float]]:
        if not texts:
            return []
        model = _load(self.get_model_name())
        try:
            return [
                [float(x) for x in vector]
                for vector in model.embed(list(texts), batch_size=_BATCH_SIZE)
            ]
        finally:
            _restart_unload_timer()

    async def aembed(self, texts: List[str], **kwargs: Any) -> List[List[float]]:
        # ONNX inference is CPU-bound; keep the event loop responsive.
        return await asyncio.to_thread(self.embed, texts)

    def _get_models(self) -> List[Model]:
        return [
            Model(
                id=name,
                owned_by=PROVIDER,
                context_window=info.max_tokens,
                type="embedding",
            )
            for name, info in LOCAL_MODELS.items()
        ]

    def _get_default_model(self) -> str:
        return DEFAULT_MODEL


def list_models() -> List[Dict[str, str]]:
    return [
        {
            "name": name,
            "description": f"{info.description} Reads {info.max_tokens} tokens, "
            f"{info.dimensions} dimensions, ~{info.download_mb} MB download.",
        }
        for name, info in LOCAL_MODELS.items()
    ]


async def check_ready(model_name: Optional[str] = None) -> Tuple[bool, str]:
    """Test Connection: load (downloading once if needed) and embed one word."""
    name = model_name or DEFAULT_MODEL
    try:
        vectors = await LocalEmbeddingModel(model_name=name).aembed(["test"])
    except Exception as e:
        return False, f"Local embeddings are not ready: {e}"
    return True, (
        f"Ready: {name} runs on this computer ({len(vectors[0])} dimensions). "
        f"Models are stored in {models_dir()}."
    )
