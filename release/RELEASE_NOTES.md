Notebook+ is a fork of [Open Notebook](https://github.com/lfnovo/open-notebook) (MIT, by Luis Novo).

### Download

- **Windows:** `notebook-plus-…-windows-x64.zip`: unzip it and double-click `Notebook+.cmd`.
- **Linux:** `notebook-plus-…-linux-x64.tar.gz`: unpack it and run `./notebook-plus` (`./notebook-plus install-desktop` adds a desktop window).

The first start downloads Python and the app's packages (internet needed once) and creates your sign-in password, shown in the start window. Notebook+ opens at http://localhost:8502 and listens on your computer only. Each `.sha256` file holds its bundle's checksum.

### New in v1.1.0

- **Local embeddings:** search by meaning with no key or server (small models run on your CPU, offline after the first download), alongside any chat model, including Claude Code and Codex.
- **Readable PDF maths:** PDF pages are read by a language model into Markdown with LaTeX, so formulas come out whole. Scanned and handwritten PDFs (e.g. iPad lecture notes) are read too. On by default; Settings → Content Processing.
- **Faster and smoother:** notebooks open on the latest chat message at once, dialogs open and close quickly, and the API is many times faster.
- **Search from the chat box** (the magnifier next to Send), with found passages clearly highlighted in the source; **jump to the latest message**; citations show the words they quote.
- **Run your transformations** from Generate study material; **Quick access** notebooks pinned in the sidebar; a slim rail for collapsed Sources and Notes.

### What's in it

Study guides, FAQs, briefings, flashcards (Anki export), quizzes, mind maps and slide decks from your sources; quoted, checked citations; Claude through your Claude plan (Claude Code) and OpenAI models through your ChatGPT plan (Codex), for personal use under your plan's terms; a GNOME-style interface with note categories and keyboard navigation. See [CHANGELOG.md](https://github.com/lutralutraq77/notebook-plus/blob/main/CHANGELOG.md) for everything.
