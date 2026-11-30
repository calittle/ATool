"""Validation locations must be useful in the managers, not just JSON offsets."""
import unittest
from types import SimpleNamespace

from atool_qt.validation_context import validation_context


class ValidationContextTests(unittest.TestCase):
    def session(self, payload=None, clauses=None):
        return SimpleNamespace(payload=payload or {}, clauses=clauses or [])

    def test_named_document_and_nested_iteration_field(self):
        session = self.session({'Documents': [{'$$Id': 'Invoice', 'Condition': '$[?(@.rows[*])]',
            'Layouts': [{'$$Id': 'Main', 'Contents': [{'$$Id': 'Charges', 'Iteration': {
                'Name': 'ChargeRows', 'Fields': [{'Name': 'DC67', 'Path': '$.quantities[*]'}]}}]}]}]})
        label, expression = validation_context(session, '$.Documents[0].Condition')
        self.assertEqual('Document Manager → Document "Invoice" → Condition', label)
        self.assertEqual('$[?(@.rows[*])]', expression)
        label, expression = validation_context(session, '$.Documents[0].Layouts[0].Contents[0].Iteration.Fields[0].Path')
        self.assertEqual('Layout Manager → Document "Invoice" → Layout "Main" → Content "Charges"'
                         ' → Iterator "ChargeRows" → Field "DC67" → Path', label)
        self.assertEqual('$.quantities[*]', expression)

    def test_fields_and_live_clause_library(self):
        session = self.session({'Fields': [{'Name': 'DC67', 'Path': '$.values[*]'}]},
                               [{'name': 'HasCharges', 'expression': '@.rows[*]'}])
        self.assertEqual(('Field Manager → Field "DC67" → Field path', '$.values[*]'),
                         validation_context(session, '$.Fields[0].Path'))
        self.assertEqual(('Clause Manager → Clause "HasCharges" → Expression', '@.rows[*]'),
                         validation_context(session, '$.clause_library[0].expression'))

    def test_unnamed_and_duplicate_siblings_have_distinct_locations(self):
        session = self.session({'Documents': [{'$$Id': 'Invoice', 'Layouts': [
            {'Name': 'Repeated', 'Path': '$.a'}, {'Name': 'Repeated', 'Path': '$.b'},
            {'Descr': 'Totals area', 'Contents': [{'Condition': '$[?(@.total > 0)]'}]}]}]})
        first = validation_context(session, '$.Documents[0].Layouts[0].Path')[0]
        second = validation_context(session, '$.Documents[0].Layouts[1].Path')[0]
        self.assertIn('Layout "Repeated" (item 1)', first)
        self.assertIn('Layout "Repeated" (item 2)', second)
        label, expression = validation_context(session, '$.Documents[0].Layouts[2].Contents[0].Condition')
        self.assertIn('Layout 3 (unnamed) — Totals area → Content 1 (unnamed)', label)
        self.assertEqual('$[?(@.total > 0)]', expression)

    def test_stale_or_nonpackage_sources_remain_safe(self):
        session = self.session({'Fields': [{'Name': 'DC67', 'Path': '$.a'}]})
        for source in ('$.Fields[99].Path', '$.Documents[5].Condition', 'Data Manager search', 'Invalid Condition'):
            self.assertEqual((source, ''), validation_context(session, source))
        self.assertEqual(('$.Fields[0].Path', ''), validation_context(None, '$.Fields[0].Path'))

    def test_names_with_quotes_are_not_confused_with_structure(self):
        session = self.session({'Fields': [{'Name': 'Value "quoted" [1]', 'Path': '$.a'}]})
        label, _ = validation_context(session, '$.Fields[0].Path')
        self.assertIn('Field "Value \\"quoted\\" [1]"', label)
