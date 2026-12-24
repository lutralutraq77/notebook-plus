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
Linux:    run ./notebook-plus in a terminal. Ctrl+C stops it.
          ./notebook-plus install-desktop adds a Notebook+ window to your app
          menu (needs GTK 3 and WebKitGTK 4.1 for Python).

The first start downloads Python and the app's packages (a few hundred MB,
internet needed once) and creates your sign-in password. It is shown in the
window each time Notebook+ starts, and stored in app/.env.

On Linux, if Claude Code is already installed in a standard place (such as
~/.local/bin), Notebook+ uses it instead of installing its own 400 MB copy.
To get its own copy anyway, delete app/.venv and start once with
NOTEBOOK_PLUS_BUNDLED_CLAUDE=1.

Notebook+ opens at http://localhost:8502. Everything listens on this computer
only (127.0.0.1). Your notebooks are stored in app/data: back up that folder.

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
Ports can be changed with NOTEBOOK_PLUS_UI_PORT, NOTEBOOK_PLUS_API_PORT and
NOTEBOOK_PLUS_DB_PORT (environment or app/.env).
