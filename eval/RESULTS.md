# Prompt Pulse: evaluation results (2026-12-09)

All numbers below come from real answers stored in the production database. The fabricated demo project is excluded. You can rerun them:

```
cd backend
python scripts/evaluate.py          # pipeline metrics
python scripts/eval_mentions.py 15  # mention detector against an AI judge
```

A hand-labelled, held-out evaluation (mention detection, competitors, sentiment and intent) lives in [`labelled/`](labelled/README.md). It has no results yet: they appear once `labelled/answers.csv` is labelled.

Raw outputs are in this folder: `eval-2026-12-09.json`, `mentions-2026-12-09.json` (before the fix) and `mentions-after-fix.raw` (after the fix).

## Recommended for the resume

**1. Brand-mention detection: precision 88% → 100%, F1 0.94 → 0.998.**

- **How it was measured:** 64 real AI answers × 12 brands = 768 answer–brand pairs (313 mentions, 455 non-mentions). An AI judge (Gemini) labelled each pair, and every disagreement was checked by hand.
- **What it found:** a bug in the fuzzy matcher. The word "course" was counted as a mention of Coursera, because it is 86% similar to "coursera". The same happened with "Schools" for W3Schools. That bug made up 41 of the 42 errors.
- **After the fix:** 767 of 768 pairs agree (Cohen's κ = 0.997). The one disagreement is a judge error: the answer says "LinkedIn", not "LinkedIn Learning".
- **Caveat:** the "after" score was measured on the same answers that exposed the bug. The fix is a general rule (a word that is only a piece of the brand name doesn't count) and has a regression test. Re-measuring on fresh answers would make the 0.998 stronger.

> Built an LLM-as-judge evaluation over 768 answer–brand pairs that exposed a fuzzy-matching bug; the fix raised brand-mention detection precision from 88% to 100% (F1 0.94 → 0.998, Cohen's κ 0.997).

**2. 52% less search context per answer, with every citation still grounded.**

- **How it was measured:** the same 26 real answers, comparing each search result's full text (what the old pipeline sent) with the 700-character excerpt it sends now.
- **Result:** mean 8,364 → 4,018 tokens; median 5,402 → 2,609.
- **Not counted:** the drop from 10 to 5 results per search, so the real saving is larger.
- **Grounding:** in the same answers, every one of about 250 cited source numbers points at a result the web search really returned (100% grounded). Every answer cites sources, about 9.6 per answer.

> Cut the search context sent to the answering model by 52% (8.4k → 4.0k tokens per answer) while keeping 100% of ~250 citations grounded in retrieved web sources.

## All metrics

| # | Metric | Result | Data | Strength |
|---|---|---|---|---|
| 1 | Mention detection, against an AI judge | Precision 0.884 → **1.000**, recall 0.997, F1 0.937 → **0.998**, κ 0.889 → **0.997** | 768 pairs, 64 answers | Strong |
| 2 | Search context per answer | **−52%** (8,364 → 4,018 tokens, mean) | 26 answers, same answers before and after | Strong |
| 3 | Citation grounding | **100%** of ~250 cited numbers match a retrieved source; 100% of answers cite | 26 answers | Strong |
| 4 | Sources cited per answer | 9.6 cited, from about 22 retrieved | 26 answers | Medium |
| 5 | Model cost per answer | **$0** on six free engines, against $1.71 per 1,000 answers on GPT-4o mini at the old context size | Token counts above | Medium: a small saving in dollars, but it removes the spending cap entirely |
| 6 | Answer success rate on free engines | 86.7% (26/30). On the same pipeline with paid engines: 90% (18/20) | One real cycle each | Weak: small sample |
| 7 | Time per answer (search, answer and analysis) | ChatGPT, Perplexity and AI Mode 20–22s (median); DeepSeek 30s; Gemini 47s; Claude 63s | 26 answers | Weak: free models are slower than paid ones; not a selling point |
| 8 | Automated tests | **418** (364 backend, 54 frontend) across 60 API routes | Test suites | Good supporting line |

## What not to claim

- **"Faster than before":** the per-answer time on free models (median 28s) is about the same as before (30s, from 7 older answers). The pipeline is lighter, but the free models write more slowly.
- **Fallback recovery rate:** no answer in the current data needed a fallback, so there's no number for it yet.
- **Parallel speed-up:** the only measured cycle ran one engine at a time in a local script. A cycle on the live site, through the queue, is needed for a real figure.
