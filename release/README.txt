Notebook+
=========

Notebook+ is a fork of Open Notebook (https://github.com/lfnovo/open-notebook,
MIT licence, by Luis Novo): a private research and study notebook that runs on
your own computer. It adds study guides, flashcards (Anki export), quizzes,
mind maps, slides, quoted citations, a GNOME-style interface, and models
through your own Claude or ChatGPT plan.

Start
-----
Windows:  double-click "Notebook+.cmd". Keep its window open while you use
          Notebook+; closing it stops Notebook+.
Linux:    run ./notebook-plus. It opens in its own window; closing the window
          stops it. ./notebook-plus install-desktop adds it to your app menu.
          The window needs GTK 3 and WebKitGTK 4.1 for Python:
          Debian/Ubuntu: sudo apt install python3-gi gir1.2-webkit2-4.1
          Arch: sudo pacman -S python-gobject webkit2gtk-4.1

The first start downloads Python and the app's packages (a few hundred MB,
internet needed once) and creates your sign-in password, stored in app/.env.
The Linux window signs in by itself. `password` (see "Other commands") shows
it when you need it.

On Linux, if Claude Code is already installed in a standard place (such as
~/.local/bin), Notebook+ uses it instead of installing its own 400 MB copy.
To get its own copy anyway, delete app/.venv and start once with
NOTEBOOK_PLUS_BUNDLED_CLAUDE=1.

Your notebooks are stored in app/data: stop Notebook+ and back up that folder.

Network ports
-------------
Windows:  Notebook+ opens in your browser at http://localhost:8502. Everything
          listens on this computer only (127.0.0.1).
Linux:    Notebook+ opens no network port. To use it from your phone or a
          browser, run ./notebook-plus browser on. That opens one port, at
          http://localhost:8502, on this computer only; for a phone, see
          docs/5-CONFIGURATION/phone-access.md in the repository.
          ./notebook-plus browser off closes it again.

Upgrading on Linux from 1.2.0 or earlier
----------------------------------------
Stop the old version, copy its app/data and app/.env into the new app folder,
and start. If Notebook+ is in your app menu, run ./notebook-plus
install-desktop again. If you use your phone or a browser, run
./notebook-plus browser on.
The first start moves your notebooks to a new database format, which can take
several minutes for a large library. The old copy stays in
app/data/surreal/notebook-plus.db and isn't used any more; delete it when you
are happy with the new version. Going back to an older version shows that old
copy, without anything you added since. The window's theme and layout choices
start fresh once.

Models
------
In Manage > Models, add a provider. Without API keys you can use:
- Claude Code (subscription): your Claude plan, signed in with Claude Code
  (install Claude Code and run `claude`, then /login).
- Codex (ChatGPT subscription): your ChatGPT plan, signed in with the Codex CLI
  (npm install -g @openai/codex, then `codex login`).
Both are for your own personal use under your plan's terms. API-key providers
(OpenAI, Anthropic, Google, Mistral, ...) and local Ollama work too.

Other commands
--------------
notebook-plus start | stop | status | password      (Windows: Notebook+.cmd ...)
Ports can be changed with NOTEBOOK_PLUS_UI_PORT and, on Windows,
NOTEBOOK_PLUS_API_PORT and NOTEBOOK_PLUS_DB_PORT (environment or app/.env).
