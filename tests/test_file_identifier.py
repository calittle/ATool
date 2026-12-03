"""Mixed-package classification and filesystem transaction integrity."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atool_qt.file_identifier import apply_plan, default_profiles, plan_files


class FileIdentifierTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.clauses = [
            {'name': 'Flag', 'expression': '@.billPrint.cyclic == true'},
            {'name': 'Scn_RegCyclic_is', 'expression': 'CLAUSE{Flag}'},
            {'name': 'Scn_FIT_is', 'expression': '@.billPrint.fitFlag == true'},
            {'name': 'Scn_Manual_isNot', 'expression': '@.missing empty true'},
        ]
        self.template = self.root / 'template.json'
        self.template.write_text(json.dumps({'Meta': {'clause_library': self.clauses}}))
        self.profiles = default_profiles()
        self.profiles[0]['clause_source'] = str(self.template)

    def bill(self, name='bill.json', rates=('E-RES',), **extras):
        payload = {'billPrint': {'cyclic': True, 'billDetails': {'cmElements': {'billLanguagePreference': 'CHINESE'}},
                                 'rates': [{'rateSched': v} for v in rates], **extras}}
        return self.write(name, payload)

    def write(self, name, payload):
        path = self.root / name
        path.write_text(json.dumps(payload))
        os.utime(path, (1796295600, 1796295600))
        return path

    def statement(self):
        return self.write('statement.json', {'statementPrint': {
            'statementDetails': {'billLanguagePreference': 'ENGLISH'},
            'childBillRecords': {'billRecord': [{'tariff': 'BULK'}, {'tariff': 'Non-RT'}]}}})

    def test_mixed_packages_use_separate_rules_and_preserve_fit_even_when_clause_fails(self):
        paths = [self.bill(rates=('E-RES', 'E-RES', 'E-FIT')), self.statement()]
        rows = plan_files(paths, self.profiles)
        bill, statement = rows
        self.assertEqual('CLP_bills', bill['package'])
        self.assertEqual(['CYCLIC', 'E-FIT'], bill['scenarios'])
        self.assertEqual(['Scn_RegCyclic_is'], bill['matches'])
        self.assertTrue(bill['proposed'].startswith('E-RES_CYCLIC_E-FIT_ZH_'))
        self.assertIn('did not match', ' '.join(bill['notes']))
        self.assertEqual('Ready', bill['status'])
        self.assertEqual('CLP_statements', statement['package'])
        self.assertEqual('Ready', statement['status'])
        self.assertTrue(statement['proposed'].startswith('STATEMENT_MULTI-TARIFF_EN_'))

    def test_conflicting_unknown_and_malformed_data_cannot_apply(self):
        paths = [self.write('unknown.json', {'other': 1}), self.write('invalid.json', {})]
        paths[1].write_text('{invalid')
        profiles = copy.deepcopy(self.profiles)
        alternate = copy.deepcopy(profiles[0])
        alternate['name'] = 'Another bill package'
        profiles.append(alternate)
        paths.append(self.bill())
        rows = plan_files(paths, profiles)
        self.assertEqual({'Unresolved', 'Error'}, {r['status'] for r in rows})
        self.assertTrue(any('Multiple packages match' in ' '.join(r['notes']) for r in rows))
        for row in rows:
            with self.assertRaises(ValueError):
                apply_plan([row])

    def test_identical_unknown_files_stay_flagged_instead_of_being_auto_selected(self):
        a = self.write('unknown-a.json', {'other': 1})
        b = self.write('unknown-b.json', {'other': 1})
        rows = plan_files([a, b], self.profiles)
        self.assertEqual(['Unresolved', 'Unresolved'], [r['status'] for r in rows])
        self.assertEqual(str(a), rows[1]['duplicate_of'])

    def test_profiles_for_same_package_use_their_own_recognition_and_identifiers(self):
        first = dict(self.profiles[0], name='Residential inputs', recognition='$.billPrint empty false')
        second = dict(self.profiles[0], name='Other inputs', recognition='$.invoice empty false',
                      tariff_path='$.invoice.plan', language_path='$.invoice.language',
                      static_scenario='INVOICE')
        rows = plan_files([self.bill(), self.write('invoice.json', {'invoice': {'plan': 'CUSTOM', 'language': 'ENGLISH'}})],
                          [first, second])
        self.assertEqual(['CLP_bills', 'CLP_bills'], [r['package'] for r in rows])
        self.assertEqual(['Residential inputs', 'Other inputs'], [r['profile_name'] for r in rows])
        self.assertTrue(rows[1]['proposed'].startswith('CUSTOM_INVOICE_EN_'))
        self.assertTrue(all(r['status'] == 'Ready' for r in rows))

    def test_missing_source_only_blocks_the_matching_package(self):
        self.profiles[0]['clause_source'] = ''
        rows = plan_files([self.bill(), self.statement()], self.profiles)
        self.assertEqual(['Error', 'Ready'], [r['status'] for r in rows])

    def test_mixed_base_tariffs_and_unclassified_scenarios_require_review(self):
        rows = plan_files([self.bill(rates=('E-RES', 'E-LPT'))], self.profiles)
        self.assertEqual('Review', rows[0]['status'])
        self.assertTrue(rows[0]['proposed'].startswith('E-LPT+E-RES_'))
        rows = plan_files([self.bill(cyclic=False)], self.profiles)
        self.assertEqual('Review', rows[0]['status'])
        self.assertIn('UNCLASSIFIED', rows[0]['proposed'])

    def test_collision_same_second_uses_hash_and_rerun_is_stable(self):
        a, b = self.bill('a.json', distinct=1), self.bill('b.json', distinct=2)
        rows = plan_files([a, b], self.profiles)
        self.assertNotEqual(rows[0]['proposed'], rows[1]['proposed'])
        self.assertEqual(6, len(Path(rows[0]['proposed']).stem.split('_')[-1]))
        apply_plan(rows)
        again = plan_files([self.root / r['proposed'] for r in rows], self.profiles)
        self.assertEqual({r['proposed'] for r in rows}, {r['proposed'] for r in again})

    def test_deduplicate_archives_and_manifest_preserves_recovery_evidence(self):
        a = self.bill('a.json')
        b = self.root / 'b.json'
        b.write_bytes(a.read_bytes())
        before = a.read_bytes()
        rows = plan_files([a, b], self.profiles)
        self.assertEqual(['Ready', 'Duplicate'], [r['status'] for r in rows])
        manifest = apply_plan(rows)
        record = json.loads(manifest.read_text())
        self.assertEqual('complete', record['status'])
        for row in record['files']:
            dst = Path(row['destination'])
            self.assertEqual(before, dst.read_bytes())
            self.assertEqual(row['mtime_ns'], dst.stat().st_mtime_ns)
        self.assertFalse(a.exists())
        self.assertFalse(b.exists())
        self.assertEqual(1, len(list(self.root.glob('*.json'))) - 1)  # plus template
        self.assertEqual(2, len(plan_files([Path(r['destination']) for r in record['files']], self.profiles, deduplicate=False)))

    def test_changed_source_or_keeper_rejected_before_mutation(self):
        a = self.bill('a.json')
        b = self.root / 'b.json'
        b.write_bytes(a.read_bytes())
        rows = plan_files([a, b], self.profiles)
        a.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'changed'):
            apply_plan(rows)
        with self.assertRaisesRegex(ValueError, 'changed'):
            apply_plan([rows[1]])
        self.assertTrue(b.exists())
        self.assertFalse(list(self.root.glob('.atool-identify-*')))

    def test_existing_destinations_and_unsafe_edited_names_are_rejected(self):
        row = plan_files([self.bill()], self.profiles)[0]
        for name in ('../escape.json', 'CON.json', 'unsafe?.json'):
            with self.assertRaises(ValueError):
                apply_plan([dict(row, proposed=name)])
        occupied = self.root / row['proposed']
        occupied.write_text('occupied')
        with self.assertRaisesRegex(ValueError, 'destination'):
            apply_plan([row])
        self.assertEqual('occupied', occupied.read_text())

    def test_failed_second_move_rolls_back_first_and_records_failure(self):
        a, b = self.bill('a.json', distinct=1), self.bill('b.json', distinct=2)
        rows = plan_files([a, b], self.profiles)
        real_link = os.link
        calls = []
        def link(source, target):
            calls.append(str(target))
            if len(calls) == 2:
                raise OSError('simulated destination failure')
            return real_link(source, target)
        with patch('atool_qt.file_identifier.os.link', side_effect=link):
            with self.assertRaisesRegex(ValueError, 'Recovery record'):
                apply_plan(rows)
        self.assertTrue(a.exists() and b.exists())
        self.assertTrue(all(not (self.root / row['proposed']).exists() for row in rows))
        manifest = next(self.root.glob('.atool-identify-*/manifest.json'))
        self.assertEqual('rolled-back', json.loads(manifest.read_text())['status'])

    def test_generation_field_overrides_mtime_and_missing_date_is_flagged(self):
        self.profiles[0]['generated_path'] = '$.billPrint.generatedAt'
        row = plan_files([self.bill(generatedAt='2026-11-23T23:59:00+08:00')], self.profiles)[0]
        self.assertEqual('231126', row['date'])
        self.assertEqual('235900', row['time'])
        self.assertEqual('Error', plan_files([self.bill()], self.profiles)[0]['status'])

    def test_bad_clause_reference_is_an_error_not_a_silent_scenario_omission(self):
        self.template.write_text(json.dumps({'clause_library': [
            {'name': 'Scn_Broken_is', 'expression': 'CLAUSE{Missing}'}]}))
        row = plan_files([self.bill()], self.profiles)[0]
        self.assertEqual('Error', row['status'])
        self.assertIn('Unknown clause', ' '.join(row['notes']))
