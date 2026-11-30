"""Default instructions for the built-in study transformations.

Migration 29 seeds these as transformations (editable on the Transformations
page, never applied to new sources automatically); they are also the fallback
when that transformation was deleted. tests/test_study_outputs.py checks the
migration matches this file. Output format rules are not here: they live in
prompts/study/generate.jinja because the output is parsed.

Kept short and concrete so a smaller local model can follow them too.
"""

DEFAULT_INSTRUCTIONS = {
    "study_guide": (
        "Write a study guide for a university student revising this material.\n"
        "Use these three sections, in this order:\n"
        "## Key terms\n"
        "8 to 15 terms, each as `- **Term**: definition` in one or two sentences.\n"
        "## Short-answer questions\n"
        "Exactly 5 numbered questions, each followed by a model answer of 2 to 4 "
        "sentences.\n"
        "## Essay questions\n"
        "Exactly 2 numbered questions that need argument or synthesis, each "
        "followed by 3 to 5 bullet points a strong answer would cover."
    ),
    "faq": (
        "Write the 10 questions a student is most likely to ask about this "
        "material, with answers.\n"
        "Write each question as a `### ` heading, followed by an answer of 2 to 5 "
        "sentences. Every answer cites the source it comes from."
    ),
    "briefing": (
        "Write a one-page briefing document (400 to 600 words) with these three "
        "sections, in this order:\n"
        "## Main argument\n"
        "The central thesis or purpose, in 2 to 4 sentences.\n"
        "## Key evidence\n"
        "4 to 8 bullet points with the most important facts, results or "
        "examples.\n"
        "## Open questions\n"
        "3 to 5 bullet points on limitations, unresolved issues or what to check "
        "next."
    ),
    "flashcards": (
        "Write 10 to 30 flashcards on the most important, examinable ideas.\n"
        "- One clear learning target per card.\n"
        "- The front stands alone in a shuffled deck: state the setting and "
        "define symbols. It must not give the answer away.\n"
        "- Keep the back short. Put any explanation or example in extra.\n"
        "- Mix recall, explanation, comparison and application. No duplicates."
    ),
    "quiz": (
        "Write 10 multiple-choice questions that test understanding, not only "
        "recall.\n"
        "- Each question has 4 options and exactly one correct answer.\n"
        "- Wrong options are plausible mistakes a student might make.\n"
        "- Keep all four options similar in length and style, so the answer "
        "doesn't stand out.\n"
        "- Give a one-line explanation of why the correct answer is right."
    ),
    "mindmap": (
        "Write a mind map of this material as a nested Markdown outline.\n"
        "- One `# ` line with the topic.\n"
        "- 4 to 8 `## ` lines with the main ideas.\n"
        "- Under each main idea, 2 to 5 `- ` bullets with the key details, "
        "a few words each. Indent a bullet by two spaces to nest it.\n"
        "Keep every line short: these are labels, not sentences."
    ),
    "slides": (
        "Write a slide deck of about 10 slides that teaches this material.\n"
        "- Slide 1 is a title slide; the last slide summarises the key points.\n"
        "- Every slide has a `# ` or `## ` title and at most 5 short bullet "
        "points.\n"
        "- Every slide ends with speaker notes: what to say, in 2 to 4 "
        "sentences."
    ),
}

TITLES = {
    "study_guide": ("Study Guide", "Key terms, short-answer and essay questions"),
    "faq": ("FAQ", "Ten likely student questions with cited answers"),
    "briefing": ("Briefing Doc", "One page: main argument, evidence, open questions"),
    "flashcards": ("Flashcards", "10 to 30 question and answer cards, Anki export"),
    "quiz": ("Quiz", "Ten multiple-choice questions with explanations"),
    "mindmap": ("Mind Map", "The topic, main ideas and details as an outline"),
    "slides": ("Slides", "A 10-slide deck with speaker notes, PDF and PowerPoint"),
}
