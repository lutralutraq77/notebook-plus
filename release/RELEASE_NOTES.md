Notebook+ is a fork of [Open Notebook](https://github.com/lfnovo/open-notebook) (MIT, by Luis Novo).

### Download

- **Linux (64-bit Intel/AMD):** `notebook-plus-1.2.0-linux-x64.tar.gz`: unpack it and run `./notebook-plus` (`./notebook-plus install-desktop` adds a desktop window).
- **Windows:** this version is for Linux only. The latest Windows download is [v1.1.0](https://github.com/lutralutraq77/notebook-plus/releases/tag/v1.1.0).

The first start downloads Python and the app's packages (internet needed once) and creates your sign-in password, shown in the start window. Notebook+ opens at http://localhost:8502 and listens on your computer only. The `.sha256` file holds the bundle's checksum.

### Upgrading from v1.1.0

1. In the old folder, run `./notebook-plus stop`.
2. Unpack this version into a new folder, but don't start it yet.
3. Copy the folder `app/data` and the hidden file `app/.env` from the old folder into the new folder's `app`.
4. Start the new one with `./notebook-plus`. Your password stays the same.
5. If you use the desktop window, run `./notebook-plus install-desktop` again, because the app menu entry still points to the old folder.

Keep the old folder until you have checked your notebooks.

### New in v1.2.0

- **Quizzes track your mistakes:** say how sure you are with each answer, and **Recurring mistakes** (in the Notes ⋮ menu) shows the ones that keep coming back across a notebook's quizzes. Quizzes taken before this version aren't counted.
- **Download for Quiz.ai:** quizzes and flashcards save as a file that the Quiz.ai app imports.
- **Slides export to PDF and PowerPoint with nothing to install.** PowerPoint files now have text, tables and equations you can edit.
- **PDFs import many times faster:** a 98-page test paper takes about 2.5 seconds instead of 25. Two-column pages are read one column at a time. PDFs you already have keep their text; add one again to read it anew.
- **Smaller and lighter:** Notebook+ no longer needs Node.js, so the download is 47 MB instead of 118 MB and one process fewer runs. Local embeddings use about half the memory.
- **Faster search,** by meaning and by words, and smaller chat history on disk. The first start converts your existing chats.
- **Fixed:** an import could stall when its source was opened while it was still being processed.

### Changed settings

- Reverse proxies and other computers only need port 8502.
- `MARP_CLI` and `MARP_BROWSER_PATH` no longer do anything.

See [CHANGELOG.md](https://github.com/lutralutraq77/notebook-plus/blob/main/CHANGELOG.md) for everything.
