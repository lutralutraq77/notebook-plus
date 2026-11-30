# OpenAI models through your ChatGPT plan (Codex)

The **Codex (ChatGPT subscription)** provider runs OpenAI's models through the [Codex CLI](https://developers.openai.com/codex/cli), signed in with your own ChatGPT plan instead of an API key. Usage counts against your plan's Codex limits, the same as using Codex yourself.

It is meant for **your own instance**, like [Claude Code](claude-code.md).

It provides **language models only**: chat, Ask, transformations and study outputs. A ChatGPT plan doesn't include OpenAI's embedding, speech-to-text or text-to-speech services; those need an [OpenAI API key](ai-providers.md) (billed separately) or a local provider such as [Ollama](ollama.md) and [Speaches](local-tts.md).

## 1. Install and sign in

On the machine that runs the API:

```bash
npm install -g @openai/codex
codex login        # choose "Sign in with ChatGPT"
```

If calls fail with an expired sign-in, run `codex logout` and then `codex login` again. Open Notebook blanks `OPENAI_API_KEY` and `CODEX_API_KEY` for its Codex calls, so the plan sign-in is always used. If `codex` isn't on the API's `PATH`, set `OPEN_NOTEBOOK_CODEX_BIN` to its full path.

## 2. Add it in Models

In **Manage → Models**, add a **Codex (ChatGPT subscription)** configuration (no key or URL), then **Test Connection**: it checks the sign-in with a one-word reply. Discover the models your plan offers and assign them like any other language model.

When the plan's usage limit is reached, the error says so; set a **Fallback Model** (for example a Claude Code model) to keep working meanwhile.

## How it runs

Each call is one `codex exec` turn with Open Notebook's prompt replacing Codex's own agent instructions. Your Codex config, rules and `AGENTS.md` files are ignored. The shell and other tools, web search, analytics and update checks are off, the sandbox is read-only, nothing is saved to Codex's session history, and Codex runs in an empty directory outside the checkout. Replies arrive whole rather than word by word.

| Variable | Meaning |
|---|---|
| `OPEN_NOTEBOOK_CODEX_BIN` | Path to `codex` if it isn't on `PATH` |
| `OPEN_NOTEBOOK_CODEX_REASONING_EFFORT` | `low`, `medium`, `high`… (default: the model's own) |
| `ESPERANTO_LLM_TIMEOUT` | Seconds before a call gives up (default 180) |
