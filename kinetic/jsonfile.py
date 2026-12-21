"""Strict reading of the committed JSON data files (calibration, motion config)."""

import json
from pathlib import Path


def _no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key {key!r}")
        obj[key] = value
    return obj


def read_json(path):
    """Parse a UTF-8 JSON file, rejecting duplicate keys, which json.loads would silently resolve.

    Raises ValueError for anything that isn't valid; a missing file raises FileNotFoundError.
    """
    raw = Path(path).read_bytes()
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    except (ValueError, RecursionError) as e:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        raise ValueError(f"{path} is not valid UTF-8 JSON: {e}") from None
