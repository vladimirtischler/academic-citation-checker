# HALLMARK evaluation (dev_public)

150 entries: 83 hallucinated, 67 valid.
OK -> VALID, ERRORS and FAKE -> HALLUCINATED, UNKNOWN -> UNCERTAIN. UNCERTAIN answers are left out of the scores (lower coverage).

## Scores

| checker | coverage | detection_rate | false_positive_rate | precision | f1 | mcc |
|---|---|---|---|---|---|---|
| own | 1.00 | 1.00 | 0.15 | 0.89 | 0.94 | 0.87 |
| bibtex_updater | 0.79 | 1.00 | 0.16 | 0.90 | 0.95 | 0.87 |
| citetracer | 0.89 | 1.00 | 1.00 | 0.60 | 0.75 | - |

## Detection rate per hallucination type

| hallucination_type | n | own | bibtex_updater | citetracer |
|---|---|---|---|---|
| arxiv_version_mismatch | 5 | 1.00 | 1.00 | 1.00 |
| chimeric_title | 11 | 1.00 | 1.00 | 1.00 |
| fabricated_doi | 6 | 1.00 | 1.00 | 1.00 |
| future_date | 3 | 1.00 | 1.00 | 1.00 |
| hybrid_fabrication | 5 | 1.00 | 1.00 | 1.00 |
| merged_citation | 5 | 1.00 | 1.00 | 1.00 |
| near_miss_title | 7 | 1.00 | 1.00 | 1.00 |
| nonexistent_venue | 2 | 1.00 | 1.00 | 1.00 |
| partial_author_list | 7 | 1.00 | 1.00 | 1.00 |
| placeholder_authors | 4 | 1.00 | 1.00 | 1.00 |
| plausible_fabrication | 12 | 1.00 | 1.00 | 1.00 |
| preprint_as_published | 5 | 1.00 | 1.00 | 1.00 |
| swapped_authors | 7 | 1.00 | 1.00 | 1.00 |
| wrong_venue | 4 | 1.00 | 1.00 | 1.00 |

## Detection rate per difficulty tier (1 easy, 3 hard)

| difficulty_tier | n | own | bibtex_updater | citetracer |
|---|---|---|---|---|
| 1 | 15 | 1.00 | 1.00 | 1.00 |
| 2 | 44 | 1.00 | 1.00 | 1.00 |
| 3 | 24 | 1.00 | 1.00 | 1.00 |

## Why valid entries were flagged

- **bibtex_updater**: `given_name_substitution` 7x; `author_mismatch` 1x
- **citetracer**: `FAKE_REFERENCE H3` 32x; `FAKE_REFERENCE H2 ; H3` 15x; `INSUFFICIENT_EVIDENCE` 3x; `FAKE_REFERENCE H1` 2x; `FAKE_REFERENCE H1 ; H2 ; H3` 1x
- **own**: `chimera authors` 4x; `real_with_errors authors` 3x; `real_with_errors year ; venue` 1x; `real_with_errors year` 1x; `real_with_errors venue` 1x

All of them: `false_positives.csv`.

## Notes

- HALLMARK has only machine-learning papers; the pilot also has medicine and history.
- bibtex-updater was built together with HALLMARK, so its score is an upper bound.
- CiteTracer runs without an LLM.
- The own check gets the BibTeX fields directly, so this measures verification only, not GROBID.
