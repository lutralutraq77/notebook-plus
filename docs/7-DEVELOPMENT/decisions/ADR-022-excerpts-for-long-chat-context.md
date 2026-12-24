# ADR-022: Chats read matching passages when the text is too long to send whole

- **Status**: Accepted
- **Date**: 2026-12

## Context

Both chats sent the selected text to the model as it is, with or without an embedding model. Source chat cut a source off after about 50,000 tokens, so questions about the rest had no answer. Notebook chat had no limit: the provider refused a prompt that was too long, and Ollama silently dropped its start, which is where the sources are.

Installs without an embedding model are common (Claude and Codex plans have none), so the fix can't depend on one.

## Decision

**Send the text whole while it fits; otherwise send the passages that match the question, found by word search.** The code is in `open_notebook/graphs/long_documents.py` and `open_notebook/utils/excerpts.py`.

1. The chat model turns the question and the recent conversation into up to eight searches, or marks the question as an overview ("summarize this"). If that call fails, the question's own words are searched.
2. The texts are split with the embedding chunker and ranked with SQLite's FTS5 (BM25 with English word stems) in memory, for that one question. The rankings of all searches are merged by reciprocal rank.
3. Up to 30,000 tokens of passages go to the model in document order, each with its position, plus a notice that it isn't seeing the full text. An overview gets the insights and passages spread evenly over the text.

What counts as fitting:

| Case | Whole up to |
|---|---|
| Either chat with Ollama (the only provider whose window the app knows, `num_ctx`) | three quarters of the window |
| Source chat | 50,000 tokens, as before |
| Notebook chat | 170,000 tokens, the limit study outputs use; no limit when a Large Context Model is set |

A model that still refuses the prompt as too long gets 30,000 tokens of excerpts, then 4,000, before the error reaches the user.

Ask's keyword passages (ADR-015) use the same ranking.

## Alternatives considered

- **Require or bundle an embedding model**: chat would need every source embedded first, and long documents take minutes on a CPU. On the test below, MiniLM found fewer answers than word search.
- **Always search, also for text that fits**: worse answers for questions that need the whole text.
- **Index passages in SurrealDB**: a migration and re-indexing for a search that takes about a second in memory on a 330,000-token text.
- **Read the whole document in parts for every question**: complete, but many model calls per question. It suits one-off outputs such as summaries and quizzes ([ADR-023](ADR-023-notes-on-parts-of-long-documents.md)).
- **Give the model a search tool**: the Claude Code and Codex providers run without tools.

## Consequences

- On a 254,000-word text and 500 questions (SQuAD), the passage with the answer was in the top three for 93% of questions, against 86% for the previous ranking and 88% for MiniLM embeddings. SQuAD questions reuse the text's wording, which favours word search; paraphrased questions depend on the model's choice of searches.
- Questions over long text cost one extra short model call.
- An answer over excerpts can miss something. The notice tells the model to say so rather than conclude that the text doesn't contain it.
- Word stems are English only. Other languages match exact words; scripts written without spaces between words (Chinese, Japanese, Thai) and Korean match by pairs of characters.
- New providers' "too long" messages must be added to `error_classifier.py`, or the retry with excerpts doesn't happen.
