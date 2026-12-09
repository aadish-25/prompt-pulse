# Hand-labelled evaluation

A small set of real answers, labelled by a person, that the analysis pipeline is scored against. It complements the AI-judge mention check in [`../RESULTS.md`](../RESULTS.md):

- it is a **held-out set**: the exporter leaves out the 64 answers the AI judge already graded, so the mention-detection number is not measured on the answers that exposed the "course" = Coursera bug;
- the labels come from a person, not a model;
- it also covers what the judge eval doesn't: **competitor extraction**, **sentiment** and **prompt intent**.

There are no results in this folder yet. Numbers appear only after `answers.csv` has been labelled.

## Files

| File | What it is |
|---|---|
| `answers.csv` | The real sheet. Made by the exporter, labelled by hand. Not in the repo until it exists. |
| `samples.csv` | Five **made-up** rows (brand "Acme Notes") that show the format. Every row has `sample=yes` and an id starting `SAMPLE-`. The harness skips them unless you pass `--include-samples`, so they can never end up in a reported number. CI uses them to check that the harness runs. |

## Steps

From `backend/`, with the production `.env` in the repo root:

```
python scripts/export_for_labelling.py            # 100 held-out real answers -> ../eval/labelled/answers.csv
```

Open `answers.csv` in Excel or Google Sheets, fill in the four `gold_` columns, save as CSV (UTF-8). Then:

```
python -m evals.labelled                          # prints the scores
python -m evals.labelled --json ../eval/labelled/report.json   # plus every error, for checking by hand
```

The exporter refuses to overwrite an existing sheet; pass `--force` only if you really want to start again. You can label in several sittings: a blank gold cell is left out of that metric.

## Columns

Filled in by the exporter (don't edit): `id`, `sample`, `execution_id`, `project_id`, `engine`, `prompt`, `target_brand`, `aliases`, `answer`, `pred_competitors`, `pred_sentiment`. The `pred_` columns are what the pipeline stored for that answer; blank means it was never analysed, `-` means it found no competitors.

To fill in:

| Column | Values | Rule |
|---|---|---|
| `gold_target_mentioned` | `yes` / `no` | Does the answer name the tracked brand (or one of its aliases, any spelling, a URL counts)? A generic word that only looks like it ("course" for Coursera) is `no`. |
| `gold_competitors` | names separated by `;`, or `none` | Every **other** brand or product the answer names as an option. Leave out the tracked brand, generic categories ("online courses") and sources that are only cited. If two spellings mean the same brand, join them with `\|`: `CS50 \| Harvard CS50`. Matching ignores case, spaces, punctuation, a leading "The" and `.com`/`.org`. |
| `gold_sentiment` | `positive`, `neutral`, `negative`, `not_mentioned` | How the answer treats the tracked brand. `not_mentioned` if it doesn't name it. Mixed praise and criticism: pick what a reader would take away; if truly balanced, `neutral`. |
| `gold_intent` | `core_need`, `criteria`, `competitor`, `persona`, `transaction` | What the **prompt** is asking, judged from the prompt alone. See the bucket definitions at the top of `backend/app/services/intent.py`. If a prompt fits two buckets, pick the main ask. The same prompt on several engines should get the same label (it is scored once). |
| `notes` | free text | Anything odd. Not scored. |

Label without looking at the `pred_` columns first if you can, so they don't steer you.

## What the harness reports

- **Tracked-brand mention detection** (`find_target_mentions`, rule-based, run live): precision, recall, F1.
- **Competitor extraction** (LLM): micro precision, recall, F1 over brand names, and the share of answers where the whole list is right.
- **Sentiment** (LLM): accuracy, macro-F1, confusion matrix.
- **Intent** (`classify_prompt_intent`, regex only, run live, once per distinct prompt): accuracy, macro-F1, and the share of prompts a regex rule decided versus falling to the `core_need` default. The classifier never calls an LLM, so LLM calls are always 0; the rule share is the meaningful number.

Every proportion comes with a 95% Wilson interval. With about 100 answers the interval is several points wide, so quote it alongside the number.

`--live` re-runs the LLM analysis on each answer instead of using the stored output (needs API keys). `--min section.metric=value` exits with an error if a metric falls below a floor, for use in CI once real labels exist.
