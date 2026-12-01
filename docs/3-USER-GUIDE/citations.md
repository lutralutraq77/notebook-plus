# Citations - Verify AI Answers

Chat and Ask answers include references to the items they are based on, so you can check a claim against your own material.

---

## What a Citation Points To

The model is told to cite items by their record ID, such as `source:abc123`, `note:def456` or `insight:ghi789`. A citation always points to a **whole item**:

- a **source** (its full extracted text),
- a **note**, or
- an **insight** (a transformation's output for a source).

Citations don't carry page numbers or sections. With [quoted citations](#quoted-verified-citations) on, they carry a checked quote and open at the passage; otherwise open the item and look for the claim (your browser's find-in-page helps).

## Where You See Them

- **Notebook chat and source chat**: inline numbers like **[1]**, with a **References** list at the end of the answer that names each source or note. Click a number or a reference to open the item in a dialog.
- **Ask**: inline links in the answer; click one to open the item.

If a cited item was deleted after the answer was written, the dialog says *This content no longer exists*.

Transformations don't produce citations; an insight is the transformation's output for one known source.

---

## Quoted, Verified Citations

Turn on **Settings → Embedding and Search → Quoted citations** to make citations carry evidence. Answers in notebook chat, source chat and Ask, and the study outputs (study guide, FAQ, briefing, flashcards, quiz, and the speaker notes of slides), then back each citation with a short exact quote from the cited item, and Open Notebook checks every quote against that item's stored text before showing the answer:

- **Verified** citations look as usual. Hover over one to see the quote. Click it to open the source with the passage highlighted and scrolled into view.
- **A quote the sentence relies on is shown in the text.** When a citation follows a colon or a lead-in word ("the notes say:", "…converges if", "warn against"), or is all there is in a list item, its quote appears in quotation marks before the number, so the sentence still reads. Models are also told to state each claim in their own words before citing it.
- **Unverified** citations are underlined with dots and marked with ⚠. The quote wasn't found in the cited text, or no quote was given. Hover to see what the model quoted; clicking opens the item without a highlight.

The check ignores case, spacing and quote and dash styles, then punctuation if needed, and finally skips the stray one- and two-character lines that PDF text extraction leaves when it puts subscripts on their own line. It doesn't accept paraphrases. Passages are found in the source's extracted text, the same text the model read: the source viewer has no page images or page numbers, so it highlights the passage in that text rather than in the original PDF. Maths can render differently from the extracted text, so a quote made of formulas may be verified but not highlighted; the passage is then shown above the text. For maths-heavy PDFs, [transcribing them with a model](content-processing-engines.md#transcribing-pdf-maths-with-a-model) gives the source proper LaTeX, so quotes read as formulas rather than broken lines.

Quotes make answers somewhat longer. A verified quote is evidence that the passage exists, not that the claim follows from it: read the passage.

## Checking a Claim

1. Click the citation next to the claim.
2. Read the opened item and find the supporting text.
3. If you can't find it, ask a follow-up in notebook chat (or the source's own chat): "Where exactly in that source does it say this? Quote the passage." Ask answers can't be followed up; take the question to chat with the cited source in context.

Things that make citations more reliable:

- **Ask for them.** "Cite the source for each claim" in your question.
- **Put the right content in context.** In notebook chat, a source at *Insights only* can only be cited through its title and insights. If you need claims backed by the full text, set it to *Full content*.
- **Prefer specific questions.** Broad summaries tend to cite less.

The model chooses what to cite, so a citation can be missing or point to the wrong item. Treat citations as a pointer to check, not as proof.

---

## Keeping Cited Answers

- **Save to note** (notebook chat) and **Save to Notebooks** (Ask) save the answer text, including its references. See [Working with Notes](working-with-notes.md).
- **Copy to clipboard** copies the answer text.

There is no export or share feature for citations.
