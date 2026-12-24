# ADR-024: Long documents are read in parts for quizzes, transformations and podcasts

- **Status**: Accepted
- **Date**: 2026-12

## Context

Study outputs refused sources over 170,000 tokens together. Transformations and podcasts sent the text whatever its length: a provider refused it, or Ollama silently dropped its start. The passages the chats send (ADR-022) don't help here, because a summary or a quiz is about the whole document and has no question to search with.

## Decision

**Send the text whole while it fits; otherwise the model takes notes on every part, and the output is written from the notes.** The code is in `open_notebook/graphs/part_notes.py`. What fits is decided as in ADR-022: three quarters of `num_ctx` for Ollama, 170,000 tokens otherwise, no limit when a Large Context Model is set (podcasts never use that model, so the limit stays). A model that refuses the whole text as too long gets notes too.

1. The longest source is replaced by notes first, then the next, until everything fits. Short sources stay whole.
2. A part is up to 30,000 tokens, or what a smaller Ollama window holds. Its notes are at most 3,000 tokens, with short quotes copied word for word. Three parts are read at a time, one with Ollama. When a model runs into its output limit, the part is halved and each half gets its own notes: small models tend to copy the text rather than keep to the length asked for.
3. Notes that are still too long together are shortened the same way, up to four rounds. A document that needs more than 100 parts is refused.
4. The user's own transformations get notes written for their instructions ("list every date"). Built-in study outputs and podcasts share general notes, so a quiz after a study guide doesn't read the book again.
5. Notes on a stored source are kept in `source_part_notes` (migration 34), under a hash of the part, model, instructions and length. They go when the source's text changes or the source is deleted.

Quoted citations are still checked against the source's full text, not the notes.

## Alternatives considered

- **Search for passages, as the chats do**: one call, but most of the document would be missing without a sign of it.
- **Write one output per part and merge them**: a quiz from each part repeats questions and misses links between parts, and each output kind would need its own merging.
- **Run study outputs as background jobs**: safer for very long waits, but it changes the dialog, the API and the job worker. The kept notes cover most of it: after a failure or a closed page, trying again continues from the parts already read.
- **Don't keep notes**: every retry and every further output would read the whole book again.

## Consequences

- A 500,000-token book takes about 17 extra model calls the first time, which costs plan usage or money. Later study outputs reuse the notes if the model and the length of the notes stay the same. The notes' length depends on the room the other selected sources leave.
- A Fallback Model whose window can't hold a prompt isn't used for it. The plan-limit error reaches the user, and trying again later continues from the kept notes.
- With a small Ollama window, a podcast's later segments can still outgrow it, because the transcript so far is part of the prompt. At least a third of the usable window is kept for the content.
- Outputs from notes know less detail than the text has. Notes can also contain mistakes; quotes are checked only when quoted citations are on.
- The browser no longer gives up on a study output after 10 minutes. A reverse proxy still can.
- For a server whose window the app doesn't know (OpenAI-compatible with a window under about 40,000 tokens), the parts themselves can be too long. The user then sees the "too long" error.
- Podcast content is put together from many items by the browser, so its notes aren't kept.
- Raise `_VERSION` in `part_notes.py` when `prompts/study/part_notes.jinja` changes, or old notes are reused.
