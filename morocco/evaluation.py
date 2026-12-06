"""Score response failures without turning them into deployment-stage labels."""

from .study import LABELS, metrics, scores


def failure_metrics(gold, predictions):
    """None denotes an explicitly logged response failure, never a gold label.

    Each failure contributes a false negative to its gold class and no false
    positive to a deployment class. Macro-F1 still averages exactly four stages.
    """
    if not gold or set(gold) != set(predictions):
        raise ValueError('Require nonempty gold and exactly matching prediction IDs')
    if any(v not in LABELS for v in gold.values()) or any(
        v is not None and v not in LABELS for v in predictions.values()
    ):
        raise ValueError('Unknown label')
    failed = sum(v is None for v in predictions.values())
    if not failed:
        result = metrics(gold, predictions)
        return {
            **result,
            'prediction_columns': LABELS,
            'response_failures': 0,
            'accepted_predictions': len(gold),
            'output_coverage': 1.0,
        }
    # A fifth audit column holds failures; morocco.study.scores keeps it out of
    # every stage's predicted count.
    matrix = [[0] * (len(LABELS) + 1) for _ in LABELS]
    for key, actual in gold.items():
        predicted = predictions[key]
        matrix[LABELS.index(actual)][len(LABELS) if predicted is None else LABELS.index(predicted)] += 1
    return {
        **scores(matrix),
        'prediction_columns': (*LABELS, 'invalid_output'),
        'response_failures': failed,
        'accepted_predictions': len(gold) - failed,
        'output_coverage': (len(gold) - failed) / len(gold),
    }
