# Study Outputs - Guides, Flashcards and Quizzes

Turn the sources in a notebook into revision material. Each output is saved as a note in the notebook, so you can reopen it, retake it or export it later.

| Output | What you get | How it opens |
|---|---|---|
| **Study guide** | Key terms with definitions, 5 short-answer questions with model answers, 2 essay questions with what a strong answer covers | A document with clickable citations |
| **FAQ** | 10 likely student questions with answers, each citing its source | A document with clickable citations |
| **Briefing doc** | One page: main argument, key evidence, open questions | A document with clickable citations |
| **Flashcards** | 10 to 30 question and answer cards | A card viewer, with **Download for Anki** |
| **Quiz** | 10 multiple-choice questions with an explanation for each answer | An interactive quiz with a score at the end |

---

## Generate one

1. Open a notebook and click **Generate** at the top of the Notes column.
2. Choose what to make.
3. Choose the sources to use. All processed sources are selected at first; untick the ones you don't want.
4. Click **Generate**. It usually takes 10 to 60 seconds. The new note opens when it's ready.

The sources are sent whole, not as search results, so the output covers everything in them. If the selected sources are too long together (about 170,000 tokens), you're asked to select fewer.

Outputs use the **Transformation Model** from Manage → Models (or the chat model if that isn't set). With [Claude through your Claude plan](../5-CONFIGURATION/claude-code.md), Sonnet is a good choice.

## Flashcards

Click a card, or press **Space**, to flip it. **←** and **→** move between cards; **Shuffle** mixes the order. **Source** opens the source the card came from.

**Download for Anki** saves a `.txt` file that Anki imports without changes:

1. In Anki, **File → Import** and pick the file.
2. Anki reads the settings from the file: Tab as separator, HTML on, note type **Basic**, and a deck named after the note. Click **Import**.

The optional explanation goes on the back under the answer, in smaller text. Maths written as `$...$` becomes `\(...\)`, which Anki renders with its built-in MathJax.

## Quizzes

Pick an answer to see whether it's right, why, and which source it comes from. After the last question you get your score and the questions you missed, with the correct answers. **Retake quiz** starts again; your last scores are kept on the note.

## Change what gets generated

Each output is also a transformation on the **Transformations** page (Study Guide, FAQ, Briefing Doc, Flashcards, Quiz). Edit its prompt to change the instructions, for example "Write 20 flashcards and include one worked example per theorem", or pick a different model for it. They never run on new sources automatically.

The output format itself can't be changed there: flashcards and quizzes must come back as JSON the app can read. If a model's reply isn't in the right format, Open Notebook sends it back once with the reason; if the second reply is still wrong, you get an error instead of a broken note. Try again, or pick a stronger model.

You can also run these transformations on a single source from the source's page, like any other transformation. The result is saved as an insight in readable form.

## Related

- [Transformations](transformations.md)
- [Working with Notes](working-with-notes.md)
- [Citations](citations.md)
