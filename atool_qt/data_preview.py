"""Bound automatic JSON previews without serializing the whole payload."""
import json


PREVIEW_LIMIT = 32_000


def json_preview(value, limit=PREVIEW_LIMIT):
    """Return a formatted prefix and whether more JSON was omitted.

    Stop the encoder as soon as the preview is full, so large collections
    aren't traversed just to display their beginning.
    """
    chunks = []
    remaining = limit
    for chunk in json.JSONEncoder(ensure_ascii=False, indent=2).iterencode(value):
        if len(chunk) > remaining:
            chunks.append(chunk[:remaining])
            return ''.join(chunks), True
        chunks.append(chunk)
        remaining -= len(chunk)
    return ''.join(chunks), False
