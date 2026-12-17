"""Search the text artifacts in an OCCS CLI export without contacting Comms."""
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from html import unescape
import json
import os
from pathlib import Path
import re
from urllib.parse import unquote

from .resource_cache import RESOURCE_TYPES

CACHE_TYPES = {folder: kind for kind, _, _, folder in RESOURCE_TYPES}
CACHE_TYPES.update({'emails': 'Email', 'email-routes': 'Email Route'})
VERSION_LISTS = {
    'Chart': 'ChartVersions',
    **{kind: f'Communication{kind}MasterVersions' for kind in ('Content', 'Document', 'Package')},
}
CHART_ATTACHMENTS = {'series', 'categories', 'category-axes', 'series-axes', 'annotations'}
TEXT_EXTENSIONS = {'.json', '.blob'}


@dataclass(frozen=True)
class CacheMatch:
    kind: str
    resource: str
    version: str
    path: Path
    line_count: int
    preview: tuple[tuple[int, str], ...]
    filtered_master: bool


@dataclass
class SearchResult:
    matches: list[CacheMatch] = field(default_factory=list)
    scanned: int = 0
    skipped: int = 0


def _is_link(path):
    return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()


def _version_key(version):
    name = version.casefold()
    parts = re.split(r'(\d+)', re.sub(r'^v(?=\d)', '', name))
    return tuple(int(part) if index % 2 else part for index, part in enumerate(parts)), name


def _version_id(entry, kind):
    # Chart exports store dependent artifacts alongside the version JSON files.
    # Those directories carry no version identifier.
    if kind == 'Chart' and entry.name in CHART_ATTACHMENTS:
        return ''
    if entry.is_dir():
        return entry.name
    if entry.suffix.lower() == '.json':
        return re.sub(r'_expanded$', '', entry.stem, flags=re.IGNORECASE)
    return ''


def _files(directory, on_error, cancelled, *, exclude=()):
    for folder, dirs, files in os.walk(directory, onerror=on_error):
        if cancelled():
            return
        folder = Path(folder)
        dirs[:] = sorted(name for name in dirs
                         if (folder != directory or name not in exclude) and not _is_link(folder / name))
        for name in sorted(files):
            path = folder / name
            if path.suffix.lower() in TEXT_EXTENSIONS and not _is_link(path) and path.is_file():
                yield path


def _resource_files(resource, kind, latest_only, on_error, cancelled):
    versions_dir = resource / 'versions'
    entries = []
    try:
        if not _is_link(versions_dir) and versions_dir.is_dir():
            entries = sorted(path for path in versions_dir.iterdir() if not _is_link(path))
    except OSError as error:
        on_error(error)
    versions = [(path, _version_id(path, kind)) for path in entries]
    latest = max((version for _, version in versions if version),
                 key=lambda version: _version_key(unquote(version)), default='')
    for path in _files(resource, on_error, cancelled, exclude=('versions',)):
        master = kind in VERSION_LISTS and path.parent == resource and path.name.lower().endswith('_master.json')
        yield path, '', unquote(latest) if latest_only and master else None
    for path, version in versions:
        if cancelled():
            return
        if latest_only and (not version or version != latest):
            continue
        if path.is_dir():
            for file in _files(path, on_error, cancelled):
                yield file, unquote(version), None
        elif path.suffix.lower() in TEXT_EXTENSIONS and path.is_file():
            yield path, unquote(version), None


def _master_lines(source, kind, version):
    """Keep only the selected cached version from a master's version list."""
    payload = json.load(source)
    key = VERSION_LISTS[kind]
    if not isinstance(payload, dict):
        raise ValueError('Expected a master record')
    if key not in payload:
        source.seek(0)
        return source, False
    collection = payload[key]
    rows = collection.get('Items') if isinstance(collection, dict) else collection
    if not isinstance(rows, list):
        raise ValueError('Expected a master version list')
    prefix = 'Chart' if kind == 'Chart' else f'Communication{kind}'
    names = []
    for row in rows:
        record = row.get(f'{prefix}VersionConfigRec', row)
        info = record.get(f'{prefix}VersionConfigInfo') or {}
        names.append(str(info.get('ShortName') or record.get(f'{prefix}VersionConfigUuid') or ''))
    # Some partial caches have only a master. Its highest version is still searchable.
    version = version or max(filter(None, names), key=_version_key, default='')
    selected = [row for row, name in zip(rows, names) if version and name == version]
    if isinstance(collection, dict):
        collection['Items'] = selected
    else:
        payload[key] = selected
    return json.dumps(payload, ensure_ascii=False, indent=2).split('\n'), True


def _match_lines(lines, pattern, cancelled):
    count, preview = 0, []
    for number, line in enumerate(lines, 1):
        if cancelled():
            break
        if '\0' in line:
            raise ValueError('Binary file')
        match = pattern.search(line)
        if match:
            count += 1
            if len(preview) < 5:
                # Measure the match position in the decoded preview before clipping.
                offset = len(unescape(line[:match.start()]))
                start = max(0, offset - 50)
                excerpt = unescape(line.rstrip('\r\n'))
                end = min(len(excerpt), start + 240)
                preview.append((number, ('…' if start else '') + excerpt[start:end] + ('…' if end < len(excerpt) else '')))
    return count, tuple(preview)


def search_cache(cache, query, *, kind=None, name_pattern='', latest_only=True, case_sensitive=False,
                 whole_words=False, blobs_only=False, cancelled=lambda: False):
    """Return one row per matching file, including the first five matching lines."""
    if not query.strip():
        raise ValueError('Enter text to search for.')
    cache = Path(cache).expanduser().resolve()
    if not cache.is_dir():
        raise ValueError(f'Comms cache folder does not exist: {cache}')

    expression = re.escape(query)
    if whole_words:
        expression = rf'(?<!\w){expression}(?!\w)'
    pattern = re.compile(expression, 0 if case_sensitive else re.IGNORECASE)
    name_pattern = name_pattern.strip().casefold()
    result = SearchResult()

    def skip(_error):
        result.skipped += 1

    def scan(path, category, resource, version, master_version):
        if cancelled() or (blobs_only and path.suffix.lower() != '.blob'):
            return
        try:
            with path.open('r', encoding='utf-8-sig') as source:
                lines, filtered = (source, False) if master_version is None else _master_lines(source, category, master_version)
                count, preview = _match_lines(lines, pattern, cancelled)
        except (OSError, ValueError, AttributeError, RecursionError) as error:
            skip(error)
            return
        result.scanned += 1
        if count and not cancelled():
            result.matches.append(CacheMatch(category, resource, version, path.relative_to(cache), count, preview, filtered))

    for folder, category in sorted(CACHE_TYPES.items()):
        if cancelled():
            break
        if kind is not None and kind != category:
            continue
        root = cache / folder
        try:
            entries = sorted(root.iterdir()) if root.is_dir() and not _is_link(root) else []
        except OSError as error:
            skip(error)
            continue
        for entry in entries:
            if cancelled():
                return result
            if _is_link(entry):
                continue
            is_resource_folder = entry.is_dir()
            resource = unquote(entry.name if is_resource_folder else entry.stem)
            if name_pattern and not fnmatchcase(resource.casefold(), name_pattern):
                continue
            if is_resource_folder:
                for path, version, master_version in _resource_files(entry, category, latest_only, skip, cancelled):
                    scan(path, category, resource, version, master_version)
            elif entry.suffix.lower() in TEXT_EXTENSIONS and entry.is_file():
                scan(entry, category, resource, '', None)
    return result
