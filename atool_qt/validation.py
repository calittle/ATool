"""Original AT text normalization and persisted-condition validation."""
from __future__ import annotations
import re
import unicodedata

from atool_core.condition_validation import condition_validation_messages
from atool_core.jsonpath_preflight import length_path_issues

class PayloadValidation:

    @staticmethod
    def _mojibake_score(value: str) -> int:
        """Score common UTF-8 bytes that were decoded as Windows-1252 text."""
        return len(re.findall(r"(?:Ã.|Â.|â.{1,2}|ð.|[À-ÿ][\u0080-\u00bf]|[€‚ƒ„…†‡ˆ‰Š‹ŒŽ‘’“”•–—˜™š›œžŸ])", value))

    @classmethod
    def _repair_utf8_mojibake(cls, value: str) -> str:
        """Repair a safe, high-confidence Windows-1252/UTF-8 decoding mistake once."""
        score = cls._mojibake_score(value)
        if score == 0:
            return value
        try:
            repaired = value.encode("cp1252").decode("utf-8")
        except UnicodeError:
            return value
        return repaired if cls._mojibake_score(repaired) < score else value

    @classmethod
    def _sanitize_package_text(cls, value: object) -> str:
        text = unicodedata.normalize("NFC", str(value or ""))
        text = re.sub(r"[\x00-\x1f\x7f-\x9f]+", " ", text)
        return cls._repair_utf8_mojibake(text)

    @classmethod
    def _sanitize_package_text_object(cls, value: object) -> bool:
        changed = False
        if isinstance(value, dict):
            for key, item in list(value.items()):
                if isinstance(item, str):
                    sanitized = cls._sanitize_package_text(item)
                    if sanitized != item:
                        value[key] = sanitized
                        changed = True
                elif isinstance(item, (dict, list)):
                    changed = cls._sanitize_package_text_object(item) or changed
            return changed
        if isinstance(value, list):
            for index, item in enumerate(value):
                if isinstance(item, str):
                    sanitized = cls._sanitize_package_text(item)
                    if sanitized != item:
                        value[index] = sanitized
                        changed = True
                elif isinstance(item, (dict, list)):
                    changed = cls._sanitize_package_text_object(item) or changed
            return changed
        return False

    @classmethod
    def _payload_condition_validation_issues(cls, value: object, path: str = "$", *, check_length_paths: bool = False) -> list[str]:
        """Validate persisted Conditions and Comms length/path compatibility."""
        issues: list[str] = []
        if isinstance(value, dict):
            for key, item in value.items():
                item_path = f"{path}.{key}"
                if key == "Condition" and isinstance(item, str):
                    condition_issues, _warnings = cls._at_condition_validation_messages(item, check_length_paths=check_length_paths)
                    issues.extend(f"{item_path}: {issue}" for issue in condition_issues)
                elif check_length_paths and key in {"Path", "expression"} and isinstance(item, str):
                    issues.extend(f"{item_path}: {issue}" for issue in length_path_issues(item))
                elif isinstance(item, (dict, list)):
                    issues.extend(cls._payload_condition_validation_issues(item, item_path, check_length_paths=check_length_paths))
            return issues
        if isinstance(value, list):
            for index, item in enumerate(value):
                issues.extend(cls._payload_condition_validation_issues(item, f"{path}[{index}]", check_length_paths=check_length_paths))
        return issues

    @classmethod
    def _normalize_field_mandatory_defaults(cls, value: object) -> None:
        """Make persisted Field definitions explicit about their optional status.

        OCCS defaults iteration fields to mandatory when the key is omitted,
        unlike regular fields.  Field collections can appear at any nesting
        depth in a layout, so normalize them recursively immediately before
        every save.
        """
        if isinstance(value, dict):
            for key, item in value.items():
                if key.lower() == "fields" and isinstance(item, list):
                    for field in item:
                        if isinstance(field, dict):
                            field.setdefault("Mandatory", False)
                cls._normalize_field_mandatory_defaults(item)
        elif isinstance(value, list):
            for item in value:
                cls._normalize_field_mandatory_defaults(item)

    _at_condition_validation_messages = staticmethod(condition_validation_messages)
