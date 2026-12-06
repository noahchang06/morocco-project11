"""Validated human evidence bundles and a development-only bilingual baseline."""

import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path

LABELS = ('operational', 'pilot', 'announced', 'insufficiently_supported')
RULE_VERSION = 'draft-4-shared-context-wraps'
CUES = {
    'operational': r'\b(in daily use|in ongoing use|currently uses|currently operates|in production|en production|utilise actuellement|en service)\b',
    'pilot': r'\b(pilot|piloting|trial|testing|pilote|expérimentation|en test)\b',
    'announced': r'\b(plans to|will deploy|will launch|intend(?:s|ed)? to|planned|launched|unveiled|prévoit|prévu|prévue|sera déployé|sera déployée|projet de|lancement|a annoncé)\b',
}
NEGATION = r'\b(not|never|no longer|pas|jamais|aucun|aucune|sans)\b'
FUTURE = r'\b(will|plans? to|planned|intended to|prévoit|prévu|prévue|sera|va déployer)\b'


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def validate(records, pages):
    lookup = {(p['document_id'], p['page']): p['text'] for p in pages}
    ids = set()
    for record in records:
        for field in ('record_id', 'organization_id', 'organization', 'use_case', 'moroccan_location', 'evidence'):
            if not record.get(field):
                raise ValueError(f'Missing {field}')
        if record['record_id'] in ids:
            raise ValueError('Duplicate record_id')
        ids.add(record['record_id'])
        for item in record['evidence']:
            text = lookup.get((item['document_id'], item['page']))
            start, end = item['start'], item['end']
            if (
                text is None
                or not isinstance(start, int)
                or not isinstance(end, int)
                or not 0 <= start < end <= len(text)
            ):
                raise ValueError('Invalid evidence location')
            if not item['quote'].strip() or text[start:end] != item['quote']:
                raise ValueError('Quotation does not match preserved page text')


def split(records, seed='morocco-pilot-1', test_fraction=0.25):
    """Stable organization grouping; normalize aliases before use. No class balancing."""
    if not 0 < test_fraction < 1:
        raise ValueError('test_fraction must be between 0 and 1')
    return {
        r['record_id']: (
            'test'
            if int(hashlib.sha256((seed + ':' + r['organization_id']).encode()).hexdigest(), 16) / 2**256
            < test_fraction
            else 'development'
        )
        for r in records
    }


def evidence_age(record):
    """Deterministic evidence-age check on one frozen packet.

    The rule baseline and the evaluator both call this, so there is a single
    definition of the cutoff arithmetic.

    outdated:      every excerpt has an exact source date and the newest one
                   is more than outdated_years before as_of_date.
    current:       at least one exact source date falls inside the window.
    undetermined:  no as-of date, or a date is missing and no known date is
                   inside the window. A missing date is unknown, never old.

    A source dated exactly on the threshold is inside the window.
    """
    evidence = record['evidence']
    result = {
        'status': 'undetermined',
        'threshold': None,
        'newest_source_date': None,
        'dated_excerpts': 0,
        'excerpts': len(evidence),
    }
    dates = [date.fromisoformat(e['source_date']) for e in evidence if e.get('source_date')]
    result['dated_excerpts'] = len(dates)
    if dates:
        result['newest_source_date'] = max(dates).isoformat()
    if not record.get('as_of_date'):
        return result
    cutoff = date.fromisoformat(record['as_of_date'])
    year = cutoff.year - record.get('outdated_years', 2)
    try:
        threshold = cutoff.replace(year=year)
    except ValueError:  # leap day
        threshold = cutoff.replace(year=year, day=28)
    result['threshold'] = threshold.isoformat()
    if dates and max(dates) >= threshold:
        result['status'] = 'current'
    elif dates and len(dates) == len(evidence):
        result['status'] = 'outdated'
    return result


def baseline(record):
    matches = []
    negated = False
    evidence = record['evidence']
    if evidence_age(record)['status'] == 'outdated':
        return {
            'record_id': record['record_id'],
            'label': 'insufficiently_supported',
            'quote': '',
            'evidence_index': None,
            'reason_code': 'outdated',
            'rule_version': RULE_VERSION,
            'reason': 'all supplied sources predate the frozen recency threshold',
        }
    for index, item in enumerate(evidence):
        for sentence in re.split(r'(?<=[.!?])\s+', item.get('context', item['quote'])):
            # PDF line wraps are not sentence boundaries. Match normalized spaces
            # while retaining the exact source substring for the returned quote.
            match_text = re.sub(r'\s+', ' ', sentence)
            found = [label for label, pattern in CUES.items() if re.search(pattern, match_text, re.I)]
            if found and re.search(NEGATION, match_text, re.I):
                negated = True
                continue
            if found and re.search(FUTURE, match_text, re.I):
                found = ['announced']
            matches.extend((label, sentence, index) for label in found)
    labels = {label for label, _, _ in matches}
    # Conservative abstention on mixed temporal stages; this draft does not resolve chronology.
    label = next(iter(labels)) if len(labels) == 1 and not negated else 'insufficiently_supported'
    quote, index = next(((text, index) for stage, text, index in matches if stage == label), ('', None))
    return {
        'record_id': record['record_id'],
        'label': label,
        'quote': quote,
        'evidence_index': index,
        'reason_code': 'ambiguous' if label == 'insufficiently_supported' else None,
        'rule_version': RULE_VERSION,
        'reason': 'unique unnegated cue' if quote else 'absent, negated, or conflicting cues',
    }


def scores(matrix):
    """Stage scores from a confusion matrix: one row per gold label in LABELS order.

    The first four columns are stage predictions. Any further column is an
    audit bucket (for example logged response failures): it lowers recall for
    its row and is never counted as a prediction of a deployment stage.

    macro_f1 is the protocol's headline number: a fixed average over all four
    labels, so a label absent from both gold and predictions contributes zero.
    macro_f1_observed_labels averages only labels that occur in gold or in
    predictions (scikit-learn's default); the two agree whenever every label is
    observed. Report the fixed value; use the other to see how much of a low
    score on a small subset is caused by absent labels.
    """
    n = sum(map(sum, matrix))
    per_label = {}
    for i, label in enumerate(LABELS):
        tp = matrix[i][i]
        actual = sum(matrix[i])
        predicted = sum(row[i] for row in matrix)
        per_label[label] = {
            'precision': tp / predicted if predicted else 0,
            'recall': tp / actual if actual else 0,
            'f1': 2 * tp / (actual + predicted) if actual + predicted else 0,
            'support': actual,
        }
    observed = [label for i, label in enumerate(LABELS) if sum(matrix[i]) + sum(row[i] for row in matrix)]
    op_count = sum(row[0] for row in matrix)
    false_op = op_count - matrix[0][0]
    return {
        'n': n,
        'macro_f1': sum(s['f1'] for s in per_label.values()) / len(LABELS),
        'macro_f1_observed_labels': (
            sum(per_label[label]['f1'] for label in observed) / len(observed) if observed else None
        ),
        'observed_labels': observed,
        'accuracy': sum(matrix[i][i] for i in range(len(LABELS))) / n if n else None,
        'per_label': per_label,
        'labels': LABELS,
        'confusion_matrix': matrix,
        'false_operational_numerator': false_op,
        'operational_prediction_denominator': op_count,
        'false_operational_rate': false_op / op_count if op_count else None,
    }


def metrics(gold, predictions):
    if not gold or set(gold) != set(predictions):
        raise ValueError('Require nonempty gold and exactly matching prediction IDs')
    if any(label not in LABELS for label in [*gold.values(), *predictions.values()]):
        raise ValueError('Unknown label')
    matrix = [[0] * len(LABELS) for _ in LABELS]
    for key, actual in gold.items():
        matrix[LABELS.index(actual)][LABELS.index(predictions[key])] += 1
    return scores(matrix)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('records')
    parser.add_argument('--pages', default='data/processed/pages.jsonl')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    records = read_jsonl(args.records)
    validate(records, read_jsonl(args.pages))
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'splits.json').write_text(json.dumps(split(records), indent=2), encoding='utf-8')
    (output / 'rule_predictions.jsonl').write_text(
        ''.join(json.dumps(baseline(r), ensure_ascii=False) + '\n' for r in records), encoding='utf-8'
    )
    print(f'Validated {len(records)} records; wrote draft predictions and organization splits.')


if __name__ == '__main__':
    main()
