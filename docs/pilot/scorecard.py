"""Recompute the November 9 pilot tables from the adjacent aggregate counts.

Run with Python 3: python3 docs/pilot/scorecard.py
Rows are reference stages, columns are predictions. For review agreement,
rows and columns refer to the two original reviews before reconciliation.

Everything here is arithmetic on counts.json. It needs no record-level data,
no API key and no installed package, so anyone can rerun it. The headline
macro-F1 values are unchanged from the first published version; the baseline
comparison, the split by reference group and the bootstrap intervals were
added afterwards as descriptive context for a 14-record development sample,
as were the scores with the evidence-age rule applied in code.
"""

import json
import random
from pathlib import Path

INSUFFICIENT = "insufficiently_supported"
BOOTSTRAP_ITERATIONS = 10000
BOOTSTRAP_SEED = 42


def classification_scores(matrix, stages):
    actual = [sum(row) for row in matrix]
    predicted = [sum(column) for column in zip(*matrix)]
    f1 = {}
    for index, stage in enumerate(stages):
        denominator = actual[index] + predicted[index]
        f1[stage] = 2 * matrix[index][index] / denominator if denominator else 0

    # Stages that occur in the reference or in the predictions. A stage that
    # occurs in neither still counts as zero in the fixed four-class average.
    observed = [stage for index, stage in enumerate(stages) if actual[index] + predicted[index]]
    used = [stage for index, stage in enumerate(stages) if predicted[index]]
    op = stages.index("operational")
    false_op = predicted[op] - matrix[op][op]
    n = sum(actual)
    return {
        "n": n,
        "macro_f1": sum(f1.values()) / len(stages),
        "macro_f1_observed_labels": sum(f1[stage] for stage in observed) / len(observed) if observed else None,
        "accuracy": sum(matrix[index][index] for index in range(len(stages))) / n if n else None,
        "stage_f1": f1,
        # A method that only ever returns one stage is a constant classifier.
        "constant_prediction": used[0] if len(used) == 1 else None,
        "false_operational_count": false_op,
        "operational_predictions": predicted[op],
        "false_operational_rate": false_op / predicted[op] if predicted[op] else None,
    }


def majority_class_matrix(matrix, stages):
    """Predict the most frequent reference stage for every record.

    The stage is chosen from the reference labels being scored, so this is an
    optimistic floor: any trained or tuned method should be compared with it.
    Ties go to the stage listed first in stage_order.
    """
    actual = [sum(row) for row in matrix]
    target = actual.index(max(actual))
    return [[count if column == target else 0 for column in range(len(stages))] for count in actual]


def reference_group_split(matrix, stages):
    """Correct predictions among stage-resolved and insufficiently supported references.

    The four labels mix two decisions: whether the evidence can resolve a
    stage at all, and which maturity stage it supports. Scoring the two
    reference groups separately shows which decision each method gets right.
    """
    insufficient = stages.index(INSUFFICIENT)
    resolved = [index for index in range(len(stages)) if index != insufficient]
    return {
        "stage_resolved_reference": {
            "n": sum(sum(matrix[index]) for index in resolved),
            "correct": sum(matrix[index][index] for index in resolved),
            # A stage-resolved reference that the method declined to stage.
            "predicted_insufficiently_supported": sum(matrix[index][insufficient] for index in resolved),
        },
        "insufficiently_supported_reference": {
            "n": sum(matrix[insufficient]),
            "correct": matrix[insufficient][insufficient],
            # An unresolved reference that the method nevertheless staged.
            "predicted_a_stage": sum(matrix[insufficient][index] for index in resolved),
        },
    }


def aligned_records(matrices, stages):
    """Rebuild per-record (reference, prediction per method) tuples from counts.

    Aggregate counts do not say how two methods' predictions pair up record
    by record. The pairing is still determined when every method but one is a
    constant classifier, because a constant prediction is the same for every
    record. Returns None when the pairing cannot be recovered.
    """
    constants = {}
    varying = []
    for name, matrix in matrices.items():
        used = [index for index, column in enumerate(zip(*matrix)) if sum(column)]
        if len(used) == 1:
            constants[name] = used[0]
        else:
            varying.append(name)
    supports = {tuple(sum(row) for row in matrix) for matrix in matrices.values()}
    if len(varying) > 1 or len(supports) != 1:
        return None
    base = matrices[varying[0]] if varying else None
    records = []
    for actual, support in enumerate(next(iter(supports))):
        row = base[actual] if base else [support]
        for predicted, count in enumerate(row):
            for _ in range(count):
                record = {name: constant for name, constant in constants.items()}
                if varying:
                    record[varying[0]] = predicted
                records.append((actual, record))
    return records


def bootstrap_intervals(matrices, stages, iterations=BOOTSTRAP_ITERATIONS, seed=BOOTSTRAP_SEED):
    """Record-level percentile bootstrap of fixed four-class macro-F1.

    Records are resampled with replacement. This ignores that two of the
    records share an organization (the private per-record run can use the
    organization-cluster bootstrap in morocco.experiment instead), and it
    cannot correct for reference labels that were finalized after the
    predictions had been inspected. Read the intervals as a description of
    how unstable a 14-record score is, not as a significance test.
    """
    records = aligned_records(matrices, stages)
    if records is None:
        return {"status": "unavailable: per-record pairing cannot be rebuilt from these counts"}
    rng = random.Random(seed)
    samples = {name: [] for name in matrices}
    differences = {}
    names = sorted(matrices)
    for _ in range(iterations):
        draw = rng.choices(records, k=len(records))
        values = {}
        for name in names:
            matrix = [[0] * len(stages) for _ in stages]
            for actual, predictions in draw:
                matrix[actual][predictions[name]] += 1
            values[name] = classification_scores(matrix, stages)["macro_f1"]
            samples[name].append(values[name])
        for first in names:
            for second in names:
                if first < second:
                    differences.setdefault(f"{first}_minus_{second}", []).append(values[first] - values[second])

    def interval(values):
        values = sorted(values)
        low = values[int(0.025 * (iterations - 1))]
        high = values[int(0.975 * (iterations - 1))]
        return [round(low, 4), round(high, 4)]

    # Two methods that never differ on any resample made the same prediction
    # for every record; list them instead of reporting a zero-width interval.
    identical = sorted(name for name, values in differences.items() if not any(values))
    differences = {name: values for name, values in differences.items() if name not in identical}
    return {
        "method": "record-level percentile bootstrap of fixed four-class macro-F1",
        "iterations": iterations,
        "seed": seed,
        "records": len(records),
        "95_percent_intervals": {name: interval(values) for name, values in samples.items()},
        "95_percent_intervals_for_differences": {name: interval(values) for name, values in differences.items()},
        "share_of_resamples_with_positive_difference": {
            name: round(sum(value > 0 for value in values) / iterations, 4) for name, values in differences.items()
        },
        "pairs_with_identical_predictions": identical,
    }


def evidence_age_gate(matrices, gated, stages):
    """Scores with the evidence-age rule applied in code instead of by each method.

    gated[method] is the confusion matrix of only those records that the date
    check marks outdated (every excerpt dated, newest older than the window).
    Three views follow from it and the full matrices:

    unaided      what each method did with the gated records
    ungated      stage classification on the remaining records
    with_gate    the full cohort when a gated record is always labelled
                 insufficiently supported, whatever the method returned
    """
    insufficient = stages.index(INSUFFICIENT)
    size = range(len(stages))
    reference = [sum(row) for row in next(iter(gated.values()))]
    gated = dict(gated)
    # The constant baseline's gated records are its share of the same references.
    target = [index for index, column in enumerate(zip(*matrices["majority_class"])) if sum(column)][0]
    gated["majority_class"] = [[count if column == target else 0 for column in size] for count in reference]
    result = {
        "gated_records": sum(reference),
        "reference_labels_of_gated_records": dict(zip(stages, reference)),
        "unaided": {},
        "ungated": {},
        "with_gate": {},
    }
    applied = {}
    for method, matrix in matrices.items():
        part = gated[method]
        kept = [[matrix[row][column] - part[row][column] for column in size] for row in size]
        if any(value < 0 for row in kept for value in row):
            raise ValueError("Gated counts exceed the cohort counts for " + method)
        applied[method] = [
            [kept[row][column] + (sum(part[row]) if column == insufficient else 0) for column in size] for row in size
        ]
        labelled = sum(row[insufficient] for row in part)
        result["unaided"][method] = {
            "labelled_insufficiently_supported": labelled,
            "assigned_a_stage": sum(reference) - labelled,
        }
        result["ungated"][method] = classification_scores(kept, stages)
        result["with_gate"][method] = classification_scores(applied[method], stages)
    result["with_gate_bootstrap"] = bootstrap_intervals(applied, stages)
    return result


def review_agreement(matrix):
    rows = [sum(row) for row in matrix]
    columns = [sum(column) for column in zip(*matrix)]
    n = sum(rows)
    matches = sum(row[index] for index, row in enumerate(matrix))
    observed = matches / n
    expected = sum(a * b for a, b in zip(rows, columns)) / n**2
    return {
        "n": n,
        "matches": matches,
        "raw_agreement": observed,
        "cohen_kappa": (observed - expected) / (1 - expected) if expected < 1 else None,
    }


def sector_table(sectors):
    table = {}
    for condition in ("before", "after"):
        counts = {name: values[condition] for name, values in sectors.items()}
        n = sum(counts.values())
        table[condition] = {
            "n": n,
            "represented_sectors": sum(value > 0 for value in counts.values()),
            "sectors": {
                name: {"count": value, "percent": round(100 * value / n, 1)}
                for name, value in counts.items()
            },
        }
    return table


def build(counts):
    stages = counts["stage_order"]
    scores = {}
    splits = {}
    intervals = {}
    all_matrices = {}
    for cohort, methods in counts["confusion_matrices"].items():
        matrices = dict(methods)
        all_matrices[cohort] = matrices
        # Every method in a cohort is scored against the same reference labels.
        matrices["majority_class"] = majority_class_matrix(next(iter(methods.values())), stages)
        scores[cohort] = {
            method: classification_scores(matrix, stages) for method, matrix in matrices.items()
        }
        splits[cohort] = {
            method: reference_group_split(matrix, stages) for method, matrix in matrices.items()
        }
        intervals[cohort] = bootstrap_intervals(matrices, stages)
    scores["reference_group_split"] = splits
    scores["bootstrap"] = intervals
    scores["evidence_age_gate"] = {
        cohort: evidence_age_gate(all_matrices[cohort], gated, stages)
        for cohort, gated in counts["evidence_age_gate"]["gated_records"].items()
    }
    scores["evidence_age_gate"]["settings"] = {
        key: counts["evidence_age_gate"][key] for key in ("as_of_date", "outdated_years", "undetermined_records")
    }
    # Reported as supplied: how much text both classifiers were given.
    scores["evidence_supplied"] = counts["evidence_supplied"]
    scores["review_agreement"] = review_agreement(counts["review_counts"])
    scores["sector_table"] = sector_table(counts["sectors"])
    return scores


def main():
    path = Path(__file__).with_name("counts.json")
    counts = json.loads(path.read_text(encoding="utf-8"))
    print(json.dumps(build(counts), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
