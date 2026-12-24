# Notebook+

**Notebook+ is a fork of [Open Notebook](https://github.com/lfnovo/open-notebook)** by Luis Novo, the open-source, privacy-focused alternative to Google's NotebookLM. All credit for the original project goes to its authors; Notebook+ builds on it under the same [MIT licence](LICENSE).

Notebook+ runs on your own computer: your sources, notes and chats stay with you.

## What Notebook+ adds

- **Study outputs from your sources:** study guides, FAQs, briefing docs, flashcards (with Anki export), quizzes, mind maps (PNG export) and slide decks (PDF and PowerPoint export).
- **Quoted citations:** answers quote the passage they rely on; each quote is checked against the source and can be opened, highlighted, in place.
- **Models through your own plan, no API key:** Claude through your Claude plan ([Claude Code](docs/5-CONFIGURATION/claude-code.md)) and OpenAI's models through your ChatGPT plan ([Codex](docs/5-CONFIGURATION/codex.md)). Both are for your own personal use under your plan's terms. All of Open Notebook's API-key and local providers still work.
- **A GNOME-style interface:** one header bar per page, no duplicate buttons, notes grouped in categories, keyboard navigation, light and dark themes, phone layout and an installable web app.
- **Built-in local embeddings:** search by meaning on your own CPU, offline, with any chat model, including Claude Code and Codex, which can't embed ([Local embeddings](docs/5-CONFIGURATION/local-embeddings.md)).
- **Fast local start without Docker,** with Ask working even without an embedding model (keyword search).
- **Download-and-run bundles** for Windows and Linux.

## Download

Get the latest bundle from [Releases](https://github.com/lutralutraq77/notebook-plus/releases):

- **Windows:** unzip `notebook-plus-…-windows-x64.zip` and double-click `Notebook+.cmd`.
- **Linux:** unpack `notebook-plus-…-linux-x64.tar.gz` and run `./notebook-plus`. It opens in its own window (needs WebKitGTK 4.1); `./notebook-plus install-desktop` adds it to your app menu.

The first start downloads Python and the app's packages (internet needed once) and creates your sign-in password. On Windows, Notebook+ then opens at http://localhost:8502, listening on your computer only. On Linux it uses no network port at all, unless you run `./notebook-plus browser on` for your phone or a browser. See [release/README.txt](release/README.txt).

## Run from source

```bash
uv sync --extra claude-code
(cd frontend && npm ci)
scripts/run-local.sh init     # creates .env with a password and key
scripts/run-local.sh start
```

Details: [docs/1-INSTALLATION/from-source.md](docs/1-INSTALLATION/from-source.md). Docker setups from Open Notebook are in [docs/1-INSTALLATION](docs/1-INSTALLATION/index.md).

## Documentation

The [docs](docs/index.md) are Open Notebook's, updated for what Notebook+ adds; [CHANGELOG.md](CHANGELOG.md) lists every change. For Open Notebook itself, see [its repository](https://github.com/lfnovo/open-notebook) and [website](https://www.open-notebook.ai).

## Licence

MIT, as Open Notebook: see [LICENSE](LICENSE). Copyright (c) 2024 Luis Novo for Open Notebook; Notebook+ changes are released under the same licence.
