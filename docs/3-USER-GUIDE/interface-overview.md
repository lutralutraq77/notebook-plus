# Interface Overview - Finding Your Way Around

## The Sidebar

The workspace pages have a sidebar on the left with your content only. The button at the left of each page's header bar hides and shows it. The exception is a source's own page (opened with **Chat with Sources**), which shows only the source and its chat.

```
┌──────────────────────┐
│ ●●● Notebook+     ☰  │  ← main menu
│                      │
│   Notebooks          │
│   Sources            │
│   Podcasts           │
│ Quick access         │
│   MATH201 …          │  ← your notebooks
└──────────────────────┘
```

| Item | What it's for |
|------|---------------|
| **Notebooks** | Your notebooks: recently viewed, active and archived, in tile or list view |
| **Sources** | Your source library: every source, whichever notebooks it is in |
| **Podcasts** | Generated episodes and the episode/speaker profiles ([Creating Podcasts](creating-podcasts.md)) |
| **Quick access** | The notebooks you add, in the order you added them, one click away; the open one is highlighted. Add or remove one with **Add to Quick access** / **Remove from Quick access** in the notebook's **⋮** menu (on its page or in the Notebooks list). Nothing is added automatically, and the section is hidden while it is empty |

**The main menu (☰)** at the top of the sidebar holds the rest:

| Item | What it's for |
|------|---------------|
| **Style** | Follow the system, light or dark |
| **Models** | AI provider configurations and default models ([API Configuration](api-configuration.md)) |
| **Settings** | Content Processing, Embedding and Search, File Management |
| **Advanced** | System Info (version and update check) and Rebuild Embeddings |
| **Language** | The interface language |
| **Keyboard shortcuts** | Every shortcut, including **Ctrl+D** |
| **Sign out** | Ends the session |

**Elsewhere:**

| Page | How to open it |
|------|----------------|
| **Ask and Search** | Quick actions (**Ctrl+D** / **⌘D**): choose it, or type a question and pick *Search results for…* or *Ask about…*. Inside a notebook, the magnifier in its chat box (or **Ctrl+Shift+Enter** / **⌘+Shift+Enter**) finds passages in that notebook ([Search and Ask](search.md)) |
| **Transformations** | **Manage transformations** in a notebook's **Generate** dialog, or Quick actions ([Transformations](transformations.md)) |
| **Quick actions** | **Ctrl+D** / **⌘D**: jump to pages and notebooks, search or ask, create items, change theme |

---

## The Notebook Page

Opening a notebook shows its header and three columns.

```
┌────────────────────────────────────────────────────────────────────┐
│ Notebook name   (click to edit)            [Archive]   [Delete]    │
│ Description     (click to edit)                                    │
├──────────────────┬──────────────────┬──────────────────────────────┤
│ NOTES            │ SOURCES          │ CHAT WITH NOTEBOOK           │
│ [Context]        │ [Context] [Add   │ [Sessions]                   │
│ [Write Note]     │           Source]│                              │
│                  │                  │  messages, with numbered     │
│ ┌──────────────┐ │ ┌──────────────┐ │  references                  │
│ │ My notes     │ │ │ paper.pdf    │ │                              │
│ │ Human        │ │ │ File · 2     │ │  2 sources · 1 note          │
│ │            ◐ │ │ │ insights  ◐ ⋮│ │  ~12,400 tokens              │
│ └──────────────┘ │ └──────────────┘ │ [Model] [Ask anything...]    │
└──────────────────┴──────────────────┴──────────────────────────────┘
```

On desktop the Notes and Sources columns can be collapsed by clicking the coloured marker before their title. A collapsed column becomes a small button in a slim rail, with its icon and how many items it holds; click it to open the column again. When only one of the two is open, it sits next to the chat, and the collapsed one's button is on the far left. On small screens the columns become three tabs, **Notes**, **Sources** and **Chat**, with Chat selected first.

### Notes column

- **Write Note** creates a note.
- **Context** has **Include all in context** and **Exclude all from context**.
- Each **note card** shows the title, an **AI Generated** or **Human** badge and a context icon (on or off). Click a card to edit the note. See [Working with Notes](working-with-notes.md).

### Sources column

- **Add Source** opens a menu: **Add Source** (the wizard for new content) or **Add Existing Sources** (link sources from your library). See [Adding Sources](adding-sources.md).
- **Context** sets every source at once: **Include all (insights only)**, **Include all (full content)** or **Exclude all from context**.
- Each **source card** shows the title, the type (Add URL, Upload File or Enter Text), the processing status while it isn't finished, and the insight count (when there are any). The **context icon** cycles the source's [context level](../2-CORE-CONCEPTS/ai-context-rag.md#context-levels-in-notebook-chat) when you click it. The **⋮ menu** has **Remove from Notebook**, **Retry Processing** (failed sources), **Refresh content** (completed links) and **Delete Source**.
- To read a source or see its insights and details, open **Generate study material** (✨ at the top of the Notes column) and click **Details** next to the source.

### Chat column

Notebook chat with the sources and notes in context. **Sessions** opens your saved chat sessions, the model button picks a model for the session, and the panel shows how much content is in context. Send with **Ctrl+Enter** (**⌘+Enter** on Mac). The conversation follows new text while you are at its end; once you scroll up far enough that the last message's end is out of view, a round **↓** button (Jump to the latest message) appears at the bottom right and glides back to the end. See [Chat Effectively](chat-effectively.md).

---

## The Source View

In a notebook, click **Generate study material** (✨ at the top of the Notes column), then **Details** next to a source. **Back** returns to the choices you made. Three tabs show the source:

- **Content**: the extracted text and, for YouTube links, the embedded video.
- **Insights**: the insights generated by transformations. See [Transformations](transformations.md).
- **Details**: the link or uploaded file (with **Download**), topics, embedding status (with **Embed Content** if the source isn't embedded yet), created and updated dates, and the notebooks the source belongs to (**Manage Notebooks**).

**Chat with Sources** opens the source's own page, with the source on the left and a chat about it on the right. PDFs also have a **⋮ menu** with **Transcribe maths**.

The source's own page, which also opens from the **Sources** page, has the same tabs plus **Generate New Insight** (on Insights) and **Delete Source** (⋮ menu). Clicking a citation or a search result shows just the source's text, at the cited passage.

---

## Other Pages

- **Sources** (library): a table of all sources with type, insight count and embedding status. **New Source** adds a source without opening a notebook.
- **Notebooks**: **New Notebook**, a search box, **Recently Viewed**, and the **Active Notebooks** and **Archived Notebooks** lists.
- **Settings**: Content Processing (document and URL engines, OCR and other Docling options; see [Content Processing Engines](content-processing-engines.md)), Embedding and Search (**Default Embedding Option**: Ask, Always or Never), and File Management (**Auto Delete Files**: whether uploaded files are deleted after processing).
- **Advanced**: **System Info** shows your version and whether an update is available. **Rebuild Embeddings** re-embeds content after you change the embedding model (mode *Existing* or *All*); it runs in the background.

---

## Keyboard Shortcuts

| Shortcut | Where | Action |
|----------|-------|--------|
| **Ctrl+D** / **⌘D** | Anywhere | Open Quick actions (command palette) |
| **Ctrl+Enter** / **⌘+Enter** | Chat message box | Send |
| **Ctrl+Shift+Enter** / **⌘+Shift+Enter** | A notebook's chat box | Find passages in the notebook |
| **Enter** | Chat message box | New line |
| **Ctrl+Enter** / **⌘+Enter** | Ask question box | Ask |
| **Enter** | Search box | Search |
