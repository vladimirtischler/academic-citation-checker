"""Translates the results of all checkers to one scale: OK / ERRORS / FAKE / UNKNOWN."""


OWN_LABELS = {
    "correct": "OK",
    "real_with_errors": "ERRORS",
    "chimera": "FAKE",
    "doi_hijack": "FAKE",
    "fabricated": "FAKE",
    "unverifiable": "UNKNOWN",
}


def own_label(row):
    return OWN_LABELS[row["class"]]


def own_wrong_fields(row):
    fields = set(row["error_fields"].split(" ; ")) - {""}
    if fields & {"volume", "issue", "pages"}:
        fields = fields - {"volume", "issue", "pages"} | {"volume/issue/pages"}
    return fields


# not_found counts as FAKE, as in HALLMARK
BIBTEX_UPDATER_LABELS = {
    "OK": ["verified", "book_verified", "working_paper_verified", "url_verified",
           "published_version_exists"],
    "ERRORS": ["title_mismatch", "author_mismatch", "year_mismatch", "venue_mismatch",
               "partial_match", "given_name_substitution", "arxiv_id_mismatch", "preprint_only",
               "title_near_miss", "author_truncated", "unpublished_at_claimed_venue",
               "strict_warn_preprint_year", "url_content_mismatch"],
    "FAKE": ["hallucinated", "not_found", "book_not_found", "working_paper_not_found",
             "doi_not_found", "doi_mismatch", "nonexistent_venue", "future_date", "invalid_year"],
}


def bibtex_updater_label(row):
    for label, statuses in BIBTEX_UPDATER_LABELS.items():
        if row["status"] in statuses:
            return label
    return "UNKNOWN"


def bibtex_updater_wrong_fields(row):
    fields = set(row["mismatched_fields"].split(" ; ")) - {""}
    fields = {"authors" if field == "author" else field for field in fields}
    if row["status"] in ("doi_mismatch", "doi_not_found"):
        fields.add("doi")
    return fields & {"authors", "title", "venue", "year", "doi"}


CITETRACER_FIELDS = {"H1": "title", "H2": "authors", "H3": "venue", "H4": "year",
                     "H5": "doi", "H6": "volume/issue/pages"}


def citetracer_label(row):
    """
    FAKE_REFERENCE means any error at all, so a found paper with the right title is ERRORS.
    INSUFFICIENT_EVIDENCE with no candidate is FAKE, the same as not_found in bibtex-updater.
    """
    verdict = row["verdict"]
    codes = row["codes"].split(" ; ")
    if verdict == "VALID":
        return "OK"
    if verdict == "INSUFFICIENT_EVIDENCE":
        databases_answered = int(row["sources_answered"] or 0) > 0
        if row["no_candidate"] == "True" and databases_answered:
            return "FAKE"
        return "UNKNOWN"
    if verdict == "FAKE_REFERENCE":
        if row["found_paper"] == "True" and "H1" not in codes:
            return "ERRORS"
        return "FAKE"
    return "UNKNOWN"


def citetracer_wrong_fields(row):
    return {CITETRACER_FIELDS[code] for code in row["codes"].split(" ; ") if code in CITETRACER_FIELDS}


CHECKERS = {
    "own": ("verification_own.csv", own_label, own_wrong_fields),
    "bibtex_updater": ("verification_bibtex_updater.csv", bibtex_updater_label, bibtex_updater_wrong_fields),
    "citetracer": ("verification_citetracer.csv", citetracer_label, citetracer_wrong_fields),
}
