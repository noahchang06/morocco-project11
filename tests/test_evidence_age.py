"""The evidence-age rule applied in code, and scores that separate it from stage judgment."""

from pathlib import Path
import tempfile
import unittest

from morocco.evaluation import failure_metrics
from morocco.experiment import evaluate, evidence_age_analysis, freeze, write_jsonl
from morocco.study import baseline, evidence_age

OPERATIONAL = 'The AI system is in production.'
PLANNED = 'The agency plans to deploy an AI tool.'
PILOT = 'A pilot is running in Rabat.'
INSUFFICIENT = 'insufficiently_supported'


def packet(*dates, as_of='2026-11-08', years=2):
    record = {'record_id': 'a', 'evidence': [{'quote': OPERATIONAL, 'source_date': d} for d in dates]}
    if as_of:
        record.update(as_of_date=as_of, outdated_years=years)
    return record


class EvidenceAgeTests(unittest.TestCase):
    def test_statuses(self):
        self.assertEqual(evidence_age(packet('2023-01-01'))['status'], 'outdated')
        self.assertEqual(evidence_age(packet('2020-01-01', '2024-11-07'))['status'], 'outdated')
        # A source dated exactly on the threshold is still inside the window.
        self.assertEqual(evidence_age(packet('2024-11-08'))['status'], 'current')
        self.assertEqual(evidence_age(packet('2020-01-01', '2025-03-01'))['status'], 'current')
        # One recent date is enough even when another excerpt is undated.
        self.assertEqual(evidence_age(packet(None, '2025-03-01'))['status'], 'current')
        # A missing date is unknown: old known dates alone cannot gate the record.
        self.assertEqual(evidence_age(packet(None, '2020-01-01'))['status'], 'undetermined')
        self.assertEqual(evidence_age(packet(None))['status'], 'undetermined')
        self.assertEqual(evidence_age(packet('2020-01-01', as_of=None))['status'], 'undetermined')

    def test_details_and_window_length(self):
        detail = evidence_age(packet(None, '2021-06-30', '2020-01-01'))
        self.assertEqual(
            detail,
            {
                'status': 'undetermined',
                'threshold': '2024-11-08',
                'newest_source_date': '2021-06-30',
                'dated_excerpts': 2,
                'excerpts': 3,
            },
        )
        self.assertEqual(evidence_age(packet('2024-01-01', years=3))['status'], 'current')
        # A leap-day cutoff falls back to February 28 in a non-leap threshold year.
        self.assertEqual(evidence_age(packet('2026-02-27', as_of='2028-02-29'))['threshold'], '2026-02-28')

    def test_rule_baseline_uses_the_same_decision(self):
        cases = [
            packet('2023-01-01'),
            packet('2024-11-08'),
            packet(None, '2020-01-01'),
            packet('2020-01-01', '2025-03-01'),
            packet('2020-01-01', as_of=None),
            packet(None),
        ]
        for record in cases:
            gated = evidence_age(record)['status'] == 'outdated'
            self.assertEqual(baseline(record)['reason_code'] == 'outdated', gated, record)
            if not gated:
                self.assertEqual(baseline(record)['label'], 'operational', record)


class GateAnalysisTests(unittest.TestCase):
    # id: (page text, source date, reference label, reference reason, model label)
    CASES = {
        'a': (OPERATIONAL, '2020-01-01', INSUFFICIENT, 'outdated', 'operational'),  # model ignores the rule
        'b': (OPERATIONAL, '2021-05-05', INSUFFICIENT, 'outdated', INSUFFICIENT),  # model follows it
        'c': (OPERATIONAL, '2026-06-01', 'operational', None, 'operational'),
        'd': (PLANNED, '2026-01-01', 'announced', None, 'pilot'),  # stage error
        'e': (PILOT, None, INSUFFICIENT, 'outdated', 'pilot'),  # undated: code cannot gate
        'f': (OPERATIONAL, '2019-01-01', 'operational', None, 'operational'),  # reviewers overrule the gate
    }

    def run_evaluation(self, directory, with_reasons=True):
        root = Path(directory)
        records, pages, predictions, gold = [], [], [], []
        for key, (text, source_date, label, reason, model) in self.CASES.items():
            pages.append(dict(document_id=key, page=1, text=text))
            records.append(
                dict(
                    record_id=key,
                    organization_id='org-' + key,
                    organization='Synthetic',
                    use_case='Synthetic AI',
                    moroccan_location='Synthetic location',
                    evidence=[
                        dict(document_id=key, page=1, start=0, end=len(text), quote=text, source_date=source_date)
                    ],
                )
            )
            empty = model == INSUFFICIENT
            predictions.append(
                dict(record_id=key, label=model, quote='' if empty else text, evidence_index=None if empty else 0)
            )
            gold.append(dict(record_id=key, label=label, **({'reason_code': reason} if with_reasons else {})))
        freeze(
            records,
            pages,
            root / 'run',
            'fixture-model',
            '2026-11-08',
            split_map={key: 'development' for key in self.CASES},
        )
        write_jsonl(root / 'predictions.jsonl', predictions)
        write_jsonl(root / 'gold.jsonl', gold)
        result = evaluate(
            root / 'run',
            root / 'predictions.jsonl',
            root / 'gold.jsonl',
            root / 'results',
            subset='development',
            iterations=100,
        )
        return result, (root / 'results' / 'report.md').read_text(encoding='utf-8')

    def test_gate_separates_rule_following_from_stage_judgment(self):
        with tempfile.TemporaryDirectory() as directory:
            result, report = self.run_evaluation(directory)
        analysis = result['evidence_age_analysis']
        gate = analysis['gate']
        self.assertEqual(gate['counts'], {'outdated': 3, 'current': 2, 'undetermined': 1})
        self.assertEqual(gate['outdated_record_ids'], ['a', 'b', 'f'])
        # The gate and the reviewers disagree about record f, and the code missed e.
        self.assertEqual(
            gate['reference_labels_of_gated_records'], {'operational': 1, 'pilot': 0, 'announced': 0, INSUFFICIENT: 2}
        )
        self.assertEqual(gate['reference_outdated_not_gated'], ['e'])

        self.assertEqual(
            analysis['unaided_on_gated_records']['model'],
            {'n': 3, 'labelled_insufficiently_supported': 1, 'assigned_a_stage': 2, 'response_failures': 0},
        )
        self.assertEqual(analysis['unaided_on_gated_records']['rules']['labelled_insufficiently_supported'], 3)

        # Headline scores are computed exactly as before.
        self.assertAlmostEqual(result['metrics']['model']['macro_f1'], 0.325)
        self.assertAlmostEqual(result['metrics']['rules']['accuracy'], 4 / 6)

        gated = analysis['with_gate_applied']['metrics']
        self.assertAlmostEqual(gated['model']['macro_f1'], 1 / 3)
        self.assertEqual(gated['model']['confusion_matrix'], [[1, 0, 0, 1], [0, 0, 0, 0], [0, 1, 0, 0], [0, 1, 0, 2]])
        # The rules already apply the same check, so the gate cannot change them.
        self.assertEqual(gated['rules']['confusion_matrix'], result['metrics']['rules']['confusion_matrix'])
        self.assertIn('model_minus_rules', analysis['with_gate_applied']['bootstrap']['95_percent_intervals'])

        ungated = analysis['stage_classification_on_ungated_records']
        self.assertEqual(ungated['model']['n'], 3)
        self.assertAlmostEqual(ungated['model']['macro_f1'], 0.25)
        self.assertAlmostEqual(ungated['model']['accuracy'], 1 / 3)
        self.assertAlmostEqual(ungated['rules']['accuracy'], 2 / 3)

        self.assertIn('## Evidence-age gate analysis', report)

        # How much text both methods could read is reported with every evaluation.
        self.assertEqual(
            result['evidence_context'],
            {
                'records': 6,
                'excerpts': 6,
                'context_words': {'min': 6, 'median': 6, 'max': 8},
                'context_identical_to_quote': 6,
                'context_scope': {'full_source_page': 6},
            },
        )
        self.assertIn('## Evidence available to both methods', report)
        self.assertIn('Context length in words: minimum 6, median 6, maximum 8.', report)
        self.assertIn('Gate decisions: 3 outdated, 2 current, 1 undetermined.', report)
        self.assertIn('| model | 1/3 | 0.2500 | 0.3333 | 0.3333 | 0.5000 |', report)
        self.assertIn('Reference reason `outdated` on records the gate left open: 1.', report)

    def test_reference_reasons_are_optional(self):
        with tempfile.TemporaryDirectory() as directory:
            result, report = self.run_evaluation(directory, with_reasons=False)
        self.assertNotIn('reference_outdated_not_gated', result['evidence_age_analysis']['gate'])
        self.assertNotIn('Reference reason `outdated`', report)

    def test_failures_and_fully_gated_or_ungated_samples(self):
        old, new = packet('2020-01-01'), packet('2026-01-01')
        old['record_id'], new['record_id'] = 'old', 'new'
        old['organization_id'], new['organization_id'] = 'org-old', 'org-new'
        gold = {'old': INSUFFICIENT, 'new': 'operational'}
        methods = {'rules': {'old': INSUFFICIENT, 'new': 'operational'}, 'model': {'old': None, 'new': 'operational'}}
        analysis = evidence_age_analysis([old, new], gold, methods, iterations=100)
        self.assertEqual(
            analysis['unaided_on_gated_records']['model'],
            {'n': 1, 'labelled_insufficiently_supported': 0, 'assigned_a_stage': 0, 'response_failures': 1},
        )
        # A gated pipeline never asks the model about a gated record.
        self.assertEqual(analysis['with_gate_applied']['metrics']['model']['response_failures'], 0)
        self.assertEqual(failure_metrics(gold, methods['model'])['response_failures'], 1)

        only_old = evidence_age_analysis(
            [old], {'old': INSUFFICIENT}, {name: {'old': pred['old']} for name, pred in methods.items()}, iterations=100
        )
        self.assertEqual(
            only_old['stage_classification_on_ungated_records'], {'status': 'unavailable: every record is gated'}
        )

        only_new = evidence_age_analysis(
            [new],
            {'new': 'operational'},
            {name: {'new': pred['new']} for name, pred in methods.items()},
            iterations=100,
        )
        self.assertEqual(only_new['gate']['outdated_record_ids'], [])
        self.assertEqual(
            only_new['with_gate_applied']['metrics']['model']['confusion_matrix'],
            failure_metrics({'new': 'operational'}, {'new': 'operational'})['confusion_matrix'],
        )


if __name__ == '__main__':
    unittest.main()
