"""Validation for condition expressions persisted in Assembly Templates."""
from __future__ import annotations

import re

from .condition_evaluator import ConditionEvaluator
from .jsonpath_preflight import length_path_issues


# A filter can apply directly to the root or to a path selected from it.
_FILTER_CONDITION = re.compile(
    r"""\$(?:
        \.{1,2}(?:[\w$@-]+|\*)
        | \[\s*(?:'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|-?\d+|\*|0\s*:)\s*\]
    )*\s*\[\s*\?\s*\((.*)\)\s*\]""",
    re.DOTALL | re.VERBOSE,
)


def condition_validation_messages(condition: str, *, check_length_paths: bool = False) -> tuple[list[str], list[str]]:
    text = str(condition or "").strip()
    if not text:
        return [], []
    issues: list[str] = length_path_issues(text) if check_length_paths else []
    warnings: list[str] = []
    match = _FILTER_CONDITION.fullmatch(text)
    if not match:
        issues.append("Use $[?(...)] or a rooted JSONPath ending in a filter, such as $..items[?(...)].")
        return issues, warnings
    body = match.group(1).strip()
    if not body:
        issues.append("Condition body cannot be empty.")
        return issues, warnings
    balance_error = _condition_delimiter_error(body)
    if balance_error:
        issues.append(balance_error)
    issues.extend(ConditionEvaluator._condition_path_syntax_issues(text))
    if "@" not in body and "$" not in body:
        warnings.append("Condition body does not reference a JSON path using @ or $.")
    if "==" in body and not re.search(r"[@$][\w.$@\[\]'\"*?()=<>!\s-]*==", body):
        warnings.append("Condition uses ==, but no JSON path was found near the comparison.")
    return issues, warnings


def _condition_delimiter_error(expression: str) -> str:
    pairs = {")": "(", "]": "[", "}": "{"}
    opening = set(pairs.values())
    stack: list[str] = []
    quote = ""
    escaped = False
    for char in ConditionEvaluator._condition_syntax_text(expression):
        if quote:
            if escaped:
                escaped = False
                continue
            if char == "\\":
                escaped = True
                continue
            if char == quote:
                quote = ""
            continue
        if char in {"'", '"'}:
            quote = char
            continue
        if char in opening:
            stack.append(char)
            continue
        expected = pairs.get(char)
        if expected is None:
            continue
        if not stack or stack[-1] != expected:
            return f"Unbalanced delimiter near '{char}'."
        stack.pop()
    if quote:
        return f"Unterminated quoted string ({quote})."
    if stack:
        return f"Unclosed delimiter '{stack[-1]}'."
    return ""
