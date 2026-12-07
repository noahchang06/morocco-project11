# Deployment-stage evaluation on the November 9 records

The team ran a bilingual rule baseline and `gpt-4.1-mini-2025-04-14` on 15 supplied claims about AI applications in Morocco. Both methods received the same short quotations and metadata, with November 8, 2026 as the evidence cutoff. All 15 model responses passed output validation. The working reference excluded one discontinued workflow after prediction, leaving 14 scored records from 13 organizations. Every record was treated as development data. The [technical appendix](APPENDIX.md) documents what each method saw and how the working reference was formed.

## Classification results

| Method | Macro-F1 on 14 primary records | Macro-F1 on all 15 | False operational / all operational predictions (both cohorts) |
| --- | ---: | ---: | --- |
| Rules | 0.1500 | 0.1591 | 0 / 0 (undefined) |
| LLM | 0.4504 | 0.4754 | 1 / 4 (25%) |

Macro-F1 gives equal weight to the four stages. The all-15 sensitivity calculation counts the excluded workflow as insufficiently supported because its evidence was outdated. Both calculations use the saved predictions. The rules classified every record as insufficiently supported. The LLM identified all three reference operational cases and called one reference pilot operational. Neither reference pilot received a pilot prediction.

The primary confusion matrices use the reference stage for rows. Each group of four predicted counts is ordered **operational, pilot, announced, insufficiently supported**.

| Reference stage | Rules O | Rules P | Rules A | Rules I | LLM O | LLM P | LLM A | LLM I |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Operational | 0 | 0 | 0 | 3 | 3 | 0 | 0 | 0 |
| Pilot | 0 | 0 | 0 | 2 | 1 | 0 | 1 | 0 |
| Announced | 0 | 0 | 0 | 3 | 0 | 1 | 2 | 0 |
| Insufficiently supported | 0 | 0 | 0 | 6 | 0 | 1 | 3 | 2 |

## What the score difference reflects

The four labels combine two decisions: whether the evidence can resolve a stage at all, and which stage it supports. Splitting the 14 primary records by their reference label separates the two. All six references labelled insufficiently supported carry the reason `outdated`.

| Method | Correct among 8 stage-resolved references | Correct among 6 insufficiently supported references | Correct overall |
| --- | ---: | ---: | ---: |
| Rules | 0 / 8 | 6 / 6 | 6 / 14 (42.9%) |
| LLM | 5 / 8 | 2 / 6 | 7 / 14 (50.0%) |

Because the rules returned insufficiently supported for every record, their predictions are identical, record by record, to always guessing the most frequent reference label. The rule score of 0.1500 is therefore also the majority-class floor for this sample, and all of it comes from the six outdated references. The public counts cannot show whether the rules reached that label through the evidence-age check or through the absence of a matching stage cue.

The LLM assigned a stage to every stage-resolved reference and matched five of eight: all three operational cases, two of three announcements and neither pilot. It also assigned a stage to four of the six outdated references. Overall accuracy is close (six versus seven of 14); macro-F1 separates the methods because it weights the four stages equally and the rules never predict three of them.

A record-level bootstrap of the saved predictions (10,000 resamples, seed 42) gives a 95% interval for macro-F1 of 0.09 to 0.21 for the rules and 0.21 to 0.62 for the LLM, and 0.04 to 0.50 for the difference. The intervals describe how unstable a 14-record score is. They treat the records as independent although two share an organization, and they cannot correct for reference labels that were finalized after the predictions had been inspected.

### With the evidence-age rule applied in code

The two-year rule is arithmetic on source dates, so it can be applied in code for every method instead of being left to each classifier. `morocco.study.evidence_age` marks a record outdated when every excerpt has an exact source date and the newest is more than two years before the November 8, 2026 cutoff. Run on the archived inputs, it marks six of the 14 primary records. All six carry the reference label insufficiently supported with reason `outdated`, no reference `outdated` record is missed, and no record is left undetermined. That agreement is expected, because the reference applied the same policy; it is not an independent check.

| Method | Outdated records labelled insufficiently supported unaided | Correct among the 8 other records | Macro-F1 with the rule applied in code | Correct with the rule applied in code |
| --- | ---: | ---: | ---: | ---: |
| Rules | 6 / 6 | 0 / 8 | 0.1500 | 6 / 14 (42.9%) |
| LLM | 2 / 6 | 5 / 8 | 0.6310 | 11 / 14 (78.6%) |

With the rule applied in code the LLM's macro-F1 rises from 0.4504 to 0.6310 and the rules are unchanged, since they already apply the same check. The record-level bootstrap interval for the LLM becomes 0.42 to 0.75, and 0.23 to 0.60 for the difference from the rules. Most of the LLM's lost points therefore came from not applying the date rule, not from misjudging stages. What remains is the pilot stage: among the eight other records it matched all three operational cases and two of three announcements, and neither pilot. On those eight records the archived rule output gives the reason `ambiguous` every time, so every correct rule prediction came from the date check.

This is a post hoc reading of the same 14 development records, with reference labels finalized after the predictions had been inspected. It shows where points were lost. It is not an estimate of how either method would perform on new records.

### What the classifiers could read

Both methods received 18 quotations across the 15 records. Each quotation is 7 to 14 words long (median 12), and the `context` field held the same text, so neither classifier saw anything beyond the fragment. The reference labels were decided with access to fuller sources: their recorded rationales cite details, such as when a system entered service or where a trial took place, that do not appear in the quotations. For one of the two pilot references, the adjudication record states that the full source describes the trial and that the supplied excerpt omits that context.

A stage that depends on text the classifiers never received cannot be recovered by any method, and a keyword rule has almost nothing to match in a 12-word fragment. The remaining stage errors, including both missed pilots and the rules abstaining on all eight records that were not outdated, therefore cannot be attributed to the pilot definition, the prompt or the cue list. They may simply reflect missing evidence. The [annotation protocol](../../protocol.md) asks for enough surrounding text to preserve negation and temporal meaning, and `morocco.evidence.prepare` supports a reviewed passage or the full page as context. A follow-up should supply that context to both methods before anyone revises the rules or the prompt.


## Review agreement and interpretation

The two supplied review files contained stage labels for the same 14 records. Before adjudication, the reviews agreed on 11 stages (78.6%, unweighted Cohen's κ = 0.664). One initial review explicitly described its labels as AI-assisted and provisional. Xichen took responsibility for AI-assisted adjudication after the model outputs had been inspected. Adjudication could draw on fuller source material than either classifier received.

Matching the classifier inputs removed the earlier difference in access to context. The rules applied a hard two-year check to exactly dated evidence, while the LLM applied the age instruction inconsistently. The score difference therefore reflects both classification and adherence to that instruction. The small convenience sample and timing of adjudication limit conclusions to this retrospective comparison.

## Sector robustness

The primary records span ten sectors. Removing the six records labelled insufficiently supported for outdated evidence leaves eight records across six sectors. These eight include announcements, pilots and operational cases.

| Sector | Primary count (share of 14) | After filtering (share of 8) |
| --- | ---: | ---: |
| Banking / finance | 3 (21.4%) | 1 (12.5%) |
| Health | 2 (14.3%) | 2 (25.0%) |
| Public safety | 2 (14.3%) | 2 (25.0%) |
| Customs / public finance | 1 (7.1%) | 1 (12.5%) |
| Education | 1 (7.1%) | 1 (12.5%) |
| Industry / mining | 1 (7.1%) | 1 (12.5%) |
| Agriculture | 1 (7.1%) | 0 (0.0%) |
| Justice | 1 (7.1%) | 0 (0.0%) |
| Transport / aviation | 1 (7.1%) | 0 (0.0%) |
| Transport / rail | 1 (7.1%) | 0 (0.0%) |

Health and public safety each retain two records. Their shares rise because the denominator falls from 14 to eight. These proportions describe the records collected for this pilot.

## Reproduce the tables

From the repository root, run the following commands with Python 3.

```sh
python3 docs/pilot/scorecard.py
python3 -m unittest discover -s tests -v
```

The [scorecard](scorecard.py) reads [aggregate counts](counts.json) and prints, as JSON, the classification scores for both cohorts, a majority-class baseline, the split by reference group, scores with the evidence-age rule applied in code, bootstrap intervals, the length of the supplied quotations, original review agreement and sector shares. The test suite checks the tables on this page against that output. The value `null` represents an undefined rate. Neither command requires an API key. The team retains the original record inputs, raw responses and review decisions in its November 9 review archive. The [November 8 checkpoint](../../PROGRESS_2026-11-08.md) covers a separate five-record exercise.

Team members with the original ZIP can also reconstruct the published counts from the archived review entries, frozen predictions, reference labels and sectors. The verifier checks both SHA-256 manifests, reruns the evidence-age check on the archived inputs, and compares every reconstructed cell with the public table.

```sh
python3 docs/pilot/verify_archive.py /path/to/Morocco_review_2026-11-09.zip
```

For the editable manuscript, the [section revisions](manuscript-updates.tex) give the replacement passages and [LaTeX appendix](paper-appendix.tex) includes the evaluation diagram and exact prompt.
