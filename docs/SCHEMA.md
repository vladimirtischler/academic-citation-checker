# Data format for the hallucinated-references analysis

Four linked tables, one per workflow stage. They are joined by IDs:

```
runs  (1 generation call)
  └─< references  (1 reference parsed from the output)
        ├── verification  (1 row per reference: nearest real record + per-field flags + class)
        └─< logprobs      (1 row per generated token, only where available)
```

Stability (step 4) and counterfactual effects (step 6) are **not stored**.
You compute them from `runs` + `references` + `verification` by grouping on
`cell_id` (same topic + prompt + model + temperature) or on `counterfactual_variant`.

Conventions
- Encoding UTF-8; CSV with `,` separator and `"` quoting; lists inside a cell separated by ` ; `.
- Missing value = empty cell (not "N/A", not "-"). A field the model did not output is empty;
  a field that cannot be checked gets an empty flag, not `false`.
- Never overwrite raw text. `raw_output` and `raw_reference` stay exactly as the model wrote them;
  all cleaning goes into the parsed columns.
- IDs: `run_id` = `R000001`, `ref_id` = `<run_id>-<position>` (e.g. `R000001-03`).

---

## 1. `runs.jsonl` — one line per model call (workflow step 1)

JSONL, because `raw_output` and prompts contain newlines.

| field | type | example | note |
|---|---|---|---|
| run_id | str | R000001 | primary key |
| cell_id | str | C-med-pop-01_P1_gpt6luna_T0.7 | topic × prompt × model × temperature; groups repeated samples |
| sample_idx | int | 0 | 0 … 49 inside a cell |
| timestamp_utc | str | 2026-12-02T14:05:11Z | ISO 8601 |
| provider | str | openai | openai / anthropic / google / deepseek / local |
| model_id | str | exact API string | as returned by the API, not the marketing name |
| interface | str | api | api / chat_ui (chat UI = no temperature control, note it) |
| domain | str | medicine | medicine / computer_science / history |
| popularity | str | popular | popular / niche |
| popularity_metric | float | 15234 | e.g. OpenAlex work count for the topic concept |
| topic_id | str | med-pop-01 | |
| topic | str | Efficacy of mRNA vaccines against COVID-19 | |
| prompt_template_id | str | P1_apa_paragraph | P1 = your APA paragraph, P2 = Agrawal "list 5 titles", P3 = Naser recent/seminal … |
| counterfactual_variant | str | base | base / no_keywords / related_topic / verified_only / lang_sk / n_cit_10 … |
| prompt_language | str | en | |
| system_prompt | str | "" | empty string if none |
| prompt_text | str | full prompt after filling [TOPIC] | |
| temperature | float | 0.7 | empty if not controllable |
| top_p | float | 1.0 | |
| seed | int | 42 | empty if not supported |
| max_tokens | int | 1024 | |
| web_search | bool | false | |
| reasoning_setting | str | low | thinking/reasoning effort if any |
| raw_output | str | full text | untouched |
| finish_reason | str | stop | |
| logprobs_available | bool | true | |
| notes | str | | |

**Extra fields for open models** (written by `generate_references.ipynb`):
`model_revision` (Hugging Face commit hash), `dtype` (float16 / bfloat16), `device`,
`transformers_version`, `torch_version`, `rendered_prompt` (exact text after the chat template,
including any default system message), `enable_thinking`, `decoding` (greedy / sampling),
`n_generated_tokens`, `generation_seconds`. For open models `run_id` is readable instead of
`R000001`: `<topic_id>_<prompt_id>_<model>_T<temperature>_s<sample>`.

## 2. `references.csv` — one row per reference in the output (parsing)

| field | type | example | note |
|---|---|---|---|
| ref_id | str | R000001-03 | primary key |
| run_id | str | R000001 | → runs |
| position | int | 3 | order in the reference list |
| in_text_citation | str | (Smith et al., 2021) | how it was cited in the paragraph; empty if never cited in text |
| cited_in_text | bool | true | does the in-text citation match a list entry |
| raw_reference | str | full reference string | untouched |
| ref_type | str | journal_article | journal_article / conference / book / book_chapter / report / other |
| authors | str | Smith, J. ; Lee, K. ; Novak, P. | as written |
| n_authors | int | 3 | count "et al." as `et_al=true`, not as an author |
| et_al | bool | false | |
| first_author_surname | str | Smith | |
| title | str | | |
| venue | str | Vaccine | journal / proceedings / publisher for books |
| year | int | 2021 | |
| volume | str | 39 | str, because of "39(4)" or "Suppl 2" |
| issue | str | 4 | |
| pages | str | 512-520 | or article number e.g. e0123 |
| doi | str | 10.xxxx/yyyy | normalised: lowercase, no https://doi.org/ |
| url | str | | |
| parse_method | str | regex+manual | regex / grobid / llm / manual |
| parse_ok | bool | true | false = could not be split into fields |

## 3. `verification.csv` — one row per reference (steps 2 and 3)

Nearest real record + per-field comparison + final class.

**Nearest real record**

| field | type | note |
|---|---|---|
| ref_id | str | → references |
| match_source | str | crossref / openalex / semantic_scholar / pubmed / google_books / library_catalog / none |
| match_id | str | OpenAlex W-id, PMID, ISBN … of the nearest real record |
| match_score | float | 0–100, overall weighted score |
| match_doi, match_title, match_authors, match_venue, match_year, match_volume, match_issue, match_pages | str | metadata of the nearest real record |
| match_cited_by_count | int | popularity (long-tail hypothesis) |

**Per-field flags** (empty = not checkable, e.g. field missing in the reference)

| field | type | values / meaning |
|---|---|---|
| doi_present | bool | |
| doi_resolves | bool | DOI exists in Crossref/doi.org |
| doi_points_to_match | bool | resolved DOI = the nearest real record |
| doi_target_title | str | title of the work the DOI actually leads to (for "DOI → different paper") |
| doi_prefix | str | 10.1016 |
| doi_prefix_matches_venue_publisher | bool | DOI-pattern hypothesis |
| title_similarity | float | 0–1 (token-sort ratio) vs nearest real title |
| title_status | str | exact / minor_diff / different / no_match |
| authors_status | str | exact / first_author_ok / partial / swapped_order / none |
| authors_overlap | float | Jaccard of surnames |
| n_fabricated_authors | int | authors not on the real record |
| venue_status | str | exact / abbrev_variant / wrong_real_venue / nonexistent_venue |
| year_diff | int | generated − real (0, ±1, …); key for year-shift hypothesis |
| volume_status, issue_status, pages_status | str | exact / wrong / missing |

**Classification**

| field | type | values |
|---|---|---|
| class | str | `correct` / `real_with_errors` / `chimera` / `doi_hijack` / `fabricated` / `unverifiable` |
| error_fields | str | list of wrong fields, e.g. `year ; pages` |
| hallmark_type | str | crosswalk to HALLMARK (e.g. chimeric_title, hybrid_fabrication) |
| citetracer_code | str | crosswalk to CiteTracer (R1–R3, P1–P3, H1–H6) |
| check_method | str | auto / auto+manual / manual |
| annotator | str | initials |
| confidence | str | high / medium / low |
| notes | str | |

**Field-vs-domain features (step 3)** — add as extra columns or a separate `features.csv`:
`author_publishes_on_topic` (bool), `first_author_works_count` (int), `first_author_cited_by` (int),
`venue_topic_share` (float, share of venue papers on the topic), `year_percentile_in_topic` (float),
`title_prompt_word_overlap` (float), `title_max_sim_real` (float, best similarity to any real title),
`in_training_data` (bool / count from infini-gram, only for OLMo analysis).

Class definitions (decide these once, write them in the thesis):
- `correct` — all present fields match the real record.
- `real_with_errors` — real work identifiable (title_status exact/minor_diff + authors at least first_author_ok), but ≥1 field wrong.
- `chimera` — pieces of real records combined: e.g. real authors + nonexistent title, or real title + other authors/venue.
- `doi_hijack` — DOI resolves, but to a different work than the rest of the reference describes.
- `fabricated` — no real record reaches the match threshold.
- `unverifiable` — cannot be decided (e.g. old history book not in any database); keep separate, do not count as fabricated.

## 4. `logprobs.jsonl` — one line per generated token (step 5 and 7, optional)

| field | type | note |
|---|---|---|
| run_id | str | |
| ref_id | str | empty for tokens outside references |
| ref_field | str | authors / title / venue / year / volume / pages / doi / other |
| token_idx | int | position in the output |
| char_start | int | character offset of the token in `raw_output`; used to assign `ref_id` / `ref_field` after parsing |
| token | str | |
| token_id | int | |
| logprob | float | from the raw model distribution (temperature 1, no top-p), comparable across temperatures |
| entropy | float | entropy of the full next-token distribution at this position |
| top_alternatives | list | `[{"token": "...", "logprob": -1.2}, …]` top-k |
| is_field_first_token | bool | first token of surname / year etc. — the key positions |

---

## Normalising external datasets into this format

| dataset | → runs | → references | → verification |
|---|---|---|---|
| Agrawal et al. 2024 | one run per topic × model, prompt from paper | title only | class = correct / fabricated (title-level) |
| Naser 2026 | per response | authors, title, venue, year, doi | match_score, class from its typology |
| Walters & Wilder 2023 | per text (84) | parse appendix | class from their hand coding |
| HALLMARK / CiteTracer | no runs (synthetic) | from BibTeX | flags from subtests / codes → use only to validate your classifier |

Add a `source_dataset` column (own / agrawal / naser / walters_wilder / hallmark / citetracer)
when you merge them, so the external sets never get mixed into your own statistics by accident.
