"""
Token utilities for Open Notebook.
Handles token counting and cost calculations for language models.
"""

import os
import time
from typing import Any, Optional, Tuple

from open_notebook.config import TIKTOKEN_CACHE_DIR

# Set tiktoken cache directory before importing tiktoken to ensure
# tokenizer encodings are cached persistently in the data folder
os.environ["TIKTOKEN_CACHE_DIR"] = TIKTOKEN_CACHE_DIR

# Offline, every count would try the download again, and splitting a long text
# counts thousands of times. So wait this long after a failed one.
_RETRY_SECONDS = 60
_failed: Optional[Tuple[Any, float]] = None  # what failed to load, and when


def token_count(input_string: str) -> int:
    """
    Count the number of tokens in the input string using the 'o200k_base' encoding.

    Args:
        input_string (str): The input string to count tokens for.

    Returns:
        int: The number of tokens in the input string.
    """
    global _failed
    load = None
    try:
        import tiktoken

        load = tiktoken.get_encoding
        if _failed and _failed[0] is load:
            if time.monotonic() - _failed[1] < _RETRY_SECONDS:
                return _estimate(input_string)
        encoding = load("o200k_base")
        _failed = None
        # disallowed_special=() treats sequences like "<|endoftext|>" as ordinary
        # text instead of raising ValueError. User/source content can legitimately
        # contain these substrings, and we only need a token count here.
        tokens = encoding.encode(input_string, disallowed_special=())
        return len(tokens)
    except (ImportError, OSError) as e:
        # Fallback: handles ImportError (tiktoken not installed) AND network/OS
        # errors such as urllib.error.URLError or ConnectionError raised in
        # offline environments when the encoding file cannot be downloaded.
        from loguru import logger

        logger.warning(
            "tiktoken unavailable, falling back to word-count estimation: {}", e
        )
        if load is not None:
            _failed = (load, time.monotonic())
        return _estimate(input_string)


def _estimate(input_string: str) -> int:
    return int(len(input_string.split()) * 1.3)


def token_cost(token_count: int, cost_per_million: float = 0.150) -> float:
    """
    Calculate the cost of tokens based on the token count and cost per million tokens.

    Args:
        token_count (int): The number of tokens.
        cost_per_million (float): The cost per million tokens. Default is 0.150.

    Returns:
        float: The calculated cost for the given token count.
    """
    return cost_per_million * (token_count / 1_000_000)
