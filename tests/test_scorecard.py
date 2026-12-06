"""Keep the published November 9 numbers, the counts and the documents in step.

These tests read only public files. They fail when a table in the results page
or the top-level README no longer matches what docs/pilot/scorecard.py computes
from docs/pilot/counts.json, or when the public scorecard and the package's own
metric code disagree.
"""

import importlib.util
import json
from pathlib import Path
import re
import unittest

from morocco.study import LABELS, scores

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'docs' / 'pilot'


def load_scorecard():
    spec = importlib.util.spec_from_file_location('pilot_scorecard', PILOT / 'scorecard.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PublishedScorecardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = load_scorecard()
        cls.counts = json.loads((PILOT / 'counts.json').read_text(encoding='utf-8'))
        cls.result = cls.card.build(cls.counts)
        cls.page = (PILOT / 'README.md').read_text(encoding='utf-8')
        cls.readme = (ROOT / 'README.md').read_text(encoding='utf-8')

    def test_stage_order_matches_package_labels(self):
        self.assertEqual(tuple(self.counts['stage_order']), LABELS)

    def test_headline_values_are_unchanged(self):
        published = {
            ('primary', 'rules'): '0.1500',
            ('primary', 'llm'): '0.4504',
            ('all_15_sensitivity', 'rules'): '0.1591',
            ('all_15_sensitivity', 'llm'): '0.4754',
        }
        for (cohort, method), value in published.items():
            self.assertEqual(f'{self.result[cohort][method]["macro_f1"]:.4f}', value)
        for cohort in ('primary', 'all_15_sensitivity'):
            llm = self.result[cohort]['llm']
            self.assertEqual((llm['false_operational_count'], llm['operational_predictions']), (1, 4))
            self.assertIsNone(self.result[cohort]['rules']['false_operational_rate'])
        agreement = self.result['review_agreement']
        self.assertEqual((agreement['matches'], agreement['n']), (11, 14))
        self.assertEqual(f'{agreement["cohen_kappa"]:.3f}', '0.664')

    def test_documents_quote_the_computed_values(self):
        primary, sensitivity = self.result['primary'], self.result['all_15_sensitivity']
        row = '| {} | {:.4f} | {:.4f} |'
        self.assertIn(row.format('Rules', primary['rules']['macro_f1'], sensitivity['rules']['macro_f1']), self.page)
        self.assertIn(row.format('LLM', primary['llm']['macro_f1'], sensitivity['llm']['macro_f1']), self.page)
        agreement = self.result['review_agreement']
        self.assertIn(f'{100 * agreement["raw_agreement"]:.1f}%', self.page)
        self.assertIn(f'κ = {agreement["cohen_kappa"]:.3f}', self.page)
        self.assertIn(f'**{primary["rules"]["macro_f1"]:.4f} for rules**', self.readme)
        self.assertIn(f'**{primary["llm"]["macro_f1"]:.4f} for the LLM**', self.readme)

    def test_documented_confusion_matrix_matches_counts(self):
        names = ['Operational', 'Pilot', 'Announced', 'Insufficiently supported']
        matrices = self.counts['confusion_matrices']['primary']
        for index, name in enumerate(names):
            match = re.search(r'^\| ' + name + r' \|((?: \d+ \|){8})$', self.page, re.M)
            self.assertIsNotNone(match, name)
            cells = [int(value) for value in re.findall(r'\d+', match.group(1))]
            self.assertEqual(cells, matrices['rules'][index] + matrices['llm'][index])

    def test_documented_split_and_intervals_match(self):
        split = self.result['reference_group_split']['primary']
        for label, method in (('Rules', 'rules'), ('LLM', 'llm')):
            resolved = split[method]['stage_resolved_reference']
            unresolved = split[method]['insufficiently_supported_reference']
            accuracy = self.result['primary'][method]['accuracy']
            self.assertIn(
                f'| {label} | {resolved["correct"]} / {resolved["n"]} | '
                f'{unresolved["correct"]} / {unresolved["n"]} | '
                f'{resolved["correct"] + unresolved["correct"]} / {self.result["primary"][method]["n"]} '
                f'({100 * accuracy:.1f}%) |',
                self.page,
            )
        intervals = self.result['bootstrap']['primary']
        for method in ('rules', 'llm'):
            low, high = intervals['95_percent_intervals'][method]
            self.assertIn(f'{low:.2f} to {high:.2f}', self.page)
        low, high = intervals['95_percent_intervals_for_differences']['llm_minus_rules']
        self.assertIn(f'{low:.2f} to {high:.2f}', self.page)

    def test_public_scorecard_agrees_with_package_metrics(self):
        for cohort, methods in self.counts['confusion_matrices'].items():
            for method, matrix in methods.items():
                public, package = self.result[cohort][method], scores(matrix)
                self.assertEqual(public['n'], package['n'])
                for key in ('macro_f1', 'macro_f1_observed_labels', 'accuracy'):
                    self.assertAlmostEqual(public[key], package[key])
                for stage in LABELS:
                    self.assertAlmostEqual(public['stage_f1'][stage], package['per_label'][stage]['f1'])
                self.assertEqual(public['false_operational_count'], package['false_operational_numerator'])
                self.assertEqual(public['false_operational_rate'], package['false_operational_rate'])

    def test_rule_baseline_is_reported_as_a_constant_classifier(self):
        # The published rule predictions all fall in one column, so on this
        # sample the rules cannot be told apart from a majority-class guess.
        for cohort, methods in self.counts['confusion_matrices'].items():
            self.assertEqual(self.result[cohort]['rules']['constant_prediction'], 'insufficiently_supported')
            self.assertEqual(methods['rules'], self.card.majority_class_matrix(methods['llm'], list(LABELS)))
            self.assertIsNone(self.result[cohort]['llm']['constant_prediction'])
            self.assertIn(
                'majority_class_minus_rules', self.result['bootstrap'][cohort]['pairs_with_identical_predictions']
            )

    def test_reference_group_split(self):
        split = self.result['reference_group_split']['primary']
        self.assertEqual(
            split['rules']['stage_resolved_reference'], {'n': 8, 'correct': 0, 'predicted_insufficiently_supported': 8}
        )
        self.assertEqual(
            split['rules']['insufficiently_supported_reference'], {'n': 6, 'correct': 6, 'predicted_a_stage': 0}
        )
        self.assertEqual(
            split['llm']['stage_resolved_reference'], {'n': 8, 'correct': 5, 'predicted_insufficiently_supported': 0}
        )
        self.assertEqual(
            split['llm']['insufficiently_supported_reference'], {'n': 6, 'correct': 2, 'predicted_a_stage': 4}
        )
        # The sector table's "after" column is the same stage-resolved group.
        self.assertEqual(self.result['sector_table']['after']['n'], split['llm']['stage_resolved_reference']['n'])


class ScorecardFunctionTests(unittest.TestCase):
    def setUp(self):
        self.card = load_scorecard()
        self.stages = list(LABELS)

    def test_observed_label_average_ignores_absent_stages(self):
        perfect_two_stage = [[2, 0, 0, 0], [0, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 0]]
        score = self.card.classification_scores(perfect_two_stage, self.stages)
        self.assertEqual(score['macro_f1'], 0.5)
        self.assertEqual(score['macro_f1_observed_labels'], 1)
        self.assertEqual(score['accuracy'], 1)
        self.assertEqual(scores(perfect_two_stage)['macro_f1_observed_labels'], 1)

    def test_majority_class_picks_most_frequent_reference_stage(self):
        matrix = [[1, 0, 0, 0], [0, 0, 3, 0], [0, 1, 0, 0], [0, 0, 0, 0]]
        self.assertEqual(
            self.card.majority_class_matrix(matrix, self.stages),
            [[0, 1, 0, 0], [0, 3, 0, 0], [0, 1, 0, 0], [0, 0, 0, 0]],
        )

    def test_pairing_is_refused_when_it_cannot_be_recovered(self):
        first = [[1, 1, 0, 0], [0, 1, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
        second = [[2, 0, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
        varied = [[0, 2, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
        self.assertIsNone(self.card.aligned_records({'a': first, 'b': varied}, self.stages))
        self.assertEqual(
            self.card.bootstrap_intervals({'a': first, 'b': varied}, self.stages)['status'],
            'unavailable: per-record pairing cannot be rebuilt from these counts',
        )
        # Different reference totals can never describe the same records.
        self.assertIsNone(self.card.aligned_records({'a': first, 'b': [[3, 0, 0, 0]] + [[0] * 4] * 3}, self.stages))
        records = self.card.aligned_records({'a': first, 'constant': second}, self.stages)
        self.assertEqual(len(records), 3)
        self.assertEqual({prediction['constant'] for _, prediction in records}, {0})

    def test_bootstrap_is_reproducible_and_brackets_the_estimate(self):
        matrices = {
            'a': [[3, 0, 0, 1], [1, 2, 0, 0], [0, 0, 2, 1], [0, 1, 0, 3]],
            'constant': [[0, 0, 0, 4], [0, 0, 0, 3], [0, 0, 0, 3], [0, 0, 0, 4]],
        }
        first = self.card.bootstrap_intervals(matrices, self.stages, iterations=500, seed=7)
        self.assertEqual(first, self.card.bootstrap_intervals(matrices, self.stages, iterations=500, seed=7))
        estimate = self.card.classification_scores(matrices['a'], self.stages)['macro_f1']
        low, high = first['95_percent_intervals']['a']
        self.assertLessEqual(low, estimate)
        self.assertGreaterEqual(high, estimate)
        self.assertEqual(first['pairs_with_identical_predictions'], [])


if __name__ == '__main__':
    unittest.main()
