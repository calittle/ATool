"""Explain the content selected by a cached Comms document layout."""

from __future__ import annotations

import html
import json
import re
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import quote

from atool_core.condition_evaluator import ConditionEvaluator


_COMMS_TAG = re.compile(r"<comms-(cond|data|loop)(?:\s[^>]*)?>", re.IGNORECASE)
_BLOCK_END = re.compile(r"</(?:p|div|tr|table|figure)>|<br\s*/?>", re.IGNORECASE)
_HTML_TAG = re.compile(r"</?[A-Za-z][\w:-]*(?:\s[^<>]*?)?\s*/?>")
_COND_HEAD = re.compile(
    r'^\s*\$Cond\s*\{\s*"Condition"\s*:\s*"(?P<condition>(?:\\.|[^"\\])*)"\s*,\s*"(?P<kind>Text|Content)"\s*:\s*"',
    re.DOTALL,
)


def _label(record: dict[str, Any]) -> str:
    return str(record.get("ShortName") or record.get("Name") or record.get("$$Id") or "")


def _display(values: list[Any]) -> str:
    return ", ".join(str(value) for value in values if value is not None)


def _clean_text(value: str) -> str:
    lines = [re.sub(r"[\t \u00a0]+", " ", line).strip() for line in value.splitlines()]
    return "\n".join(line for line in lines if line)


class LayoutResolver:
    """Resolve one layout from a downloaded resource cache and an input JSON object.

    Results are evidence trees. Unknown conditions stay unknown rather than
    silently selecting or suppressing a branch.
    """

    def __init__(
        self,
        cache_root: Path,
        package: str,
        document: str,
        payload: object,
        *,
        effective_date: str | None = None,
        at_version: str | None = None,
        system_fields: dict[str, Any] | None = None,
        assembly_template: dict[str, Any] | None = None,
        bare_paths_require_match: bool = True,
    ) -> None:
        self.cache_root = Path(cache_root)
        self.package = package
        self.document = document
        self.payload = payload
        self.effective_date = effective_date or date.today().isoformat()
        self.system_fields = {
            "PackagePageCount": 1,
            "PackagePageNum": 1,
            "GRIDPAGENUMBER": 1,
            **(system_fields or {}),
        }
        self.evaluator = ConditionEvaluator(bare_paths_require_match=bare_paths_require_match)
        self.warnings: list[str] = []
        self._field_cache: dict[str, dict[str, Any]] = {}
        self._content_stack: list[str] = []
        self._warning_context: dict[str, Any] = {"document": document}

        if assembly_template is not None:
            template = assembly_template
            self.template_path: Path | str = "(open ATool package)"
        else:
            version_root = self.cache_root / "packages" / package / "versions"
            templates = sorted(version_root.glob("*/AssemblyTemplate.json"))
            if at_version is not None:
                templates = [path for path in templates if path.parent.name == at_version]
            if len(templates) != 1:
                raise ValueError(
                    f"Expected one Assembly Template for {package}; found {len(templates)}. "
                    "Specify --at-version if the cache has several."
                )
            self.template_path = templates[0]
            template = self._read_json(self.template_path)
        self.fields = {
            str(field.get("Name")): str(field.get("Path", ""))
            for field in template.get("Fields", [])
            if isinstance(field, dict) and field.get("Name")
        }
        self._field_names = {name.casefold(): name for name in self.fields}
        self._relationship_conditions: dict[str, dict[tuple[str, str], list[dict[str, Any]]]] = {
            "layout": {},
            "content": {},
        }
        self._index_relationship_conditions(template)
        matches = [
            item for item in template.get("Documents", [])
            if isinstance(item, dict) and str(item.get("$$Id", "")).casefold() == document.casefold()
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected one document named {document!r} in {self.template_path}; found {len(matches)}")
        self.at_document = matches[0]
        self.document_name = str(self.at_document["$$Id"])

    def _index_relationship_conditions(self, template: dict[str, Any]) -> None:
        """Index AT relationship conditions across the entire package.

        Comms cache relationship records only expose the ``AlwaysTriggerInd``
        flag.  The corresponding expressions live in the Assembly Template,
        and may be filed under a different AT document than the cached
        document whose layout graph is being inspected.
        """

        def add(kind: str, parent: str, child: dict[str, Any], document: str) -> None:
            child_name = str(child.get("$$Id", "")).strip()
            if not parent or not child_name:
                return
            key = (parent.casefold(), child_name.casefold())
            self._relationship_conditions[kind].setdefault(key, []).append({
                "condition": str(child.get("Condition") or "").strip(),
                "document": document,
                "layout": parent,
                "child": child_name,
                "iteration": child.get("Iteration") if isinstance(child.get("Iteration"), dict) else None,
            })

        def walk_layout(layout: dict[str, Any], document: str) -> None:
            layout_name = str(layout.get("$$Id", "")).strip()
            for content in layout.get("Contents", []):
                if isinstance(content, dict):
                    add("content", layout_name, content, document)
            for child_layout in layout.get("Layouts", []):
                if not isinstance(child_layout, dict):
                    continue
                add("layout", layout_name, child_layout, document)
                walk_layout(child_layout, document)

        for document in template.get("Documents", []):
            if not isinstance(document, dict):
                continue
            document_name = str(document.get("$$Id", "")).strip()
            for layout in document.get("Layouts", []):
                if isinstance(layout, dict):
                    walk_layout(layout, document_name)

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"Cannot read cached JSON {path}: {error}") from error
        if not isinstance(value, dict):
            raise ValueError(f"Expected a JSON object in {path}")
        return value

    @staticmethod
    def _cached_folder(root: Path, name: str) -> Path:
        candidate = root / quote(name, safe=" -_.()")
        if candidate.is_dir():
            return candidate
        candidate = root / name
        if candidate.is_dir():
            return candidate
        for folder in root.iterdir() if root.is_dir() else ():
            if folder.is_dir() and folder.name.casefold() == name.casefold():
                return folder
        raise ValueError(f"Cached resource {name!r} was not found below {root}")

    @staticmethod
    def _active_version(master: dict[str, Any], versions_key: str, record_key: str, effective_date: str) -> dict[str, Any]:
        candidates: list[tuple[str, dict[str, Any]]] = []
        for item in master.get(versions_key, []):
            record = item.get(record_key, {}) if isinstance(item, dict) else {}
            if not isinstance(record, dict):
                continue
            dates = [
                str(status.get("EffDtTm", ""))
                for status in record.get("Status", {}).get("Items", [])
                if status.get("StatusCode") == "Active"
                and str(status.get("EffDtTm", ""))[:10] <= effective_date
            ]
            if dates:
                candidates.append((max(dates), record))
        if not candidates:
            raise ValueError(f"No active cached version on {effective_date}")
        return max(candidates, key=lambda pair: pair[0])[1]

    @staticmethod
    def _arguments(expression: str) -> list[str]:
        result: list[str] = []
        start = 0
        parens = brackets = 0
        quote_char = ""
        escaped = False
        for index, char in enumerate(expression):
            if quote_char:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote_char:
                    quote_char = ""
                continue
            if char in "'\"":
                quote_char = char
            elif char == "(":
                parens += 1
            elif char == ")":
                parens -= 1
            elif char == "[":
                brackets += 1
            elif char == "]":
                brackets -= 1
            elif char == "," and parens == brackets == 0:
                result.append(expression[start:index].strip())
                start = index + 1
        result.append(expression[start:].strip())
        return result

    def _path_values(self, path: str) -> list[Any]:
        path = path.strip()
        wrapper = re.fullmatch(r"\$\.?(concat|length)\((.*)\)", path, re.DOTALL)
        if wrapper:
            operation, arguments = wrapper.group(1), self._arguments(wrapper.group(2))
            if operation == "length":
                argument = arguments[0].strip()
                # Comms field definitions can wrap a terminal length() in
                # $.length(...). Count the selected nodes once; applying the
                # terminal call to each filtered object discards those nodes.
                while argument.endswith('.length()'):
                    argument = argument[:-len('.length()')].rstrip()
                return [len(self._path_values(argument))]
            pieces: list[str] = []
            for argument in arguments:
                literal, is_literal = self.evaluator._parse_condition_literal(argument)
                if is_literal:
                    pieces.append("" if literal is None else str(literal))
                else:
                    pieces.extend(str(value) for value in self._path_values(argument) if value is not None)
            combined = "".join(pieces)
            return [combined] if combined else []
        if not path.startswith("$"):
            self._warn(f"Unsupported field path: {path}")
            return []
        return self.evaluator._extract_values_by_path(self.payload, path)

    def _field(self, name: str) -> dict[str, Any]:
        if name not in self.fields:
            name = self._field_names.get(name.casefold(), name)
        if name in self._field_cache:
            if self._field_cache[name].get("unknown"):
                self._warn(f"Unknown field {name!r}")
            return self._field_cache[name]
        if name in self.system_fields:
            result = {"name": name, "path": "(system generated)", "values": [self.system_fields[name]]}
        elif name in self.fields:
            path = self.fields[name]
            result = {"name": name, "path": path, "values": self._path_values(path)}
        else:
            self._warn(f"Unknown field {name!r}")
            result = {"name": name, "path": "(unknown)", "values": [], "unknown": True}
        self._field_cache[name] = result
        return result

    def _iteration_field(self, name: str, context: dict[str, Any] | None) -> dict[str, Any] | None:
        if context is None:
            return None
        definition = context["definition"]
        for field in definition.get("Fields", []):
            if not isinstance(field, dict) or str(field.get("Name", "")).casefold() != name.casefold():
                continue
            path = str(field.get("Path", ""))
            values = self.evaluator._extract_values_by_path(context["item"], path) if path else []
            return {
                "name": str(field.get("Name", name)),
                "path": path or "(iteration field without path)",
                "values": values,
                "iteration": str(definition.get("$$Id", "")),
                "iteration_index": context["index"],
            }
        return None

    @contextmanager
    def _location(self, **details):
        previous = self._warning_context
        self._warning_context = {**previous, **details}
        try:
            yield
        finally:
            self._warning_context = previous

    def _warn(self, message: str) -> None:
        location = "; ".join(f"{key}: {value}" for key, value in self._warning_context.items())
        if location:
            message += f" [{location}]"
        if message not in self.warnings:
            self.warnings.append(message)

    def _relationship_entries(self, kind: str, parent: str, child: str) -> list[dict[str, Any]]:
        entries = self._relationship_conditions[kind].get((parent.casefold(), child.casefold()), [])
        selected_document_entries = [
            entry for entry in entries
            if entry["document"].casefold() == self.document_name.casefold()
        ]
        return selected_document_entries or entries

    def _relationship_condition(self, kind: str, parent: str, child: str) -> tuple[dict[str, Any] | None, str]:
        entries = self._relationship_entries(kind, parent, child)
        label = f"{parent} -> {child}"
        if not entries:
            return None, f"No Assembly Template {kind} condition found for {label}"

        conditions = {entry["condition"] for entry in entries}
        if len(conditions) != 1:
            sources = ", ".join(sorted({entry["document"] for entry in entries}))
            return None, f"Conflicting Assembly Template {kind} conditions for {label} ({sources})"

        condition = next(iter(conditions))
        if not condition:
            return None, f"Assembly Template {kind} condition is empty for {label}"

        expression = self.evaluator._extract_condition_body(condition)
        check = self._condition(expression)
        evaluation_warnings: list[str] = []
        check["passed"] = self.evaluator._evaluate_document_condition(
            condition,
            self.payload,
            warnings=evaluation_warnings,
        )
        for warning in evaluation_warnings:
            self._warn(warning)
        check.update({
            "kind": "condition",
            "relationship": kind,
            "condition": condition,
            "sources": sorted({entry["document"] for entry in entries}),
        })
        return check, ""

    def _relationship_iteration(self, parent: str, child: str) -> dict[str, Any] | None:
        entries = self._relationship_entries("content", parent, child)
        iterations = [entry["iteration"] for entry in entries if isinstance(entry.get("iteration"), dict)]
        if not iterations:
            return None
        unique = {json.dumps(iteration, sort_keys=True) for iteration in iterations}
        if len(unique) != 1:
            sources = ", ".join(sorted({entry["document"] for entry in entries}))
            self._warn(f"Conflicting Assembly Template iterations for {parent} -> {child} ({sources})")
            return None
        return iterations[0]

    def _operand(
        self, token: str, iteration_context: dict[str, Any] | None = None,
        embedded_fields: dict[str, dict[str, Any]] | None = None,
    ) -> tuple[list[Any], dict[str, Any] | None, bool]:
        token = token.strip()
        literal, is_literal = self.evaluator._parse_condition_literal(token)
        if is_literal:
            if isinstance(literal, str) and embedded_fields:
                used = [field for key, field in embedded_fields.items() if key in literal]
                if used:
                    for key, field in embedded_fields.items():
                        literal = literal.replace(key, _display(field['values']))
                    evidence = {'name': token, 'path': '(embedded content)', 'values': [literal], 'inputs': used}
                    return [literal], evidence, any(field.get('unknown') for field in used)
            return [literal], None, False
        if embedded_fields and token in embedded_fields:
            field = embedded_fields[token]
            return field['values'], field, bool(field.get('unknown'))
        if token.startswith(("$", "@")):
            values = self.evaluator._extract_values_by_path(self.payload, "$" + token[1:] if token.startswith("@") else token)
            return values, {"name": token, "path": token, "values": values}, False
        field = self._iteration_field(token, iteration_context)
        if field is None:
            field = self._field(token)
        return field["values"], field, bool(field.get("unknown"))

    def _condition(
        self, expression: str, iteration_context: dict[str, Any] | None = None,
        embedded_fields: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        with self._location(condition=expression):
            return self._resolve_condition(expression, iteration_context, embedded_fields)

    def _resolve_condition(
        self, expression: str, iteration_context: dict[str, Any] | None = None,
        embedded_fields: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        expr = self.evaluator._strip_outer_parens(expression)
        or_parts = self.evaluator._split_top_level_operator(expr, "||")
        if len(or_parts) > 1:
            parts = [self._condition(part, iteration_context, embedded_fields) for part in or_parts]
            status = True if any(part["passed"] is True for part in parts) else None if any(part["passed"] is None for part in parts) else False
            return {"expression": expression, "passed": status, "parts": parts}
        and_parts = self.evaluator._split_top_level_operator(expr, "&&")
        if len(and_parts) > 1:
            parts = [self._condition(part, iteration_context, embedded_fields) for part in and_parts]
            status = False if any(part["passed"] is False for part in parts) else None if any(part["passed"] is None for part in parts) else True
            return {"expression": expression, "passed": status, "parts": parts}
        negated = self.evaluator._unwrap_condition_negation(expr)
        if negated is not None:
            child = self._condition(negated, iteration_context, embedded_fields)
            return {"expression": expression, "passed": None if child["passed"] is None else not child["passed"], "parts": [child]}
        not_empty = re.fullmatch(r"(.+?)\s+not\s+empty", expr, re.IGNORECASE | re.DOTALL)
        empty = re.fullmatch(r"(.+?)\s+empty\s+(true|false)", expr, re.IGNORECASE | re.DOTALL)
        if not_empty:
            values, field, unknown = self._operand(not_empty.group(1), iteration_context, embedded_fields)
            is_empty = not any(value is not None and value != "" and value != [] and value != {} for value in values)
            return {
                "expression": expression,
                "passed": None if unknown else not is_empty,
                "operands": [field] if field else [],
            }
        if empty:
            values, field, unknown = self._operand(empty.group(1), iteration_context, embedded_fields)
            is_empty = not any(value is not None and value != "" and value != [] and value != {} for value in values)
            passed = None if unknown else is_empty == (empty.group(2).lower() == "true")
            return {"expression": expression, "passed": passed, "operands": [field] if field else []}
        comparison = self.evaluator._find_top_level_comparison(expr)
        if comparison:
            left, operator, right = comparison
            lhs, lhs_field, lhs_unknown = self._operand(left, iteration_context, embedded_fields)
            rhs, rhs_field, rhs_unknown = self._operand(right, iteration_context, embedded_fields)
            if not lhs:
                lhs = [None]
            if not rhs:
                rhs = [None]
            if operator == "!=":
                passed = all(not self.evaluator._compare_single_condition_value(a, "==", b) for a in lhs for b in rhs)
            else:
                passed = any(self.evaluator._compare_single_condition_value(a, operator, b) for a in lhs for b in rhs)
            return {
                "expression": expression,
                "passed": None if lhs_unknown or rhs_unknown else passed,
                "operands": [item for item in (lhs_field, rhs_field) if item],
            }
        self._warn(f"Unsupported content condition: {expression}")
        return {"expression": expression, "passed": None, "operands": []}

    @staticmethod
    def _plain(markup: str) -> str:
        text = _BLOCK_END.sub("\n", markup)
        text = re.sub(r"</td>", " ", text, flags=re.IGNORECASE)
        return html.unescape(_HTML_TAG.sub("", text))

    @staticmethod
    def _tag_end(markup: str, kind: str, start: int) -> tuple[int, int]:
        tags = re.compile(rf"</?comms-{kind}(?:\s[^>]*)?>", re.IGNORECASE)
        depth = 0
        for match in tags.finditer(markup, start):
            depth += -1 if match.group().startswith("</") else 1
            if depth == 0:
                return match.start(), match.end()
        raise ValueError(f"Unclosed comms-{kind} tag")

    def _mask_embedded_markup(self, text: str) -> tuple[str, dict[str, str]]:
        """Protect complete nested tags from the surrounding expression parser."""
        prefix = '__atool_embedded_'
        while prefix in text:
            prefix += '_'
        fragments = {}
        pieces = []
        cursor = 0
        while match := _COMMS_TAG.search(text, cursor):
            _, end = self._tag_end(text, match.group(1).lower(), match.start())
            token = f'{prefix}{len(fragments)}__'
            fragments[token] = text[match.start():end]
            pieces.extend((text[cursor:match.start()], token))
            cursor = end
        pieces.append(text[cursor:])
        return ''.join(pieces), fragments

    def _conditional_fragment(self, inner: str) -> tuple[str, str, str]:
        # Some blobs contain valid JSON strings, others contain unescaped
        # nested Comms markup with its own JSON quotes inside those strings.
        marker = re.match(r'^\s*\$Cond\s*(\{.*)', inner, re.DOTALL)
        if marker:
            try:
                data = json.loads(marker.group(1))
                kind = 'Text' if 'Text' in data else 'Content'
                if all(isinstance(data.get(key), str) for key in ('Condition', kind)):
                    condition, fragments = self._mask_embedded_markup(data['Condition'])
                    condition = _HTML_TAG.sub('', condition)
                    for token, fragment in fragments.items():
                        condition = condition.replace(token, fragment)
                    target = self._plain(data[kind]).strip() if kind == 'Content' else data[kind]
                    return condition, kind, target
            except (ValueError, TypeError):
                pass
        masked, fragments = self._mask_embedded_markup(inner)
        # Rich-text editors can split the JSON syntax across formatting runs.
        # Match that syntax without HTML, but retain the original target markup
        # (including paragraphs and nested Comms tags) using source offsets.
        positions = []
        cursor = 0
        for tag in _HTML_TAG.finditer(masked):
            positions.extend(range(cursor, tag.start()))
            cursor = tag.end()
        positions.extend(range(cursor, len(masked)))
        syntax = ''.join(masked[index] for index in positions)
        head = _COND_HEAD.match(syntax)
        tail = re.search(r'"\s*\}\s*$', syntax)
        if not head or not tail or tail.start() < head.end():
            raise ValueError('Could not parse a conditional content fragment')
        condition = json.loads('"' + head.group('condition') + '"')
        target = masked[positions[head.end() - 1] + 1:positions[tail.start()]]
        for token, fragment in fragments.items():
            condition = condition.replace(token, fragment)
            target = target.replace(token, fragment)
        kind = head.group('kind')
        return condition, kind, self._plain(target).strip() if kind == 'Content' else target

    def _embedded_condition(
        self, expression: str, iteration_context: dict[str, Any] | None,
        layout_context: str | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        masked, fragments = self._mask_embedded_markup(expression)
        fields, inputs = {}, []
        def unknown(node):
            return (node.get('unknown', False) or node.get('passed') is None
                    or any(unknown(child) for child in [*node.get('children', []), *node.get('parts', [])]))
        for token, fragment in fragments.items():
            children, rendered = self._markup(fragment, iteration_context, layout_context)
            inputs.extend(children)
            fields[token] = {'name': fragment, 'path': '(embedded content)',
                             'values': [rendered], 'unknown': any(unknown(child) for child in children),
                             'inputs': children}
        check = self._condition(masked, iteration_context, fields)
        def restore(node):
            for token, fragment in fragments.items():
                node['expression'] = node['expression'].replace(token, fragment)
                for operand in node.get('operands', []):
                    operand['name'] = operand['name'].replace(token, fragment)
            for part in node.get('parts', []):
                restore(part)
        restore(check)
        return check, inputs

    def _markup(
        self,
        markup: str,
        iteration_context: dict[str, Any] | None = None,
        layout_context: str | None = None,
    ) -> tuple[list[dict[str, Any]], str]:
        children: list[dict[str, Any]] = []
        output: list[str] = []
        cursor = 0
        fragment_number = 0
        while match := _COMMS_TAG.search(markup, cursor):
            fragment_number += 1
            parent_fragment = self._warning_context.get('fragment')
            fragment = f'{parent_fragment}.{fragment_number}' if parent_fragment else fragment_number
            with self._location(fragment=fragment,
                                line=markup.count("\n", 0, match.start()) + 1,
                                offset=match.start()):
                output.append(self._plain(markup[cursor:match.start()]))
                kind = match.group(1).lower()
                inner_end, tag_end = self._tag_end(markup, kind, match.start())
                inner = markup[match.end():inner_end]
                if kind == "loop":
                    data_match = re.search(r"\$Data(\{[^}]*\})", inner, re.DOTALL)
                    try:
                        data = json.loads(data_match.group(1)) if data_match else {}
                    except json.JSONDecodeError:
                        data = {}
                    loop_name = str(data.get("Id", ""))
                    expected = str(iteration_context["definition"].get("$$Id", "")) if iteration_context else ""
                    if iteration_context is None or (loop_name and expected and loop_name.casefold() != expected.casefold()):
                        warning = "Iteration context not found" if iteration_context is None else f"Iteration marker {loop_name!r} does not match {expected!r}"
                        self._warn(warning)
                        children.append({"kind": "loop", "name": loop_name, "passed": None, "warning": warning})
                        output.append("[unresolved loop]")
                elif kind == "data":
                    data_match = re.search(r"\$Data(\{[^}]*\})", inner, re.DOTALL)
                    try:
                        data = json.loads(data_match.group(1)) if data_match else {}
                    except json.JSONDecodeError:
                        data = {}
                    field_name = str(data.get("Id", ""))
                    field = self._iteration_field(field_name, iteration_context)
                    if field is None:
                        field = self._field(field_name) if field_name else {"name": "", "path": "(invalid)", "values": [], "unknown": True}
                    value = _display(field["values"])
                    if data.get("BarcodeType"):
                        value = f"[{data['BarcodeType']} barcode: {value}]" if value else "[barcode: no mapped value]"
                    transform = re.search(r"<comms-transform\b([^>]*)>", inner, re.IGNORECASE)
                    if transform:
                        attributes = dict(re.findall(r"([\w-]+)\s*=\s*\"([^\"]*)\"", transform.group(1)))
                        if attributes.get("type") == "substring":
                            try:
                                start = max(0, int(attributes.get("start", "1")) - 1)
                                length = int(attributes.get("length", str(len(value))))
                                value = value[start:start + length]
                            except ValueError:
                                self._warn(f"Invalid substring transform on {field_name}")
                        else:
                            self._warn(f"Unsupported transform on {field_name}: {attributes.get('type', '(unknown)')}")
                    children.append({"kind": "field", **field, "passed": bool(field["values"]) and not field.get("unknown", False), "rendered": value, "barcode_type": data.get("BarcodeType")})
                    output.append(value)
                else:
                    try:
                        condition_text, target_kind, target = self._conditional_fragment(inner)
                        check, inputs = self._embedded_condition(condition_text, iteration_context, layout_context)
                    except ValueError as error:
                        self._warn(str(error))
                        children.append({"kind": "condition", "passed": None, "raw": inner, "warning": str(error), "location": dict(self._warning_context)})
                    else:
                        branch: dict[str, Any] = {"kind": "condition", **check, "target_kind": target_kind,
                                                  "children": inputs}
                        if target_kind == "Content":
                            branch["target"] = target
                            if check["passed"] is True:
                                iteration = self._relationship_iteration(layout_context, target) if layout_context else None
                                child = self._content(target, iteration=iteration, layout_context=layout_context)
                                branch["children"].append(child)
                                branch["rendered"] = child.get("rendered", "")
                                if branch["rendered"]:
                                    output.append("\n" + branch["rendered"] + "\n")
                        elif check["passed"] is True:
                            targets, branch["rendered"] = self._markup(target, iteration_context, layout_context)
                            branch["children"].extend(targets)
                            output.append(branch["rendered"])
                        children.append(branch)
            cursor = tag_end
        output.append(self._plain(markup[cursor:]))
        return children, "".join(output)

    def _content(self, name: str, iteration: dict[str, Any] | None = None, *, layout_context: str | None = None) -> dict[str, Any]:
        details = {"content": " -> ".join([*self._content_stack, name])}
        if layout_context:
            details['layout'] = layout_context
        with self._location(**details):
            return self._resolve_content(name, iteration, layout_context=layout_context)

    def _resolve_content(self, name: str, iteration: dict[str, Any] | None = None, *, layout_context: str | None = None) -> dict[str, Any]:
        node: dict[str, Any] = {"kind": "content", "name": name, "passed": True, "children": [], "rendered": ""}
        if name in self._content_stack:
            node["passed"] = None
            node["warning"] = "Content include cycle"
            self._warn(f"Content include cycle: {' -> '.join([*self._content_stack, name])}")
            return node
        try:
            folder = self._cached_folder(self.cache_root / "contents", name)
            master_path = next(folder.glob("*_master.json"))
            master = self._read_json(master_path)
            version = self._active_version(master, "CommunicationContentMasterVersions", "CommunicationContentVersionConfigRec", self.effective_date)
            version_name = str(version.get("CommunicationContentVersionConfigInfo", {}).get("ShortName", ""))
            content_type = str(
                master.get("CommunicationContentConfigRec", {})
                .get("CommunicationContentConfigInfo", {})
                .get("ContentType", "")
            )
            node.update({"version": version_name, "source": str(master_path), "content_type": content_type})
            version_folder = folder / "versions" / version_name
            version_items = (
                version.get("CommunicationContentVersionConfigInfo", {})
                .get("CommunicationContentVersionConfigData", {})
                .get("Items", [])
            )
            blob_ids = [
                str(item.get("ContentData", {}).get("FileId", ""))
                for item in version_items
            ]
            blobs = [version_folder / f"{blob_id}.blob" for blob_id in blob_ids if blob_id]
            if not blobs:
                blobs = sorted(version_folder.glob("*.blob"))
            if content_type.casefold() == "image":
                assets = []
                for item_index, item in enumerate(version_items):
                    content_data = item.get("ContentData", {}) if isinstance(item, dict) else {}
                    image_data = item.get("CommunicationContentVersionConfigImageData", {}) if isinstance(item, dict) else {}
                    file_name = str(content_data.get("FileName", ""))
                    blob_path = blobs[item_index] if item_index < len(blobs) else None
                    assets.append({
                        "file_name": file_name,
                        "blob": str(blob_path) if blob_path and blob_path.is_file() else "",
                        "format": str(image_data.get("ImageFormat", "")),
                        "resolution_dpi": image_data.get("ResolutionDPI"),
                        "width_2400dpi": image_data.get("Width2400DPI"),
                        "height_2400dpi": image_data.get("Height2400DPI"),
                    })
                node["assets"] = assets
                labels = [asset["file_name"] for asset in assets if asset["file_name"]]
                node["rendered"] = "\n".join(f"[image: {label}]" for label in labels) or f"[image: {name}]"
                return node
            self._content_stack.append(name)
            try:
                for blob_path in blobs:
                    with self._location(blob=str(blob_path)):
                        markup = html.unescape(blob_path.read_text(encoding="utf-8"))
                        unsupported = sorted(set(re.findall(r"<comms-(?!cond\b|data\b|loop\b|transform\b)([\w-]+)", markup, flags=re.IGNORECASE)))
                        for tag in unsupported:
                            self._warn(f"Unsupported comms-{tag} markup in {name}")
                        if iteration is None:
                            branches, rendered = self._markup(markup, layout_context=layout_context)
                            node["children"].extend(branches)
                        else:
                            iteration_path = str(iteration.get("Path", ""))
                            items = self.evaluator._extract_values_by_path(self.payload, iteration_path) if iteration_path else []
                            loop_node: dict[str, Any] = {
                                "kind": "loop",
                                "name": str(iteration.get("$$Id", "")),
                                "path": iteration_path,
                                "passed": bool(items),
                                "count": len(items),
                                "children": [],
                            }
                            rendered_rows: list[str] = []
                            for item_index, item in enumerate(items, start=1):
                                context = {"definition": iteration, "item": item, "index": item_index}
                                branches, row_rendered = self._markup(markup, context, layout_context)
                                loop_node["children"].append({
                                    "kind": "iteration",
                                    "name": f"row {item_index}",
                                    "passed": True,
                                    "children": branches,
                                    "rendered": _clean_text(row_rendered),
                                })
                                if row_rendered:
                                    rendered_rows.append(row_rendered)
                            node["children"].append(loop_node)
                            rendered = "\n".join(rendered_rows)
                        node["rendered"] = _clean_text("\n".join(filter(None, [node["rendered"], rendered])))
                        node.setdefault("blobs", []).append(str(blob_path))
            finally:
                self._content_stack.pop()
            if not blobs:
                self._warn(f"No content blob found for {name} version {version_name}")
        except (ValueError, OSError, StopIteration) as error:
            node["passed"] = None
            node["warning"] = str(error)
            self._warn(f"Could not resolve content {name}: {error}")
        return node

    def _layout(self, name: str, uuid: str, trail: tuple[str, ...] = ()) -> dict[str, Any]:
        with self._location(layout=name):
            return self._resolve_layout(name, uuid, trail)

    def _resolve_layout(self, name: str, uuid: str, trail: tuple[str, ...] = ()) -> dict[str, Any]:
        node: dict[str, Any] = {"kind": "layout", "name": name, "uuid": uuid, "passed": True, "children": []}
        if uuid in trail:
            node["passed"] = None
            node["warning"] = "Layout relationship cycle"
            self._warn(f"Layout relationship cycle at {name}")
            return node
        folder = self._cached_folder(self.cache_root / "layouts", name)
        paths = [path for path in folder.glob("*.json") if path.name != "document.json"]
        if len(paths) != 1:
            raise ValueError(f"Expected one layout record for {name}, found {len(paths)}")
        record = self._read_json(paths[0])
        actual_uuid = str(record.get("CommunicationLayoutConfigRec", {}).get("CommunicationLayoutConfigUuid", ""))
        if actual_uuid != uuid:
            raise ValueError(f"Layout UUID mismatch for {name}: relationship {uuid}, cache {actual_uuid}")
        node.update({"type": record.get("CommunicationLayoutConfigRec", {}).get("CommunicationLayoutConfigInfo", {}).get("LayoutType", ""), "source": str(paths[0])})
        relationships: list[tuple[int, dict[str, Any]]] = []
        for item in record.get("CommunicationLayoutLayouts", []):
            rel = item.get("CommunicationLayoutConfigCommunicationLayoutConfigRelRec", {}).get("CommunicationLayoutConfigCommunicationLayoutConfigRelInfo", {})
            relationships.append((int(rel.get("LayoutRelIndex") or 0), {"kind": "layout", "name": _label(item), "uuid": str(rel.get("RelCommunicationLayoutConfigUuid", "")), "area": str(rel.get("StyleAreaName", "")), "always": rel.get("LayoutAlwaysTriggerInd")}))
        for item in record.get("CommunicationLayoutContents", []):
            rel = item.get("CommunicationLayoutConfigCommunicationContentConfigRelRec", {}).get("CommunicationLayoutConfigCommunicationContentConfigRelInfo", {})
            relationships.append((int(rel.get("ContentRelIndex") or 0), {"kind": "content", "name": _label(item), "area": str(rel.get("StyleAreaName", "")), "always": rel.get("ContentAlwaysTriggerInd")}))
        for index, child in sorted(relationships, key=lambda pair: pair[0]):
            iteration = self._relationship_iteration(name, child["name"]) if child["kind"] == "content" else None
            if child["always"] is False:
                trigger, warning = self._relationship_condition(child["kind"], name, child["name"])
                if trigger is None:
                    self._warn(warning)
                    node["children"].append({**child, "index": index, "passed": None, "warning": warning})
                    continue
                if trigger["passed"] is not True:
                    node["children"].append({
                        **child,
                        "index": index,
                        "passed": trigger["passed"],
                        "children": [trigger],
                    })
                    continue
            resolved = (
                self._layout(child["name"], child["uuid"], (*trail, uuid))
                if child["kind"] == "layout"
                else self._content(child["name"], iteration=iteration, layout_context=name)
            )
            resolved.update({"index": index, "area": child["area"]})
            if child["always"] is False:
                resolved["children"].insert(0, trigger)
            node["children"].append(resolved)
        return node

    def _document_record(self) -> tuple[str, Path, dict[str, Any]]:
        doc_folder = self._cached_folder(self.cache_root / "documents", self.document_name)
        master_path = next(doc_folder.glob("*_master.json"))
        master = self._read_json(master_path)
        version = self._active_version(master, "CommunicationDocumentMasterVersions", "CommunicationDocumentVersionConfigRec", self.effective_date)
        version_name = str(version.get("CommunicationDocumentVersionConfigInfo", {}).get("ShortName", ""))
        version_path = doc_folder / "versions" / f"{version_name}.json"
        record = self._read_json(version_path)
        return version_name, version_path, record

    @staticmethod
    def _document_roots(record: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
        roots = []
        for item in record.get("CommunicationDocumentVersionLayouts", []):
            rel = item.get("CommunicationDocumentVersionConfigCommunicationLayoutConfigRelRec", {}).get("CommunicationDocumentVersionConfigCommunicationLayoutConfigRelInfo", {})
            layout = item.get("CommunicationLayoutConfigRec", {})
            roots.append((_label(layout.get("CommunicationLayoutConfigInfo", {})), str(layout.get("CommunicationLayoutConfigUuid", "")), rel))
        return sorted(roots, key=lambda item: int(item[2].get("LayoutRelIndex") or 0))

    def available_layouts(self) -> tuple[str, list[str]]:
        """Return root layout choices for the selected cached document version."""
        version_name, _, record = self._document_record()
        return version_name, [name for name, _, _ in self._document_roots(record) if name]

    def resolve(self, layout_name: str) -> dict[str, Any]:
        condition = str(self.at_document.get("Condition", ""))
        doc_warnings: list[str] = []
        triggered = self.evaluator._evaluate_document_condition(condition, self.payload, warnings=doc_warnings)
        self.warnings.extend(item for item in doc_warnings if item not in self.warnings)
        version_name, version_path, record = self._document_record()
        roots = self._document_roots(record)
        matches = [root for root in roots if root[0].casefold() == layout_name.casefold()]
        if len(matches) != 1:
            raise ValueError(f"Expected one root layout {layout_name!r} in {self.document_name} version {version_name}; found {len(matches)}")
        root_name, uuid, relation = matches[0]
        root = self._layout(root_name, uuid) if triggered else {"kind": "layout", "name": root_name, "uuid": uuid, "passed": False, "children": []}
        root["placement"] = relation.get("LayoutPlacement", "")
        root["index"] = relation.get("LayoutRelIndex", 0)
        return {
            "package": self.package,
            "document": self.document_name,
            "document_triggered": triggered,
            "document_version": version_name,
            "document_source": str(version_path),
            "assembly_template": str(self.template_path),
            "effective_date": self.effective_date,
            "system_fields": self.system_fields,
            "layout": root,
            "warnings": self.warnings,
        }


def format_report(result: dict[str, Any]) -> str:
    """Turn a resolver evidence tree into a concise, readable trace."""
    header = [
        f"{result['package']} / {result['document']} {result['document_version']}",
        f"Effective date: {result['effective_date']}",
        f"Document trigger: {'yes' if result['document_triggered'] else 'no'}",
        "System fields: " + ", ".join(f"{key}={value}" for key, value in result["system_fields"].items()),
        "",
    ]

    def walk(node: dict[str, Any], depth: int) -> list[str]:
        indent = "  " * depth
        status = "✓" if node.get("passed") is True else "✗" if node.get("passed") is False else "?"
        kind = node.get("kind", "item")
        if kind == "condition":
            label = f"{status} if {node.get('expression', '(unparsed)')}"
            if node.get("target_kind") == "Content":
                label += f" → {node.get('target', '')}"
        elif kind == "field":
            label = f"{status} ${node['name']} = {node.get('rendered', '')!r} ({node['path']})"
        else:
            label = f"{status} {kind} {node.get('name', '')}"
            if node.get("area"):
                label += f" [{node['area']}]"
            if node.get("version"):
                label += f" v{node['version']}"
        lines = [indent + label]
        if kind == "condition" and node.get("passed") is not True:
            operands: dict[str, list[Any]] = {}
            def gather(check: dict[str, Any]) -> None:
                for operand in check.get("operands", []):
                    operands[str(operand["name"])] = operand.get("values", [])
                for part in check.get("parts", []):
                    gather(part)
            gather(node)
            if operands:
                lines.append(indent + "  values: " + "; ".join(
                    f"{name}={values!r}" for name, values in operands.items()
                ))
        if kind == "content" and node.get("rendered"):
            lines.extend(indent + "  " + line for line in node["rendered"].splitlines())
        if node.get("warning"):
            lines.append(indent + "  " + str(node["warning"]))
        for child in node.get("children", []):
            lines.extend(walk(child, depth + 1))
        return lines

    header.extend(walk(result["layout"], 0))
    if result["warnings"]:
        header.extend(["", "Warnings:", *(f"- {warning}" for warning in result["warnings"])])
    return "\n".join(header) + "\n"
