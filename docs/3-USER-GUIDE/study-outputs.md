# Study Outputs - Guides, Flashcards and Quizzes

Turn the sources in a notebook into revision material. Each output is saved as a note in the notebook, so you can reopen it, retake it or export it later.

| Output | What you get | How it opens |
|---|---|---|
| **Study guide** | Key terms with definitions, 5 short-answer questions with model answers, 2 essay questions with what a strong answer covers | A document with clickable citations |
| **FAQ** | 10 likely student questions with answers, each citing its source | A document with clickable citations |
| **Briefing doc** | One page: main argument, key evidence, open questions | A document with clickable citations |
| **Flashcards** | 10 to 30 question and answer cards | A card viewer, with **Download for Anki** and **Download for Quiz.ai** |
| **Quiz** | 10 multiple-choice questions with an explanation for each answer | An interactive quiz with a score at the end, and **Download for Quiz.ai** |
| **Mind map** | The topic, its main ideas and their details as a nested outline | An interactive mind map, with SVG and PNG downloads |
| **Slides** | About 10 slides, at most 5 bullets each, with speaker notes | A slide preview, with PDF and PowerPoint downloads |

---

## Generate one

1. Open a notebook and click **Generate** at the top of the Notes column.
2. Choose what to make.
3. Choose the sources to use. All processed sources are selected at first; untick the ones you don't want. **Details** next to a source shows its text, insights and details; **Back** returns to your choices.
4. Click **Generate**. It usually takes 10 to 60 seconds. The new note opens when it's ready.

The sources are sent whole, not as search results, so the output covers everything in them. Sources that are too long to send whole are read in parts ([Long documents](#long-documents)).

Outputs use the **Transformation Model** from Manage → Models (or the chat model if that isn't set). With [Claude through your Claude plan](../5-CONFIGURATION/claude-code.md), Sonnet is a good choice.

### Long documents

Sources are sent whole up to about 170,000 tokens together (a book of roughly 125,000 words). With an Ollama model the limit is three quarters of its [context window](../5-CONFIGURATION/ollama.md#context-window-num_ctx). With a **Large Context Model** set, everything goes to that model.

Above the limit, the model reads the longest source in parts and takes notes on each, and the output is written from the notes. Shorter sources are still sent whole where possible.

- **It takes longer.** Each part of about 30,000 tokens is one extra call to the model, three at a time (one at a time with Ollama). A 400,000-word book is about 18 calls. Keep the page open until the note appears.
- **The notes are kept with the source**, so the next output is usually quicker, and trying again after an error continues where it stopped. They are made again when the source's text or the model changes.
- **Fine detail can be missing**, because the output is written from notes. For a quiz on one chapter, add that chapter as its own source.

[Transformations](transformations.md) and [podcasts](creating-podcasts.md) read long documents the same way. Podcasts don't use the Large Context Model, and their notes aren't kept.

## Flashcards

Click a card, or press **Space**, to flip it. **←** and **→** move between cards; **Shuffle** mixes the order. **Source** opens the source the card came from.

**Download for Anki** saves a `.txt` file that Anki imports without changes:

1. In Anki, **File → Import** and pick the file.
2. Anki reads the settings from the file: Tab as separator, HTML on, note type **Basic**, and a deck named after the note. Click **Import**.

The optional explanation goes on the back under the answer, in smaller text. Maths written as `$...$` becomes `\(...\)`, which Anki renders with its built-in MathJax.

## Quizzes

Pick an answer, then say how sure you are: **Guessing**, **Fairly sure** or **Certain**. Only then do you see whether it's right, why, and which source it comes from. After the last question you get your score, the questions you missed with the correct answers, and the ones you got right by guessing. **Retake quiz** starts again; your last scores are kept on the note.

### Recurring mistakes

Every answer is saved as you give it, so a quiz you leave halfway counts too. In the Notes column, open the ⋮ menu and choose **Recurring mistakes** (also offered with your score) to see the mistakes from all quizzes in the notebook:

- **Keep coming back**: made 2 times or more, the most repeated first. Among equals, the ones you made while certain come first.
- **Made once**.
- **Behind you**: since the last time, you got the questions that test it right in 2 quiz runs. Guesses don't count, and making the mistake again brings it back.

Open a mistake to see the latest questions you missed because of it, your answer, the right one, and a link to the quiz.

Mistakes have names, such as "You mix up mitosis and meiosis", when the quiz provides them. Where it doesn't, as in quizzes made before this was added, the list shows the question you missed instead, and counts it again each time you miss it. Answers given before confidence ratings were added were not saved, so counting starts with your next quiz.

The last 20 runs of each quiz are kept, on the quiz note itself: deleting the quiz removes its mistakes from the list.

## Quiz.ai

Quiz.ai is an Android app that drills quiz files and keeps track of the mistakes that come back. **Download for Quiz.ai**, on every quiz and flashcard note, saves the set as a `.json` file it can import:

1. Download the file on your phone, or copy it there. [Phone access](../5-CONFIGURATION/phone-access.md) shows how to open Open Notebook on your phone.
2. In Quiz.ai, tap **+**, **Import Quiz…**, **Choose File…** and pick the file.

What the file contains:

- **Topic**: the notebook's name, so everything from one notebook collects in one topic.
- **Questions**: quiz questions stay multiple choice; flashcards become questions you answer by typing.
- **Concepts and mistakes** (quizzes only): what each question tests, and the mistake behind each wrong option, such as "You mix up mitosis and meiosis". New quizzes reuse the mistakes of the notebook's earlier quizzes, so repeats can be counted. Quizzes made before this was added still download, without mistakes; generate a new one to get them. A weaker model may leave some out.
- **Sources**: the source's title. With [quoted citations](citations.md#quoted-verified-citations) on when the set was generated, also each quote that was found in the source.

Quiz.ai shows plain text, so bold, links and other formatting are removed. Formulas stay as LaTeX, such as `$x^2$`; a line under the button tells you when a set has any.

Nothing comes back from Quiz.ai: your answers there don't change the scores on the note.

## Mind maps

The model writes a Markdown outline (topic, main ideas, details) and the app draws it with [Markmap](https://markmap.js.org/). Click a circle to open or close a branch, drag to move, and scroll to zoom. **Expand all**, **Collapse** (main ideas only) and **Fit** reset the view. **SVG** and **PNG** download the map as it is laid out on screen.

The outline is the note's content, so **Edit** changes the map: edit the text and the map is redrawn.

## Slides

The model writes a [Marp](https://marp.app/) slide deck: about 10 slides, a title and at most 5 bullet points each, with speaker notes. Use **Next** and **Previous** (or the arrow keys) to step through the preview; the notes for each slide show underneath, with their citations.

Both exports work without installing anything:

- **PDF** opens your browser's print window with one slide per page; choose **Save as PDF** there. It looks like the preview, and its text can be selected. The Linux desktop window saves the PDF to your downloads folder directly.
- **PowerPoint** downloads a file with real titles, bullets, tables and equations you can edit, plus the speaker notes. The layout is close to the preview, not identical. Pictures are replaced by their description. LibreOffice, and other programs that don't read PowerPoint's equations, show formulas as a line of text such as 1/(1 − x).

The deck is the note's content, so **Edit** changes the slides: slides are separated by a line with only `---`, and speaker notes are HTML comments (`<!-- ... -->`).

## Your own transformations

The **Generate** dialog also lists every transformation you made, under **Your transformations**. Choosing one runs it over the selected sources together and saves the result as a note in the **Transformations** group of the Notes column, titled with the transformation's title and the first source. It is free-form Markdown with clickable citations, like a briefing doc. The transformation's own model is used if it has one. **Manage transformations** opens the **Transformations** page to create or edit them; new ones appear in the dialog the next time it opens.

## Change what gets generated

Each output is also a transformation on the **Transformations** page (Study Guide, FAQ, Briefing Doc, Flashcards, Quiz, Mind Map, Slides; open it with **Manage transformations** in the **Generate** dialog). Edit its prompt to change the instructions, for example "Write 20 flashcards and include one worked example per theorem", or pick a different model for it. They never run on new sources automatically.

The output format itself can't be changed there: flashcards and quizzes must come back as JSON the app can read, mind maps as an outline and slides as a Marp deck with at most 5 bullets per slide and speaker notes. If a model's reply isn't in the right format, Open Notebook sends it back once with the reason; if the second reply is still wrong, you get an error instead of a broken note. Try again, or pick a stronger model.

You can also run these transformations on a single source from the source's page, like any other transformation. The result is saved as an insight in readable form.

## Related

- [Transformations](transformations.md)
- [Working with Notes](working-with-notes.md)
- [Citations](citations.md)
