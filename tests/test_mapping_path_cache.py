"""Reuse shared JSONPath work within a mapping run without changing results."""
import unittest
from unittest.mock import patch

from atool_core.condition_evaluator import ConditionEvaluator
from atool_qt.session import PackageSession


class MappingPathCacheTests(unittest.TestCase):
    def test_filter_syntax_is_parsed_once_but_each_row_is_evaluated(self):
        ConditionEvaluator._condition_structure.cache_clear()
        evaluator = ConditionEvaluator()
        expression = '@.cache_test_flag == true'
        with patch.object(ConditionEvaluator, '_split_top_level_operator',
                          wraps=ConditionEvaluator._split_top_level_operator) as split:
            results = [evaluator._evaluate_condition_expression(expression, {'cache_test_flag': flag})
                       for flag in (True, False, True, False)]
        self.assertEqual(results, [True, False, True, False])
        self.assertEqual(split.call_count, 2)  # One scan each for OR and AND.

    def test_cached_structure_preserves_invalid_path_warnings_on_every_evaluation(self):
        expression = '!(@.rows.$.value empty false)'
        for _ in range(2):
            warnings = []
            self.assertFalse(ConditionEvaluator()._evaluate_document_condition(expression, {}, warnings=warnings))
            self.assertTrue(any('Invalid JSON path' in warning for warning in warnings))

    def test_shared_filter_runs_once_and_preserves_order_and_duplicates(self):
        payload = {'rows': [
            {'active': True, 'name': 'first', 'value': 3},
            {'active': False, 'name': 'skipped', 'value': 4},
            {'active': True, 'name': 'last', 'value': 3},
        ]}
        evaluator = ConditionEvaluator()
        with patch.object(evaluator, '_evaluate_condition_expression',
                          wraps=evaluator._evaluate_condition_expression) as evaluate:
            names = evaluator._extract_values_by_path(payload, '$.rows[?(@.active == true)].name')
            values = evaluator._extract_values_by_path(payload, '$.rows[?(@.active == true)].value')
        self.assertEqual(names, ['first', 'last'])
        self.assertEqual(values, [3, 3])
        self.assertEqual(evaluate.call_count, 3)

    def test_empty_prefix_is_reused_but_other_roots_and_filters_stay_independent(self):
        evaluator = ConditionEvaluator()
        missing = {}
        with patch.object(evaluator, '_resolve_path_segment', wraps=evaluator._resolve_path_segment) as resolve:
            self.assertEqual(evaluator._extract_values_by_path(missing, '$.rows.name'), [])
            self.assertEqual(evaluator._extract_values_by_path(missing, '$.rows.value'), [])
        self.assertEqual(resolve.call_count, 1)
        payload = {'rows': [{'id': 1}, {'id': 2}]}
        self.assertEqual(evaluator._extract_values_by_path(payload, '$.rows[?(@.id == 1)].id'), [1])
        self.assertEqual(evaluator._extract_values_by_path(payload, '$.rows[?(@.id == 2)].id'), [2])

    def test_recursive_search_is_reused_across_different_tails(self):
        class CountingDict(dict):
            visits = 0

            def values(self):
                self.visits += 1
                return super().values()

        payload = CountingDict({'nested': {'rows': [{'name': 'one', 'value': 1}]},
                                'rows': [{'name': 'two', 'value': 2}]})
        evaluator = ConditionEvaluator()
        self.assertEqual(evaluator._extract_values_by_path(payload, '$..rows[*].name'), ['two', 'one'])
        self.assertEqual(evaluator._extract_values_by_path(payload, '$..rows[*].value'), [2, 1])
        self.assertEqual(payload.visits, 1)

    def test_remapping_edited_data_uses_fresh_results(self):
        session = PackageSession.from_payload({
            'Documents': [{'$$Id': 'Document', 'Condition': '$.rows[?(@.active == true)] empty false'}],
            'Fields': [{'Name': 'Names', 'Path': '$.rows[?(@.active == true)].name'}],
        })
        payload = {'rows': [{'active': True, 'name': 'first'}]}
        session.map_data(payload, 'first.json')
        self.assertEqual(session.fields[0]['mapped_values'], ['first'])
        self.assertTrue(session.documents[0]['triggered'])
        payload['rows'][0]['active'] = False
        session.map_data(payload, 'edited.json')
        self.assertEqual(session.fields[0]['mapped_values'], [])
        self.assertFalse(session.documents[0]['triggered'])


if __name__ == '__main__':
    unittest.main()
