# Morocco Diplomacy Lab — Project 11

This project evaluates public evidence about the deployment stage of AI applications in Morocco. The [November 9 pilot results](docs/pilot/README.md) cover the 15 supplied records used in the team report. Both classifiers received identical short excerpts and metadata. After one eligibility exclusion, the 14-record comparison yielded four-class macro-F1 of **0.1500 for rules** and **0.4504 for the LLM**. One original review was AI-assisted and provisional. The working reference was adjudicated after prediction inspection, so these scores describe this retrospective sample.

- [Reported results, confusion matrices and sector analysis](docs/pilot/README.md)
- [Exact prompt, model settings and the evaluation diagram](docs/pilot/APPENDIX.md)
- [Aggregate counts](docs/pilot/counts.json) and [offline score calculation](docs/pilot/scorecard.py)

The [November 8 execution checkpoint](PROGRESS_2026-11-08.md) describes an earlier five-record run. The larger, independently labelled benchmark described in the report is a proposed follow-up. Earlier planning notes are kept as dated snapshots and listed under [Documentation](#documentation).

## Current status

As of December 2026:

| Area | State |
|---|---|
| Classification pilot | Done as a retrospective development exercise: 15 supplied records, 14 scored. See the [results](docs/pilot/README.md), including [what the score difference reflects](docs/pilot/README.md#what-the-score-difference-reflects). |
| Rule baseline | Returned `insufficiently_supported` for every pilot record, so on this sample it equals a majority-class guess. Its only correct predictions came from the date check; on each of the eight other records it abstained as `ambiguous`, which is unsurprising given quotations of about 12 words. Its cue list has not been revised since `draft-4`. |
| Evidence supplied to classifiers | 18 quotations of 7 to 14 words (median 12), with no surrounding context. Reference labels drew on fuller sources, so part of every pilot score measures missing evidence. |
| Reference labels | A human-reconciled working reference, finalized after the predictions had been inspected. This repository records no independent, blinded two-reviewer labels for either cohort. See the [AI-use record](AI_USE_DISCLOSURE.md). |
| Held-out evaluation | Not done. This repository records no independent reference labels for the five-record November 8 cohort; the larger benchmark in the report is a proposed follow-up. |
| Sponsor-facing evidence table | Not in this repository. Record-level evidence stays in the team's private archive and course supplement. |
| Software | Ingestion, evidence review tool, freezing, model runner, offline finalization and scoring are implemented and covered by an offline test suite, with a GitHub Actions workflow for pushes and pull requests. |
| French and Arabic review | 17 of the 18 pilot excerpts are French. This repository records no qualified French or Arabic reviewer. |
| License | None assigned. |

### Known gaps and suggested next steps

1. **Separate the two decisions inside the label.** Done for the pilot. With the two-year evidence-age rule applied in code, the LLM matches 11 of 14 reference labels (macro-F1 0.6310, up from 0.4504) and the rules stay at 6 of 14; see [the results](docs/pilot/README.md#with-the-evidence-age-rule-applied-in-code). `morocco.experiment evaluate` writes the same analysis for any future run. A next run should apply the rule in code from the start and report stage classification on its own.
2. **Give the classifiers the evidence the reviewers used.** The pilot quotations are 7 to 14 words long, and the reference labels drew on fuller sources. Stage errors therefore cannot yet be attributed to the rules, the prompt or the pilot definition; see [what the classifiers could read](docs/pilot/README.md#what-the-classifiers-could-read). Rerun with sentence-complete context, which `morocco.evidence.prepare` already supports, before changing anything else.
3. **Only then revisit the rule cues and the pilot stage.** An earlier version of this list recommended revising the cue list and adding pilot examples to the prompt. On 12-word fragments neither change can be evaluated, and tuning cues to eight such records would be overfitting. If the rules still abstain and pilots are still missed once full context is supplied, revise on development data only and re-freeze under a new `RULE_VERSION` and prompt version.
4. **Collect independently labelled records.** Two reviewers label before anyone sees predictions; report agreement and intervals. Even 15 to 20 such records would support a stronger claim than the current sample.
5. **Make the November 9 inputs rebuildable.** The pilot packets carry a `source_date_as_supplied` field that no module here writes, so the packet-assembly step cannot be rerun from the public code. The scripts that did it are kept in the `reproduction/` folder of the team's private archive; publishing them after a check for anything that should stay private would close this gap. Only the aggregate counts are public.
6. **Publish a record-level table if sharing conditions allow.** Organization, use case, sector, stage, quotation and source link per record would serve both the sponsor and reproducibility.

## How this can be useful in Morocco

The intended practical output is an evidence-backed database and analysis that the U.S. Consulate General Casablanca and relevant Moroccan stakeholders could use to investigate AI activity and identify organizations worth contacting. For example, a user investigating logistics could filter records by sector, see the organization and AI use case, distinguish operational systems from pilots or announcements, and inspect dated quotations and source links.

The database supports due diligence and follow-up questions; a public announcement is not independent verification of a working deployment. Each record should retain organization, use case, Moroccan location, sector, partners, maturity label, evidence date and provenance. Missing records must not be interpreted as proof that an organization does not use AI.

For this semester, the feasible output is a small reviewed dataset, an evaluation of classification reliability, and a sponsor-facing analysis. A shared table/export is sufficient initially; a searchable dashboard is a later option, not implemented. A maintained national resource would additionally require broader collection, Arabic-language review, local stakeholder validation, an update schedule and a designated owner. None of those deployment or stakeholder-validation steps has been completed.

The first step toward practical use is to ask the Consulate which decisions the records should support and which fields it needs. Stakeholder feedback is planned; no usefulness findings or user study results exist yet. Keep the academic classification experiment separate from any future public application.

## Setup

From the cloned repository directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
```

Python 3.12 is the recommended ingestion environment. The recorded extractor is pypdf 6.10.0, and ingestion uses pypdf unless `--extractor pymupdf` is passed; the choice and library version are written to `report.json`. The two libraries produce different text and offsets, so do not switch extractor for a corpus that annotations already reference. OCR backfill additionally needs the packages in `requirements-ocr.txt` and a local Tesseract.

## Obtain and prepare data

Ask the team for the TA's shared document collection. The team keeps PDFs, extracted text, annotation files, generated review pages and individual model outputs outside Git. The November 9 results directory publishes aggregate counts. The generated HTML embeds source text and must not be committed.

Set the input path to your downloaded folder:

```sh
python3 -m morocco.ingest /absolute/path/to/Morroco --output data/processed
python3 -m morocco.pilot --processed data/processed --output data/pilot --plan-output pilot-plan.md
python3 -m morocco.review --output evidence-review.html
```

The pilot generator expects the original collection's filenames. Open the generated HTML locally to select exact evidence and export records. It has no automatic save; export before closing. Xichen completed a macOS/Chrome walkthrough of the evidence tool on 2026-10-17; the record editing and deletion controls added afterwards have not had an independent teammate walkthrough. Keep annotations and run files under the ignored `data/` directory.

Do not rebuild processed text once annotations reference its offsets without preserving the previous version and revalidating quotations.

## Study workflow

1. Screen source documents and verify organization, AI use case, Moroccan location, dates and provenance.
2. Save human-reviewed evidence records to `data/curated/records.jsonl`.
3. Generate separate reviewer packets; collect independent labels and adjudicate disagreements.
4. Refine rules and prompt using development data. Freeze inputs and organization-disjoint splits.
5. Run an explicitly chosen model on the frozen requests with `morocco.run_model` (Responses API; needs `OPENAI_API_KEY` in the environment), or import predictions produced elsewhere. `morocco.complete_batch` finishes a run while keeping failed responses, and `morocco.finalize` validates two independent reviews and scores offline.
6. Evaluate against the reference labels. Results include fixed four-class macro-F1, accuracy, per-class scores, the false-operational rate and organization-cluster bootstrap intervals.

## Documentation

Several files are dated snapshots that were accurate when written. Read the current ones first.

| Document | What it covers | Status |
|---|---|---|
| [November 9 results](docs/pilot/README.md) | Scores, confusion matrices, score decomposition, agreement, sectors, how to reproduce | Current |
| [November 9 appendix](docs/pilot/APPENDIX.md) | Classifier inputs, settings, exact prompt, evaluation flow | Current |
| [AI-use record](AI_USE_DISCLOSURE.md) | How generative AI was used and what stays in the course supplement | Current |
| [Annotation protocol](protocol.md) | Label definitions, record format, evaluation definitions | Current draft |
| [Operating workflow](workflow.md) | Commands for evidence selection, freezing, running and evaluating | Current |
| [Label handoff](docs/LABEL_HANDOFF.md) | Two-reviewer validation, adjudication and offline finalization for the November 8 cohort | Current; reviews not yet supplied |
| [November 8 checkpoint](PROGRESS_2026-11-08.md), [execution protocol](docs/EXECUTION_PROTOCOL_2026-11-08.md), [method appendix](APPENDIX_METHOD.md), [report draft](docs/RESULTS_SECTIONS_DRAFT.md), [runbook (Chinese)](TODAY_RUNBOOK.md) | The earlier five-record run | Snapshot, 8 November 2026 |
| [Pilot selection](pilot-plan.md), [pilot feasibility result](pilot-results.md) | The 20-document feasibility screen | Snapshot, 18 October 2026 |
| [Corpus status](corpus-status.md) | Counts from the first ingestion and the empty-page review list | Snapshot, October 2026 |
| [Team handoff](HANDOFF.md) | Inventory, code map and schemas before any model run | Snapshot, 17 October 2026 |
| [October planning](docs/PLANNING_2026-10.md) | First English-language review round and the original 12-step plan | Snapshot, October 2026 |

## Collaboration

Use a feature branch and pull request for changes. Run the tests and the checks below before opening a PR.

```sh
python3 -m pip install -e ".[dev]"      # installs ruff at the version CI uses
ruff check .
ruff format .
```

Formatting is automatic: ruff for Python and prettier for [`morocco/review_template.html`](morocco/review_template.html), the page behind the evidence and reviewer tools. Two modules are excluded on purpose and must stay byte-identical: `morocco/run_model.py` and `morocco/ocr_backfill.py` each store a SHA-256 of their own source in the runs they produce and refuse to resume a run made by different bytes. Change them only when starting a new run series, and say so in the PR.

If a run stops with a message about a `.running` file, a previous process was killed before it could remove its lock. When no run is active, delete that file and rerun; saved responses are kept and none is requested again. Never use model predictions as gold labels or tune the baseline on held-out errors. Keep reviewer exports separate until independent labeling is complete.

No open-source license has been assigned; the team should decide licensing before public distribution. Source documents retain their original rights and sharing conditions.

## Tests

The [GitHub Actions workflow](.github/workflows/tests.yml) installs the package, runs the offline test suite and generates the public scorecard on Python 3.12 and 3.14. Separate jobs run the lint and format checks and the OCR test, which needs PyMuPDF and is skipped everywhere else. The suite also checks that the numbers quoted in this README and on the results page match what the scorecard computes from the published counts. The November 9 study archive stays with the team and can be checked separately using the [archive verification command](docs/pilot/README.md#reproduce-the-tables).

### November 8 five-record run

The [label handoff](docs/LABEL_HANDOFF.md) and [earlier report draft](docs/RESULTS_SECTIONS_DRAFT.md) document the independent-review workflow for that cohort. Its first round and technical replication both yielded four valid outputs across the five records. Its four test records have no independent reference scores. The [November 9 results](docs/pilot/README.md) use a separate set of supplied records.
