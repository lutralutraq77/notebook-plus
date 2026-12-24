"""Local (built-in) embeddings: provider wiring, model loading, and chunk sizes that follow the model."""

from unittest.mock import AsyncMock, patch

import numpy as np
import pytest

from open_notebook.ai import local_embedding
from open_notebook.ai.local_embedding import (
    DEFAULT_MODEL,
    LOCAL_MODELS,
    LocalEmbeddingModel,
    chunk_budget,
)
from open_notebook.exceptions import ConfigurationError
from open_notebook.utils.chunking import CHUNK_SIZE, ContentType, chunk_text
from open_notebook.utils.embedding import embedding_chunk_size
from open_notebook.utils.token_utils import token_count


class FakeTextEmbedding:
    """Stands in for fastembed.TextEmbedding; records how it was created."""

    created: list = []
    missing = False

    def __init__(
        self,
        model_name,
        cache_dir=None,
        local_files_only=False,
        enable_cpu_mem_arena=True,
    ):
        assert not enable_cpu_mem_arena  # the arena doubles the memory used
        FakeTextEmbedding.created.append((model_name, cache_dir, local_files_only))
        if local_files_only and FakeTextEmbedding.missing:
            raise ValueError("not downloaded")
        self.model_name = model_name

    def embed(self, texts, batch_size=256):
        for i, _ in enumerate(texts):
            yield np.full(3, i, dtype=np.float32)


@pytest.fixture
def fake_fastembed(monkeypatch, tmp_path):
    import fastembed

    FakeTextEmbedding.created = []
    FakeTextEmbedding.missing = False
    monkeypatch.setattr(fastembed, "TextEmbedding", FakeTextEmbedding)
    monkeypatch.setattr(local_embedding, "_loaded", {})
    monkeypatch.setenv("OPEN_NOTEBOOK_EMBEDDING_MODELS_DIR", str(tmp_path / "models"))
    yield FakeTextEmbedding
    if local_embedding._unload_timer:
        local_embedding._unload_timer.cancel()


def test_an_idle_model_leaves_memory_and_loads_again(fake_fastembed, monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_EMBEDDING_IDLE_SECONDS", "0.05")
    model = LocalEmbeddingModel(model_name="BAAI/bge-small-en-v1.5")
    model.embed(["a"])
    assert local_embedding._loaded
    timer = local_embedding._unload_timer
    assert timer is not None
    timer.join(5)
    assert not local_embedding._loaded
    assert model.embed(["a"]) == [[0.0, 0.0, 0.0]]
    assert len(fake_fastembed.created) == 2


def test_idle_seconds_zero_keeps_the_model(fake_fastembed, monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_EMBEDDING_IDLE_SECONDS", "0")
    LocalEmbeddingModel(model_name="BAAI/bge-small-en-v1.5").embed(["a"])
    assert local_embedding._loaded and local_embedding._unload_timer is None


def test_registry_declares_an_embedding_only_provider():
    from open_notebook.ai.provider_registry import PROVIDERS

    spec = PROVIDERS["local"]
    assert spec.modalities == ("embedding",)
    assert not spec.required_env and not spec.required_any_env


def test_each_model_gets_chunks_it_reads_in_full():
    # 256-token models get about half the default chunk; 512-token models keep it.
    assert chunk_budget("sentence-transformers/all-MiniLM-L6-v2") == 188
    assert chunk_budget("BAAI/bge-small-en-v1.5") == 377
    assert (
        chunk_budget("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
        == 93
    )
    assert DEFAULT_MODEL in LOCAL_MODELS


def test_unknown_model_is_a_configuration_error():
    with pytest.raises(ConfigurationError, match="Choose one of"):
        LocalEmbeddingModel(model_name="intfloat/e5-large")


@pytest.mark.asyncio
async def test_embeds_with_fastembed_and_loads_each_model_once(
    fake_fastembed, tmp_path
):
    model = LocalEmbeddingModel(model_name="BAAI/bge-small-en-v1.5")
    assert model.provider == "local"
    assert await model.aembed(["a", "b"]) == [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]]
    assert model.embed([]) == []
    await LocalEmbeddingModel(model_name="BAAI/bge-small-en-v1.5").aembed(["c"])
    # Loaded once, from the persistent models folder, without the network first.
    assert fake_fastembed.created == [
        ("BAAI/bge-small-en-v1.5", str(tmp_path / "models"), True)
    ]


def test_downloads_only_when_the_model_is_missing(fake_fastembed, tmp_path):
    fake_fastembed.missing = True
    LocalEmbeddingModel().embed(["x"])
    assert fake_fastembed.created == [
        (DEFAULT_MODEL, str(tmp_path / "models"), True),
        (DEFAULT_MODEL, str(tmp_path / "models"), False),
    ]


def test_models_are_kept_in_the_data_folder(monkeypatch):
    monkeypatch.delenv("OPEN_NOTEBOOK_EMBEDDING_MODELS_DIR", raising=False)
    assert str(local_embedding.models_dir()).endswith("data/embedding-models")


@pytest.mark.asyncio
async def test_test_connection_reports_ready(fake_fastembed):
    ok, message = await local_embedding.check_ready()
    assert ok and "Ready" in message and DEFAULT_MODEL in message


@pytest.mark.asyncio
async def test_chunk_size_follows_the_embedding_model():
    assert await embedding_chunk_size(LocalEmbeddingModel()) == 188
    assert await embedding_chunk_size(
        LocalEmbeddingModel(model_name="BAAI/bge-base-en-v1.5")
    ) == min(CHUNK_SIZE, 377)

    class RemoteModel:  # cloud providers declare no limit: keep CHUNK_SIZE
        pass

    assert await embedding_chunk_size(RemoteModel()) == CHUNK_SIZE


def test_chunk_text_honours_a_smaller_chunk_size():
    text = " ".join(
        f"Sentence number {i} talks about limits and continuity." for i in range(300)
    )
    small = chunk_text(text, ContentType.PLAIN, chunk_size=188)
    default = chunk_text(text, ContentType.PLAIN)
    assert all(token_count(c) <= 188 for c in small)
    assert len(small) > len(default)
    assert all(token_count(c) <= CHUNK_SIZE for c in default)


@pytest.mark.asyncio
async def test_model_manager_returns_local_model_and_rejects_other_types():
    from open_notebook.ai.models import Model, ModelManager

    record = Model(
        id="model:loc", name=DEFAULT_MODEL, provider="local", type="embedding"
    )
    with patch.object(Model, "get", AsyncMock(return_value=record)):
        model = await ModelManager().get_model("model:loc")
    assert (
        isinstance(model, LocalEmbeddingModel)
        and model.get_model_name() == DEFAULT_MODEL
    )

    record = Model(
        id="model:loc", name=DEFAULT_MODEL, provider="local", type="language"
    )
    with patch.object(Model, "get", AsyncMock(return_value=record)):
        with pytest.raises(ConfigurationError, match="only provides embedding models"):
            await ModelManager().get_model("model:loc")


@pytest.mark.asyncio
async def test_discovery_lists_the_built_in_models():
    from api.credentials_service import discover_with_config
    from open_notebook.ai.model_discovery import discover_local_models

    found = await discover_local_models()
    assert {m.name for m in found} == set(LOCAL_MODELS)
    assert {m.model_type for m in found} == {"embedding"}
    listed = await discover_with_config("local", {})
    assert {m["model_type"] for m in listed} == {"embedding"} and len(listed) == len(
        LOCAL_MODELS
    )
