"""Translate internal validation locations into the names shown in managers."""
import json
import re


KINDS = {'documents': 'Document', 'layouts': 'Layout', 'contents': 'Content',
         'content': 'Content', 'fields': 'Field', 'iteration': 'Iterator',
         'clause_library': 'Clause'}


def _name(record):
    if not isinstance(record, dict):
        return ''
    return next((str(record[key]).strip() for key in ('$$Id', 'Name', 'name', 'Id')
                 if record.get(key) is not None and str(record[key]).strip()), '')


def validation_context(session, source):
    """Return a human navigation label and the current authored expression.

    Numeric positions are a last resort for unnamed or duplicate siblings;
    internal JSON locations remain stable keys, separate from presentation.
    """
    if session is None or not source.startswith('$.'):
        return source, ''
    value = dict(session.payload, clause_library=session.clauses)
    parts = []
    collection = ''
    for token in re.finditer(r'\.([^.[\]]+)|\[(\d+)\]', source[1:]):
        key, index = token.groups()
        if key is not None:
            if not isinstance(value, dict) or key not in value:
                return source, ''
            value = value[key]
            collection = key
            kind = KINDS.get(key.lower())
            if kind and isinstance(value, dict):
                name = _name(value)
                parts.append(f'{kind} {json.dumps(name, ensure_ascii=False)}' if name else kind)
        else:
            position = int(index)
            if not isinstance(value, list) or position >= len(value):
                return source, ''
            siblings, value = value, value[position]
            kind = KINDS.get(collection.lower(), collection)
            name = _name(value)
            if name:
                label = f'{kind} {json.dumps(name, ensure_ascii=False)}'
                if sum(_name(item) == name for item in siblings) > 1:
                    label += f' (item {position + 1})'
            else:
                label = f'{kind} {position + 1} (unnamed)'
                if isinstance(value, dict) and value.get('Descr'):
                    label += f' — {str(value["Descr"]).strip()[:100]}'
            parts.append(label)
    if not parts or not isinstance(value, str):
        return source, value if isinstance(value, str) else ''
    manager = ('Layout Manager' if any(part.startswith(('Layout ', 'Content ', 'Iterator')) for part in parts)
               else 'Document Manager' if parts[0].startswith('Document ')
               else 'Clause Manager' if parts[0].startswith('Clause ') else 'Field Manager')
    property_name = {'Path': 'Field path' if manager == 'Field Manager' else 'Path',
                     'Condition': 'Condition', 'expression': 'Expression'}.get(collection, collection)
    return ' → '.join([manager, *parts, property_name]), value
