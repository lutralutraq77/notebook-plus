"""Word search over passages: ranking, word forms and scripts without spaces."""

from open_notebook.utils.keyword_passages import search_chunks


def _search(chunks, query, limit=5):
    return search_chunks(chunks, [query], limit)[0]


def test_a_rare_word_outweighs_common_ones():
    chunks = ["the theorem holds for all sets"] * 6 + ["Bolzano wrote about this"]
    assert _search(chunks, "theorem sets Bolzano", limit=1) == [6]


def test_english_word_forms_match():
    assert _search(["nothing here", "it was converging fast"], "converges") == [1]


def test_words_next_to_each_other_beat_the_same_words_apart():
    chunks = [
        "vector spaces need a basis and the search for one is short",
        "a vector search needs a basis and the spaces for one is short",
        "unrelated text",
        "more unrelated text",
        "still unrelated text",
    ]
    assert _search(chunks, "vector search") == [1, 0]


def test_common_words_and_symbols_find_nothing():
    assert _search(["what is the of"], "what is the") == []
    assert _search(["anything"], '"* OR ( ^') == []
    assert _search(["anything"], "") == []


def test_accents_do_not_matter():
    assert _search(["nothing", "Die Fläche ist groß"], "flache") == [1]


def test_text_without_spaces_between_words():
    chunks = ["相対性理論の入門", "この章では量子力学の基礎を学ぶ", "한국어 문장입니다"]
    assert _search(chunks, "量子力学") == [1]
    assert _search(chunks, "相対") == [0]
    # The ending differs, as Korean endings do.
    assert _search(chunks, "문장이") == [2]
    assert _search(["ภาษาอังกฤษ", "ประเทศไทยมีประชากรมาก"], "ประชากร")[0] == 1


def test_each_query_gets_its_own_results_and_the_limit_holds():
    chunks = ["apple pie", "apple cake", "pear tart"]
    assert search_chunks(chunks, ["pear", "apple", "plum"], 1) == [[2], [0], []]
