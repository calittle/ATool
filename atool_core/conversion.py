from pathlib import Path


def has_bill_named_outputs(output: Path) -> bool:
    """Check for JSON files with the suffix used by OCCS CLI conversion."""
    prefix = f'{output.stem}-'.casefold()
    return any(
        path.suffix.casefold() == '.json' and path.stem.casefold().startswith(prefix) and path.is_file()
        for path in output.parent.iterdir()
    )
