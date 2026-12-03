"""Local, per-file package recognition and reviewable input rename plans.

Profiles are explicit snapshots of recognition/naming rules and saved clause sources;
the open workspace package is never consulted.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

from .diagnostics import ConditionDiagnostics
from .session import embedded_clauses, read_json

LABELS = {
    'Amended': 'AMENDED', 'AutoAdjusted': 'AUTO-ADJUSTED', 'Complex': 'COMPLEX',
    'Copy': 'COPY', 'Copy_Simple': 'SIMPLE-COPY', 'Estimated': 'ESTIMATED',
    'EVTOU': 'EV-TOU', 'Final': 'FINAL', 'FIT': 'E-FIT', 'HVSDR': 'HVSDR',
    'LoadProfile': 'LOAD-PROFILE', 'ManualAdj': 'MANUAL-ADJUSTMENT',
    'ManualBackcharge': 'MANUAL-BACKCHARGE', 'MasterSubMeters': 'MASTER-SUBMETERS',
    'MeterOverflow': 'METER-OVERFLOW', 'MinChg': 'MIN-CHARGE',
    'MinChgSmAmt': 'SMALL-AMOUNT', 'RegCycBlock': 'CYCLIC-BLOCK',
    'RegCycFlat': 'CYCLIC-FLAT', 'Registered': 'REGISTERED',
    'RegProrate': 'PRORATED', 'waterHeater': 'WATER-HEATER',
    'Manual': 'MANUAL', 'RegCyclic': 'CYCLIC',
}


def blank_profile():
    return {'name': '', 'package': '', 'recognition': '', 'clause_source': '',
            'tariff_path': '', 'language_path': '', 'scenario_prefix': 'Scn_',
            'scenario_labels': {},
            'language_labels': {'ENGLISH': 'EN', 'CHINESE': 'ZH', 'EN': 'EN', 'ZH': 'ZH'},
            'generated_path': '', 'tariff_label': '', 'static_scenario': '',
            'allow_multiple_tariffs': False, 'fit_scenario': False}


def default_profiles():
    """CLP examples retained for existing integrations; new UI profiles start blank."""
    common = blank_profile()
    common.update(scenario_labels=LABELS, fit_scenario=True)
    return [dict(copy.deepcopy(common), name='CLP_bills', package='CLP_bills',
                 recognition='$.billPrint empty false', tariff_path='$..rateSched',
                 language_path='$.billPrint.billDetails.cmElements.billLanguagePreference'),
            dict(copy.deepcopy(common), name='CLP_statements', package='CLP_statements',
                 recognition='$.statementPrint empty false',
                 tariff_path='$.statementPrint.childBillRecords.billRecord[*].tariff',
                 language_path='$.statementPrint.statementDetails.billLanguagePreference',
                 tariff_label='STATEMENT', static_scenario='MULTI-TARIFF',
                 allow_multiple_tariffs=True, fit_scenario=False)]


def token(value):
    value = re.sub(r'([a-z])([A-Z])', r'\1-\2', str(value))
    return re.sub(r'[^A-Za-z0-9+-]+', '-', value).strip('-').upper()


def validate_profiles(profiles):
    if not isinstance(profiles, list) or not profiles:
        raise ValueError('Add at least one package profile.')
    names = set()
    for p in profiles:
        if not isinstance(p, dict):
            raise ValueError('Each profile must be an object.')
        for key in ('name', 'recognition', 'tariff_path', 'language_path'):
            if not isinstance(p.get(key), str) or not p[key].strip():
                raise ValueError(f'Each profile needs {key}.')
        if p['name'].casefold() in names:
            raise ValueError('Profile names must be unique; multiple profiles may use the same package.')
        names.add(p['name'].casefold())
        for key in ('package', 'clause_source', 'scenario_prefix', 'static_scenario', 'tariff_label', 'generated_path'):
            if key in p and not isinstance(p[key], str):
                raise ValueError(f'{p["name"]}: {key} must be text.')
        for key in ('scenario_labels', 'language_labels'):
            if not isinstance(p.get(key, {}), dict) or any(not isinstance(v, str) for v in p.get(key, {}).values()):
                raise ValueError(f'{p["name"]}: {key} must map names to text.')
        for key in ('allow_multiple_tariffs', 'fit_scenario'):
            if key in p and not isinstance(p[key], bool):
                raise ValueError(f'{p["name"]}: {key} must be true or false.')
        e = ConditionDiagnostics()
        issues = e._condition_path_syntax_issues(p['recognition'])
        if issues:
            raise ValueError(f'{p["name"]}: ' + '; '.join(issues))


def values(evaluator, payload, path):
    if not path:
        return []
    found = evaluator._evaluate_condition_operand(payload, path)
    return sorted({str(v).strip() for v in found if isinstance(v, (str, int, float)) and str(v).strip()})


def load_rules(profile):
    if not profile.get('clause_source'):
        if profile.get('static_scenario'):
            return [], ''
        raise ValueError('Browse / Locate a downloaded AT JSON for this package profile.')
    source = Path(profile['clause_source']).expanduser()
    raw = source.read_bytes()
    payload = read_json(source)
    clauses, _ = embedded_clauses(payload)
    if not clauses and isinstance(payload, dict):
        clauses = payload.get('clause_library', [])
    if not isinstance(clauses, list) or not clauses:
        raise ValueError('The selected AT JSON has no clause library.')
    e = ConditionDiagnostics()
    result = []
    for c in clauses:
        name = c.get('name', '')
        if name.startswith(profile.get('scenario_prefix', 'Scn_')) and not name.endswith('_isNot'):
            result.append((name, e._resolve_clause_expression_by_name_from_entries(clauses, name)))
    if not result and not profile.get('static_scenario'):
        raise ValueError('No positive scenario clauses found in the configured source.')
    return result, hashlib.sha256(raw).hexdigest()


def classify(path, profiles, rules):
    path = Path(path).absolute()
    row = {'source': str(path), 'proposed': '', 'package': '', 'tariffs': [], 'scenarios': [],
           'language': '', 'matches': [], 'notes': [], 'status': 'Error', 'duplicate_of': ''}
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError('Select regular files, not symbolic links.')
        raw = path.read_bytes()
        row.update(sha256=hashlib.sha256(raw).hexdigest(), mtime_ns=path.stat().st_mtime_ns)
        payload = read_json(path)
        e = ConditionDiagnostics()
        matched = []
        for p in profiles:
            warnings = []
            passed = e._evaluate_document_condition(p['recognition'], payload, warnings=warnings)
            if warnings:
                raise ValueError(f'{p["name"]} recognition: ' + '; '.join(warnings))
            if passed:
                matched.append(p)
        if len(matched) != 1:
            row['status'] = 'Unresolved'
            raise ValueError('Multiple packages match: ' + ', '.join(p['name'] for p in matched)
                             if matched else 'No package profile matches this file.')
        p = matched[0]
        row['package'] = p.get('package') or p['name']
        row['profile_name'] = p['name']
        rule_set = rules[p['name']]
        if isinstance(rule_set, str):
            raise ValueError(rule_set)
        clauses, source_hash = rule_set
        row['profile'] = copy.deepcopy(p)
        row['clause_source_sha256'] = source_hash
        tariffs = values(e, payload, p['tariff_path'])
        fit = p.get('fit_scenario', False) and ('E-FIT' in tariffs or 'E-FIT' in values(e, payload, '$..saType'))
        row['tariffs'] = tariffs
        base = [v for v in tariffs if not (p.get('fit_scenario', False) and v == 'E-FIT')]
        language = values(e, payload, p['language_path'])
        if len(language) != 1:
            raise ValueError('Language is missing or has multiple values.')
        language = p.get('language_labels', {}).get(language[0], '')
        if not token(language):
            raise ValueError('Language has no configured filename label.')
        row['language'] = token(language)
        scenarios = []
        for name, expression in clauses:
            warnings = []
            if e._evaluate_document_condition(expression, payload, warnings=warnings):
                row['matches'].append(name)
                key = name.removeprefix(p.get('scenario_prefix', 'Scn_')).removesuffix('_is')
                label = p.get('scenario_labels', {}).get(key, key)
                if key == 'FIT' and p.get('fit_scenario', False) and key not in p.get('scenario_labels', {}):
                    label = 'E-FIT'
                scenarios.append(label)
            if warnings:
                raise ValueError(name + ': ' + '; '.join(warnings))
        if 'CYCLIC' in scenarios and 'CYCLIC-BLOCK' in scenarios:
            scenarios.remove('CYCLIC-BLOCK')
        if 'MANUAL' in scenarios and any(v in scenarios for v in ('MANUAL-ADJUSTMENT', 'MANUAL-BACKCHARGE')):
            scenarios.remove('MANUAL')
        if fit:
            if 'E-FIT' not in scenarios:
                row['notes'].append('E-FIT data present; the FIT scenario clause did not match.')
            scenarios.append('E-FIT')
        if p.get('static_scenario'):
            scenarios.append(p['static_scenario'])
        row['scenarios'] = sorted({token(v) for v in scenarios if token(v)})
        tariff = token(p.get('tariff_label', '')) or '+'.join(sorted({token(v) for v in base}))
        if not tariff:
            raise ValueError('No base tariff found.')
        row['status'] = 'Ready'
        if len(base) > 1 and not p.get('allow_multiple_tariffs', False):
            row['status'] = 'Review'
            row['notes'].append('Multiple distinct base tariffs. Review the combined name.')
        if not row['scenarios']:
            row['status'] = 'Review'
            row['scenarios'] = ['UNCLASSIFIED']
            row['notes'].append('No scenario clause matched. Edit the proposed name before selecting this file.')
        timestamp = datetime.fromtimestamp(row['mtime_ns'] / 1_000_000_000).astimezone()
        row['date_source'] = 'File modification time (' + str(timestamp.tzinfo) + ')'
        if p.get('generated_path'):
            dates = values(e, payload, p['generated_path'])
            if len(dates) != 1:
                raise ValueError('Configured generation timestamp is missing or ambiguous.')
            timestamp = datetime.fromisoformat(dates[0].replace('Z', '+00:00'))
            # Keep the recorded calendar date; timestamps without offsets are not silently reinterpreted.
            row['date_source'] = 'Generation field: ' + p['generated_path']
        row['date'] = timestamp.strftime('%d%m%y')
        row['time'] = timestamp.strftime('%H%M%S')
        row['proposed'] = '_'.join([tariff, *row['scenarios'], row['language'], row['date']]) + '.json'
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
        if row['status'] != 'Unresolved':
            row['status'] = 'Error'
        row['notes'].append(str(error))
    return row


def plan_files(paths, profiles, *, deduplicate=True):
    validate_profiles(profiles)
    profiles = copy.deepcopy(profiles)
    rules = {}
    for p in profiles:
        try:
            rules[p['name']] = load_rules(p)
        except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
            rules[p['name']] = str(error)
    rows = [classify(p, profiles, rules) for p in sorted({str(Path(p).absolute()) for p in paths})]
    seen = {}
    for row in rows:
        digest = row.get('sha256')
        if digest and deduplicate:
            if digest in seen:
                row['duplicate_of'] = seen[digest]
                if row['status'] == 'Ready':
                    row.update(status='Duplicate', proposed='')
                    row['notes'].append('Identical bytes; move this copy to the run backup folder.')
                else:
                    row['notes'].append('Identical copy found; resolve classification before archiving it.')
            else:
                seen[digest] = row['source']
    counts = Counter(row['proposed'].casefold() for row in rows if row['proposed'])
    reserved = set()
    for row in rows:
        name = row['proposed']
        if not name:
            continue
        if counts[name.casefold()] > 1:
            name = name[:-5] + '_' + row['time'] + '.json'
        target = Path(row['source']).with_name(name)
        if str(target).casefold() in reserved or (target.exists() and target != Path(row['source'])):
            name = name[:-5] + '_' + row['sha256'][:10] + '.json'
            target = target.with_name(name)
        if str(target).casefold() in reserved or (target.exists() and target != Path(row['source'])):
            row['status'] = 'Error'
            row['notes'].append('Destination already exists; edit the name and scan again.')
        reserved.add(str(target).casefold())
        row['proposed'] = name
    return rows


def validate_filename(name):
    if (not name or name != Path(name).name or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or not name.lower().endswith('.json') or len(name.encode('utf-8')) > 240
            or name.startswith('.') or name.rstrip(' .') != name):
        raise ValueError('Use a plain .json filename, at most 240 bytes, without path separators or reserved characters.')
    if name.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        raise ValueError('This filename is reserved on Windows.')


def apply_plan(rows):
    """Apply explicitly selected rows with no overwrites; archive duplicates and log recovery paths."""
    if not rows:
        raise ValueError('Select at least one file from the preview.')
    rows = copy.deepcopy(rows)
    sources, targets = set(), set()
    for row in rows:
        if row['status'] not in ('Ready', 'Review', 'Duplicate'):
            raise ValueError('Unresolved or invalid files must be rescanned after fixing their profiles.')
        src = Path(row['source'])
        if str(src).casefold() in sources:
            raise ValueError('A source file was selected more than once.')
        sources.add(str(src).casefold())
        if src.is_symlink() or hashlib.sha256(src.read_bytes()).hexdigest() != row['sha256'] or src.stat().st_mtime_ns != row['mtime_ns']:
            raise ValueError(f'{src.name} changed since the preview. Scan again.')
        if row['status'] == 'Duplicate':
            keeper = Path(row['duplicate_of'])
            if keeper.is_symlink() or keeper.read_bytes() != src.read_bytes():
                raise ValueError('The retained duplicate changed. Scan again.')
        else:
            validate_filename(row['proposed'])
            dst = src.with_name(row['proposed'])
            if str(dst).casefold() in targets or (dst != src and dst.exists()):
                raise ValueError('A destination already exists or is repeated. Edit the proposed names.')
            targets.add(str(dst).casefold())
    run = '.atool-identify-' + datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:8]
    backup = Path(rows[0]['source']).parent / run
    backup.mkdir()
    manifest = backup / 'manifest.json'
    moves = []
    for i, row in enumerate(rows):
        src = Path(row['source'])
        dst = (src.parent / run / f'duplicate-{i}-{row["sha256"][:12]}.json' if row['status'] == 'Duplicate'
               else src.with_name(row['proposed']))
        row['destination'] = str(dst)
    record = {'schema': 'atool-file-identification/v1', 'status': 'prepared', 'files': rows}
    manifest.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    try:
        for row in rows:
            src, dst = Path(row['source']), Path(row['destination'])
            if src == dst:
                continue
            dst.parent.mkdir(exist_ok=True)
            # link() refuses an existing destination, including a file created after preflight.
            os.link(src, dst)
            try:
                src.unlink()
            except OSError:
                dst.unlink()
                raise
            moves.append((src, dst))
        for row in rows:
            dst = Path(row['destination'])
            if hashlib.sha256(dst.read_bytes()).hexdigest() != row['sha256'] or dst.stat().st_mtime_ns != row['mtime_ns']:
                raise ValueError('Post-rename verification failed.')
        record['status'] = 'complete'
        manifest.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    except Exception as error:
        recovery_errors = []
        for src, dst in reversed(moves):
            try:
                os.link(dst, src)
                dst.unlink()
            except OSError as recovery_error:
                recovery_errors.append(str(recovery_error))
        record.update(status='recovery-required' if recovery_errors else 'rolled-back', error=str(error), recovery_errors=recovery_errors)
        manifest.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        raise ValueError(f'Rename failed: {error}. Recovery record: {manifest}') from error
    return manifest
