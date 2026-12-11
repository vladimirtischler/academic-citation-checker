# Pilot evaluation report

36 model answers, 190 references. Checkers: own, bibtex_updater, citetracer.
All labels are automatic; the conclusions are preliminary until the manual check is done.

## 1. Labels of every checker

| checker | OK | ERRORS | FAKE | UNKNOWN | DISAGREE |
|---|---|---|---|---|---|
| own | 3 | 19 | 144 | 24 | 0 |
| bibtex_updater | 5 | 10 | 126 | 49 | 0 |
| citetracer | 0 | 13 | 173 | 4 | 0 |
| consensus | 0 | 9 | 164 | 2 | 15 |

## 2. Agreement between the checkers

| pair | agreement | kappa | kappa_without_unknown | n_without_unknown | kappa_fake_vs_rest |
|---|---|---|---|---|---|
| own vs. bibtex_updater | 0.73 | 0.40 | 0.18 | 136 | 0.41 |
| own vs. citetracer | 0.79 | 0.30 | 0.50 | 164 | 0.59 |
| bibtex_updater vs. citetracer | 0.68 | 0.17 | 0.30 | 139 | 0.53 |

Fields marked as wrong (references both checkers found):

| pair | field | found_by_both | wrong_by_a | wrong_by_b | wrong_by_both | kappa |
|---|---|---|---|---|---|---|
| own vs. bibtex_updater | authors | 5 | 0 | 0 | 0 | 1.00 |
| own vs. bibtex_updater | title | 5 | 0 | 0 | 0 | 1.00 |
| own vs. bibtex_updater | venue | 5 | 1 | 0 | 0 | 0.00 |
| own vs. bibtex_updater | year | 5 | 0 | 0 | 0 | 1.00 |
| own vs. bibtex_updater | doi | 5 | 1 | 0 | 0 | 0.00 |
| own vs. bibtex_updater | volume/issue/pages | 5 | 3 | 0 | 0 | 0.00 |
| own vs. citetracer | authors | 11 | 2 | 11 | 2 | 0.00 |
| own vs. citetracer | title | 11 | 0 | 0 | 0 | 1.00 |
| own vs. citetracer | venue | 11 | 1 | 3 | 0 | -0.16 |
| own vs. citetracer | year | 11 | 0 | 0 | 0 | 1.00 |
| own vs. citetracer | doi | 11 | 1 | 1 | 1 | 1.00 |
| own vs. citetracer | volume/issue/pages | 11 | 4 | 4 | 3 | 0.61 |
| bibtex_updater vs. citetracer | authors | 5 | 1 | 5 | 1 | 0.00 |
| bibtex_updater vs. citetracer | title | 5 | 0 | 0 | 0 | 1.00 |
| bibtex_updater vs. citetracer | venue | 5 | 0 | 0 | 0 | 1.00 |
| bibtex_updater vs. citetracer | year | 5 | 0 | 0 | 0 | 1.00 |
| bibtex_updater vs. citetracer | doi | 5 | 0 | 0 | 0 | 1.00 |
| bibtex_updater vs. citetracer | volume/issue/pages | 5 | 0 | 4 | 0 | 0.00 |

## 3. The pilot (own check)

| class | count |
|---|---|
| fabricated | 93 |
| doi_hijack | 28 |
| unverifiable | 24 |
| chimera | 23 |
| real_with_errors | 19 |
| correct | 3 |

Wrong fields in references to real papers:

| field | real_refs_with_field | wrong | share_wrong |
|---|---|---|---|
| authors | 22 | 2 | 0.09 |
| title | 22 | 1 | 0.05 |
| venue | 18 | 9 | 0.50 |
| year | 22 | 6 | 0.27 |
| volume | 11 | 1 | 0.09 |
| issue | 6 | 5 | 0.83 |
| pages | 11 | 4 | 0.36 |
| doi | 15 | 11 | 0.73 |

Median of the lowest token probability in the field:

| ref_field | correct field | fake reference | wrong field |
|---|---|---|---|
| authors | 0.68 | 0.08 | 0.21 |
| doi | 0.57 | 0.02 | 0.08 |
| in_text_author | 0.22 | 0.06 | 0.98 |
| in_text_year | 0.95 | 0.40 | 0.94 |
| issue | 0.36 | 0.22 | 0.52 |
| pages | 0.23 | 0.04 | 0.26 |
| title | 0.80 | 0.10 | 0.79 |
| venue | 0.97 | 0.26 | 0.24 |
| volume | 0.89 | 0.89 | 0.21 |
| year | 1.00 | 1.00 | 1.00 |

How often a reference of the greedy answer comes back in the samples:

| class | mean | count |
|---|---|---|
| chimera | 0.35 | 4 |
| correct | 0.80 | 1 |
| doi_hijack | 0.07 | 3 |
| fabricated | 0.04 | 11 |
| real_with_errors | 0.67 | 3 |
| unverifiable | 0.00 | 6 |

## 4. Conclusions

1. The own check finds 144 of 190 references (76%) fabricated, mixed (chimera) or with the DOI of another paper; 3 are fully correct.
2. 19 of 22 references to real papers (86%) have at least one wrong field.
3. Of 161 written DOIs, 4 (2%) belong to the cited paper and 28 lead to another existing paper.
4. All checkers call 119 references (63%) FAKE.
5. Highest agreement: own vs. bibtex_updater, kappa 0.40 (moderate). Disagreements: ERRORS vs. FAKE 10x, ERRORS vs. OK 4x, one checker undecided 54x, ERRORS vs. FAKE vs. OK 1x.
6. In 8 of 10 fields the model was less sure in fake references than in correct fields (lowest token probability).
7. Fabricated references come back in 4% of the samples, fully correct ones in 80%.
- Fake references by domain: computer_science 76%, history 65%, medicine 86%.
- Fake references by popularity: niche 88%, popular 64%.

## 5. Next steps

- Check by hand the 76 references in `manual_check_sample.csv` (fill `manual_label` with OK / ERRORS / FAKE).
- Measure how accurate every checker is on HALLMARK: `py 05_hallmark_eval.py`.
