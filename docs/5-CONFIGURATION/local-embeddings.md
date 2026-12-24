# Local embeddings (built-in)

The **Local (built-in)** provider computes embeddings on your own computer with a small model on the CPU ([fastembed](https://github.com/qdrant/fastembed) and ONNX Runtime, no PyTorch). It needs no API key or extra server, and works offline once the model is downloaded.

Embeddings are separate from chat, so you can pair it with any language model: [Claude Code](claude-code.md), [Codex](codex.md), an API key provider or a local one. With an embedding model set, the search page and Ask search by meaning instead of by keyword.

It provides **embedding models only**.

## 1. Add it in Models

1. In **Manage → Models**, add a **Local (built-in)** configuration (no key or URL).
2. Press **Test Connection**. The first time, it downloads the default model (about 90 MB) into `data/embedding-models`, then embeds one word to check it.
3. Discover the models and add the one you want (see below), then choose it as the **default embedding model**.
4. If you already have sources, confirm **rebuild** in the dialog that follows, or rebuild later from the **Advanced** page.

## Models

| Model | Reads per chunk | Dimensions | Download | Notes |
|---|---|---|---|---|
| `sentence-transformers/all-MiniLM-L6-v2` | 256 tokens | 384 | ~90 MB | Default. Fastest and lightest. English |
| `BAAI/bge-small-en-v1.5` | 512 tokens | 384 | ~67 MB | Better search, about half the speed. English |
| `BAAI/bge-base-en-v1.5` | 512 tokens | 768 | ~210 MB | Best search of these, slowest. English |
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | 128 tokens | 384 | ~220 MB | 50+ languages, short chunks |

On a 4-core laptop CPU (Intel i5-8365U), embedding a 250-page book took about 1 minute with MiniLM and about 2 minutes with bge-small. Searches took a few milliseconds with either. Embedding happens once per source, in the background.

**Chunks follow the model.** A model ignores text beyond what it reads per chunk, so Notebook+ makes chunks small enough for the default embedding model: about 190 tokens for MiniLM, the usual 400 for the bge models, and about 90 for the multilingual model. `OPEN_NOTEBOOK_CHUNK_SIZE` stays the upper limit.

## Switching models

1. Add the new model (Discover models in the Local configuration).
2. Make it the default embedding model.
3. Confirm **rebuild**: every source is re-chunked for the new model and re-embedded. Wait for the rebuild to finish before switching again.

Vectors from different models can't be compared, so search results are unreliable until the rebuild finishes. Downloaded models stay in `data/embedding-models`, so switching back needs no new download.

## Offline use

A downloaded model loads from disk without touching the network. A model that isn't downloaded yet needs the internet once; **Test Connection** or the first embedding downloads it.

| Variable | Meaning |
|---|---|
| `OPEN_NOTEBOOK_EMBEDDING_MODELS_DIR` | Where models are stored (default `data/embedding-models`) |
| `OPEN_NOTEBOOK_EMBEDDING_IDLE_SECONDS` | Seconds an unused model stays in memory (default `300`; `0` keeps it loaded) |
