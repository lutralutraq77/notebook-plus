# Search and Ask - Finding What You Need

Search and Ask share one box on the **Ask and Search** page (open it from Quick actions, **Ctrl+D** / **⌘D**). Both work across your whole knowledge base, or only the notebooks you pick. Inside a notebook, its chat box finds passages in that notebook (see [Inside a notebook](#inside-a-notebook)).

- **Enter** (or **Search**) searches: a list of matching sources, insights and notes, at once and without a language model.
- **Ctrl+Enter** / **⌘+Enter** (or **Ask**) asks: a written answer with citations, shown above the search results for the same question.
- **Shift+Enter** adds a new line.

You can also start either from **Quick actions** (**Ctrl+D** / **⌘D**): type a query and choose *Search results for "..."* or *Ask about "..."*.

| | Search | Ask (beta) |
|---|---|---|
| **Gives you** | A list of matching sources, insights and notes | One written answer with citations, plus the search results |
| **Uses an AI model** | By meaning: the embedding model. Exact words: none | A language model for each stage, and the embedding model when one is set |
| **Best for** | Finding a passage, term or document | Questions whose answer is spread across sources |

How both work under the hood is explained in [AI Context & RAG](../2-CORE-CONCEPTS/ai-context-rag.md#search-text-vs-vector).

---

## Search

1. Open **Ask and Search**, type your query and press **Enter**.
2. Adjust if needed:
   - **By meaning** or **Exact words** (shown when an embedding model is set; without one, search always matches exact words).
   - **Notebooks**: pick notebooks to limit the search, or leave all unchecked to search everything.
   - **Options → Search In**: **Search Sources** and/or **Search Notes**.

Results show how many were found; click a result to open the source, note or insight. Where available, a result also lists its **Matches** (the matching passages); click a passage of a source to open the source scrolled to that passage, marked in yellow. A note matches as a whole, so its result shows the paragraph or item with the most of your search words; clicking it opens the note with that part marked in the preview.

### Exact words vs. by meaning

| | Exact words | By meaning |
|---|---|---|
| **Matches** | Exact words (with English stemming) | Meaning, by similarity |
| **Covers** | Source titles and content, insights, note titles and content | Source content, insights, note content (not titles) |
| **Needs** | Nothing | An Embedding Model, and only finds embedded content |
| **Use when** | You know the term, name or phrase | You know the idea but not the wording |

Without an Embedding Model, the page says that Ask and search match words, not meaning. The built-in [local embeddings](../5-CONFIGURATION/local-embeddings.md) add search by meaning with no key or server.

**Tips:**
- Exact words works best with distinctive words: names, acronyms, technical terms.
- By meaning works best with a descriptive phrase ("risks of relying on a single supplier") rather than one word.
- A source you can find by exact words but not by meaning probably isn't embedded. Open it and use **Embed Content**.

### Inside a notebook

A notebook's chat box also finds passages. Type what you are looking for and click the magnifier next to Send, or press **Ctrl+Shift+Enter** (**⌘+Shift+Enter** on a Mac).

- It searches that notebook's sources and notes: by meaning when an Embedding Model is set, otherwise by exact words.
- The results appear as a card at the end of the conversation. They are not saved to the chat, and **✕** puts them away. Your text stays in the box, so you can still send it as a question.
- Click a passage of a source to open the source scrolled to that passage, marked in yellow.

---

## Ask

1. Open **Ask and Search** and type your question.
2. Optionally limit it to some **Notebooks** (leave all unchecked for your whole knowledge base).
3. Press **Ctrl+Enter** / **⌘+Enter** or click **Ask**.

While it runs, you'll see the stages as they finish:

- **Strategy**: the model's reasoning and the **Search Terms** it chose (up to five searches).
- **Individual Answers**: one partial answer per search, based on the top matches.
- **Final Answer**: the combined answer, with links to the cited items.

The search results for your question appear below the answer. Click **Save to Notebooks** to keep the answer as a note (titled with your question) in one or more notebooks. A new search clears the answer.

### Requirements

- **A Chat Model** must be set. All three stages use the **Tools Model** by default, or the Chat Model when no Tools Model is set.
- **An Embedding Model** lets Ask find passages by meaning. Without one, Ask uses keyword search and the model picks the keywords; from each long document it reads the passages that match best, with rare words counting more than common ones.
- With an Embedding Model, Ask only sees **embedded** content (sources added with embedding enabled, notes and insights).

### Choosing models

Under **Options**, the page shows **Using Default Models** or **Using Custom Models**. Click **Advanced** to open **Advanced Model Selection** and choose a **Strategy Model**, **Answer Model** and **Final Answer Model**, then **Save Changes**. The strategy step needs a model that reliably returns structured output; if it fails with *The strategy model returned no search terms for this question...*, pick a different Strategy Model or rephrase.

### When to use Ask

- Use Ask when you don't know which sources contain the answer.
- Ask is single-turn. To follow up, open a notebook and use [Chat](chat-effectively.md) with the sources Ask cited.
- Answers come only from matched chunks, so they can miss context that is spread thinly across a document. For close reading, use Chat with *Full content*.

---

## Troubleshooting

| Problem | Try |
|---------|-----|
| No results by meaning, or in Ask | Check that an Embedding Model is set and the sources are embedded; rebuild from **Advanced → Rebuild Embeddings** if you changed the embedding model |
| Exact words misses a word | Try another form of the word or a synonym; stemming is English-only |
| Too many results | Limit to specific notebooks, or turn off **Search Sources** or **Search Notes** |
| Ask answer is empty or fails | Pick other models under **Advanced**; reasoning models with small output limits can return nothing |
