"""Counting tokens without internet must not retry the download each time."""

from unittest.mock import patch
from urllib.error import URLError

from open_notebook.utils import token_utils


def test_a_failed_download_is_tried_again_only_after_a_while():
    with (
        patch("tiktoken.get_encoding", side_effect=URLError("offline")) as load,
        patch.object(token_utils.time, "monotonic", return_value=1000.0) as clock,
    ):
        assert [token_utils.token_count("a b c d") for _ in range(50)] == [5] * 50
        assert load.call_count == 1
        clock.return_value += token_utils._RETRY_SECONDS
        assert token_utils.token_count("a b c d") == 5
        assert load.call_count == 2


def test_counts_exactly_again_once_the_download_works():
    class Encoding:
        def encode(self, text, disallowed_special):
            return [0] * 7

    with (
        patch("tiktoken.get_encoding", side_effect=[URLError("offline"), Encoding()]),
        patch.object(token_utils.time, "monotonic", return_value=1000.0) as clock,
    ):
        assert token_utils.token_count("a b c d") == 5
        clock.return_value += token_utils._RETRY_SECONDS
        assert token_utils.token_count("a b c d") == 7
        assert token_utils._failed is None
