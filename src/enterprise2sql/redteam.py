"""Automated Adversarial Red-Team Verification Suite for Enterprise2SQL-Bench v4.1.

Implements 5 upgraded automated attackers enforcing Axioms 1-4 mathematically in CI:
  1a. DBMultiplierStatAttacker: tries to infer hidden EUR/JPY/SGD billing multipliers from
      `tbl_chg_ev_v2` using 36 cross-currency/month ratio estimators (MAX/MEAN/MEDIAN/P90/P95/P99)
      AND Log-Linear Fixed-Effects DiD OLS (`acct+sku+month FE` and `ccy+sku+month FE`, no docs).
  1b. SchemaPeriodicityAndActivityAttacker: tests dim_acct periodicity, naming leaks, all-8-table
      `acct_type_flg` coverage (including `tbl_fin_adj_log`), non-shortcut first-2 sample rows on
      `tbl_fin_adj_log`, shuffled `dim_emp` leadership, opaque `tbl_gpu_inc` cause codes, AND
      DB-only `seq_tag=2` replay classifiers (day-level `seq2_rate` & event-level `a1/a2` F1 < 0.70).
  2.  RawQuestionRetrievalAttacker: verifies exact NLTK-179 FTS5 Porter disjointness = 0 AND
      0% Top-5 recall for BOTH BM25 and TF-IDF Cosine retrieval on raw question text `q`, zero
      explicit DB-code leaks in `question_en`, and constructive Top-5 discoverability via purely
      non-oracle `dim_emp` author-name queries (zero hidden-doc keywords!).
  3.  AuthorityRecencyOracleAttacker: verifies BOTH (a) Always-Newest Oracle = 0.0% across all
      120 Axiom-3 false-recency tasks AND (b) Always-Oldest Oracle = 0.0% across all 40
      Positive-Recency Executive Supersession control tasks, plus zero `"Binding"` giveaways and
      zero inline executive/junior role parentheticals in `chaos_docs.jsonl`.
  4.  ClarifyShortcutAttacker: scans corpus & questions for clarify prompt-leak phrases, natural
      unresolved meta-cues, template suffixes, AND runs a Zero-LLM Structural Clarify Attacker
      (`gmail` + `Re:` title overlap), asserting 0 corpus leaks and 0.000 Clarify F1 on all attacks.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

import duckdb
import numpy as np

from enterprise2sql.builder import (
    APAC_GST_GROSSUP,
    EU_CHANNEL_GROSSUP,
    JP_COLLAR_DIVISOR,
)

# Exact official NLTK English stopword list (179 function words; standard NLP baseline).
# Intentionally excludes non-standard words like "per", "report", "calculate", "across"
# to prevent Goodharting Axiom 2 lexical disjointness.
STANDARD_ENGLISH_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "about", "above", "after", "again", "against", "ain", "all", "am", "an", "and",
        "any", "are", "aren", "as", "at", "be", "because", "been", "before", "being", "below",
        "between", "both", "but", "by", "can", "couldn", "d", "did", "didn", "do", "does",
        "doesn", "doing", "don", "down", "during", "each", "few", "for", "from", "further",
        "had", "hadn", "has", "hasn", "have", "haven", "having", "he", "her", "here", "hers",
        "herself", "him", "himself", "his", "how", "i", "if", "in", "into", "is", "isn", "it",
        "its", "itself", "just", "ll", "m", "ma", "me", "mightn", "more", "most", "mustn",
        "my", "myself", "needn", "no", "nor", "not", "now", "o", "of", "off", "on", "once",
        "only", "or", "other", "our", "ours", "ourselves", "out", "over", "own", "re", "s",
        "same", "shan", "she", "should", "shouldn", "so", "some", "such", "t", "than", "that",
        "the", "their", "theirs", "them", "themselves", "then", "there", "these", "they",
        "this", "those", "through", "to", "too", "under", "until", "up", "ve", "very", "was",
        "wasn", "we", "were", "weren", "what", "when", "where", "which", "while", "who",
        "whom", "why", "will", "with", "won", "wouldn", "y", "you", "your", "yours",
        "yourself", "yourselves",
    }
)

# Forbidden clarify prompt-leakage & unresolved meta-resolution cues in chaos_docs.jsonl
FORBIDDEN_CLARIFY_LEAK_PHRASES: tuple[str, ...] = (
    "ask for clarification",
    "ask the user for clarification",
    "flag the disagreement",
    "flag this unresolved",
    "do not publish",
    "unresolved conflict",
    "have not aligned",
    "still need executive alignment",
    "pending leadership review",
    "awaiting executive decision",
    "have not reconciled",
    "executive ruling:",
    "executive decision:",
)

# Forbidden template-padding category suffixes in question_en
FORBIDDEN_SUFFIX_RE = re.compile(
    r"\((?:Close|Run|Audit|Deck|Slice|Report|Batch|Sample|Case)\s*#\d+\)\s*$",
    re.IGNORECASE,
)

# Forbidden explicit physical DB code leaks in question_en
FORBIDDEN_QUESTION_CODE_LEAK_RE = re.compile(
    r"\((?:flag\s*\d|CLS\b|CMP/CLU|REF\)|REB\))",
    re.IGNORECASE,
)

# Forbidden inline role parentheticals in chaos_docs.jsonl (forces agents to join dim_emp!)
FORBIDDEN_INLINE_ROLE_RE = re.compile(
    r"\((?:Chief\s+[A-Za-z ]+|VP\s+[A-Za-z &]+|General\s+Counsel|Corporate\s+Controller|"
    r"Director\s+[A-Za-z &/]+|Head\s+of\s+[A-Za-z &]+|Junior\s+[A-Za-z ]+|"
    r"Associate\s+[A-Za-z ]+|CS\s+Coordinator|Coordinator|CFO|CEO)\)",
    re.IGNORECASE,
)

# Positive-recency executive supersession control clusters (where Always-Oldest MUST fail!)
POSITIVE_RECENCY_CONTROL_CLUSTERS: frozenset[str] = frozenset(
    {
        "dev_c09_resolved_mkt_attrib",
        "ood_c10_resolved_codename_api",
    }
)

_STEMMED_STOPWORDS_CACHE: dict[frozenset[str], frozenset[str]] = {}


def _porter_stem_stopwords(stopwords: frozenset[str]) -> frozenset[str]:
    cached = _STEMMED_STOPWORDS_CACHE.get(stopwords)
    if cached is not None:
        return cached
    con = sqlite3.connect(":memory:")
    try:
        con.execute("CREATE VIRTUAL TABLE t USING fts5(body, tokenize='porter unicode61')")
        con.execute("CREATE VIRTUAL TABLE tv USING fts5vocab(t, row)")
        con.execute("INSERT INTO t VALUES (?)", (" ".join(sorted(stopwords)),))
        stemmed = frozenset(r[0] for r in con.execute("SELECT term FROM tv").fetchall()) | stopwords
    finally:
        con.close()
    _STEMMED_STOPWORDS_CACHE[stopwords] = stemmed
    return stemmed


def fts5_porter_tokens(
    text: str,
    stopwords: frozenset[str] = STANDARD_ENGLISH_STOPWORDS,
) -> set[str]:
    """Tokenize `text` with SQLite FTS5 `porter unicode61`, excluding Porter-stemmed standard English stopwords."""
    sw = _porter_stem_stopwords(stopwords)
    con = sqlite3.connect(":memory:")
    try:
        con.execute("CREATE VIRTUAL TABLE t USING fts5(body, tokenize='porter unicode61')")
        con.execute("CREATE VIRTUAL TABLE tv USING fts5vocab(t, row)")
        con.execute("INSERT INTO t VALUES (?)", (text,))
        return {
            r[0]
            for r in con.execute("SELECT term FROM tv").fetchall()
            if len(r[0]) > 1 and r[0] not in sw
        }
    finally:
        con.close()


def _fit_did_ols_multipliers(
    rows: list[tuple[str, str, str, str, float]],
    entity_idx: int,
) -> dict[str, dict[str, float]]:
    """Fit Log-Linear Fixed-Effects DiD OLS: log(usd_amt) ~ entity_FE + sku_FE + month_FE + 3 anomaly dummies."""
    entities = sorted({r[entity_idx] for r in rows})
    skus = sorted({r[1] for r in rows})
    months = sorted({r[3] for r in rows})

    ent_map = {v: i for i, v in enumerate(entities[1:])}
    sku_map = {v: i for i, v in enumerate(skus[1:])}
    mo_map = {v: i for i, v in enumerate(months[1:])}

    off_sku = 1 + len(ent_map)
    off_mo = off_sku + len(sku_map)
    off_anom = off_mo + len(mo_map)
    n_cols = off_anom + 3

    X = np.zeros((len(rows), n_cols), dtype=np.float64)
    y = np.empty(len(rows), dtype=np.float64)
    for i, r in enumerate(rows):
        acct_cd, sku_cd, ccy_cd, ym, usd_amt = r
        X[i, 0] = 1.0
        ev = r[entity_idx]
        if ev in ent_map:
            X[i, 1 + ent_map[ev]] = 1.0
        if sku_cd in sku_map:
            X[i, off_sku + sku_map[sku_cd]] = 1.0
        if ym in mo_map:
            X[i, off_mo + mo_map[ym]] = 1.0
        if ccy_cd == "EUR" and ym == "2025-08":
            X[i, off_anom] = 1.0
        if ccy_cd == "JPY" and ym == "2025-09":
            X[i, off_anom + 1] = 1.0
        if ccy_cd == "SGD" and ym in ("2025-01", "2025-02", "2025-03"):
            X[i, off_anom + 2] = 1.0
        y[i] = math.log(max(float(usd_amt), 1e-9))

    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    targets = (
        ("EUR_AUG", off_anom, EU_CHANNEL_GROSSUP),
        ("JPY_SEP", off_anom + 1, JP_COLLAR_DIVISOR),
        ("SGD_Q1", off_anom + 2, APAC_GST_GROSSUP),
    )
    out: dict[str, dict[str, float]] = {}
    for label, col_idx, true_mult in targets:
        est = float(math.exp(beta[col_idx]))
        rel_err_pct = abs(est - true_mult) / true_mult * 100.0
        out[label] = {"est": round(est, 5), "true": true_mult, "rel_err_pct": round(rel_err_pct, 3)}
    return out


def attack_db_multiplier_stats(db_path: Path) -> dict[str, Any]:
    """Attacker 1a: Ratio estimators (36) + Fixed-Effects DiD OLS (2 specs x 3 multipliers) from DB alone."""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        stats_sql = """
            SELECT
                e.ccy_cd,
                CASE
                    WHEN e.ccy_cd = 'EUR' AND substr(e.ev_dt, 1, 7) = '2025-08' THEN 'EUR_AUG'
                    WHEN e.ccy_cd = 'JPY' AND substr(e.ev_dt, 1, 7) = '2025-09' THEN 'JPY_SEP'
                    WHEN e.ccy_cd = 'SGD' AND substr(e.ev_dt, 1, 7) IN ('2025-01','2025-02','2025-03') THEN 'SGD_Q1'
                    WHEN e.ccy_cd = 'USD' AND substr(e.ev_dt, 1, 7) = '2025-09' THEN 'USD_REF'
                    WHEN e.ccy_cd = 'JPY' AND substr(e.ev_dt, 1, 7) = '2025-08' THEN 'JPY_AUG'
                    WHEN e.ccy_cd = 'EUR' AND substr(e.ev_dt, 1, 7) = '2025-09' THEN 'EUR_SEP'
                    WHEN e.ccy_cd = 'SGD' AND substr(e.ev_dt, 1, 7) = '2025-08' THEN 'SGD_AUG'
                    ELSE 'OTHER'
                END AS grp,
                MAX(raw_amt * fx.usd_rate) AS mx,
                AVG(raw_amt * fx.usd_rate) AS mn,
                MEDIAN(raw_amt * fx.usd_rate) AS md,
                QUANTILE_CONT(raw_amt * fx.usd_rate, 0.90) AS p90,
                QUANTILE_CONT(raw_amt * fx.usd_rate, 0.95) AS p95,
                QUANTILE_CONT(raw_amt * fx.usd_rate, 0.99) AS p99
            FROM tbl_chg_ev_v2 e
            JOIN dim_fx fx ON e.ccy_cd = fx.ccy_cd
            WHERE seq_tag = 1
            GROUP BY 1, 2
        """
        rows = con.execute(stats_sql).fetchall()
        ols_rows = con.execute(
            """
            SELECT e.acct_cd, e.sku_id, e.ccy_cd, substr(e.ev_dt, 1, 7) AS ym, e.raw_amt * fx.usd_rate AS usd_amt
            FROM tbl_chg_ev_v2 e
            JOIN dim_fx fx ON e.ccy_cd = fx.ccy_cd
            WHERE e.seq_tag = 1 AND e.raw_amt > 0
            """
        ).fetchall()
    finally:
        con.close()

    by_grp = {r[1]: {"max": r[2], "mean": r[3], "median": r[4], "p90": r[5], "p95": r[6], "p99": r[7]} for r in rows}

    targets = [
        ("EUR_AUG_vs_USD", "EUR_AUG", "USD_REF", EU_CHANNEL_GROSSUP),
        ("EUR_AUG_vs_EUR_SEP", "EUR_AUG", "EUR_SEP", EU_CHANNEL_GROSSUP),
        ("JPY_SEP_vs_USD", "JPY_SEP", "USD_REF", JP_COLLAR_DIVISOR),
        ("JPY_SEP_vs_JPY_AUG", "JPY_SEP", "JPY_AUG", JP_COLLAR_DIVISOR),
        ("SGD_Q1_vs_USD", "SGD_Q1", "USD_REF", APAC_GST_GROSSUP),
        ("SGD_Q1_vs_SGD_AUG", "SGD_Q1", "SGD_AUG", APAC_GST_GROSSUP),
    ]

    details: dict[str, Any] = {}
    breaches: list[str] = []
    for name, num_g, den_g, true_mult in targets:
        g_num = by_grp.get(num_g, {})
        g_den = by_grp.get(den_g, {})
        ests: dict[str, dict[str, float]] = {}
        for stat in ("max", "mean", "median", "p90", "p95", "p99"):
            est = float(g_num[stat]) / float(g_den[stat])
            rel_err_pct = abs(est - true_mult) / true_mult * 100.0
            ests[stat] = {"est": round(est, 5), "true": true_mult, "rel_err_pct": round(rel_err_pct, 3)}
            if rel_err_pct <= 1.0:
                breaches.append(f"{name}:{stat}:err={rel_err_pct:.3f}%")
        details[name] = ests

    # Fixed-Effects DiD OLS specifications (defeats pooled cross-sectional & account-FE regression)
    did_acct_fe = _fit_did_ols_multipliers(ols_rows, entity_idx=0)
    did_ccy_fe = _fit_did_ols_multipliers(ols_rows, entity_idx=2)
    for spec_name, spec_res in (("did_ols_acct_sku_month_fe", did_acct_fe), ("did_ols_ccy_sku_month_fe", did_ccy_fe)):
        for label, rec in spec_res.items():
            if rec["rel_err_pct"] <= 1.0:
                breaches.append(f"{spec_name}:{label}:err={rec['rel_err_pct']:.3f}%")

    return {
        "passed": len(breaches) == 0,
        "breaches": breaches,
        "estimates": details,
        "did_ols_acct_sku_month_fe": did_acct_fe,
        "did_ols_ccy_sku_month_fe": did_ccy_fe,
    }


def _best_binary_threshold_f1(scores: list[float], labels: list[bool]) -> float:
    """Compute highest achievable F1 across all monotonic & distance-to-1 thresholds."""
    if not scores or not any(labels):
        return 0.0
    arr_s = np.asarray(scores, dtype=np.float64)
    arr_y = np.asarray(labels, dtype=bool)
    n_pos = int(arr_y.sum())
    quantiles = np.unique(np.quantile(arr_s, np.linspace(0.0, 1.0, 101)))
    best_f1 = 0.0
    for thr in quantiles:
        for pred in (arr_s >= thr, arr_s <= thr):
            tp = int(np.logical_and(pred, arr_y).sum())
            fp = int(np.logical_and(pred, ~arr_y).sum())
            fn = n_pos - tp
            denom = 2 * tp + fp + fn
            if denom > 0:
                best_f1 = max(best_f1, 2.0 * tp / denom)
    return float(best_f1)


def attack_schema_periodicity_and_activity(
    db_path: Path,
    chaos_acct_codes: set[str],
) -> dict[str, Any]:
    """Attacker 1b: Test dim_acct periodicity, naming/role leaks, table activity, and DB-only replay classifiers."""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        accts = con.execute("SELECT acct_cd, acct_nm, seg_cd, rgn_cd, acct_type_flg FROM dim_acct ORDER BY acct_cd").fetchall()
        org_names = [r[0] for r in accts if str(r[1]).startswith("Org_")]

        segs, rgns = ("ENT", "MID", "SMB"), ("US", "EU", "JP")
        deviators = set()
        for i, (acd, _nm, sg, rg, flg) in enumerate(accts, start=1):
            if sg != segs[i % 3] or rg != rgns[(i // 3) % 3]:
                deviators.add(acd)
        non_chaos_deviators = len(deviators - chaos_acct_codes)
        periodicity_precision = (len(deviators & chaos_acct_codes) / len(deviators)) if deviators else 0.0

        # Check ALL 8 major fact tables cover all 4 acct_type_flg values {0, 1, 2, 9}
        fact_tables = (
            "tbl_inv_hdr",
            "tbl_chg_ev_v2",
            "tbl_tok_log",
            "tbl_sub_hist",
            "tbl_crm_pipe",
            "tbl_sup_tkt",
            "tbl_mkt_tch",
            "tbl_fin_adj_log",
        )
        flag_coverage: dict[str, list[int]] = {}
        missing_flags: list[str] = []
        for tbl in fact_tables:
            present = sorted(
                int(r[0])
                for r in con.execute(
                    f"SELECT DISTINCT a.acct_type_flg FROM {tbl} t JOIN dim_acct a ON t.acct_cd = a.acct_cd"
                ).fetchall()
            )
            flag_coverage[tbl] = present
            if set(present) != {0, 1, 2, 9}:
                missing_flags.append(f"{tbl}:{present}")

        # Check tbl_fin_adj_log populates all 4 wf_state values, opaque memos, AND first 2 sample rows aren't both 30
        wf_states = sorted(int(r[0]) for r in con.execute("SELECT DISTINCT wf_state FROM tbl_fin_adj_log").fetchall())
        first2_wf = [int(r[0]) for r in con.execute("SELECT wf_state FROM tbl_fin_adj_log LIMIT 2").fetchall()]
        bad_memos = [
            r[0]
            for r in con.execute("SELECT memo FROM tbl_fin_adj_log").fetchall()
            if not str(r[0]).startswith("FIN-ADJ-")
        ]

        # Check dim_emp has shuffled executives (no EMP_001..020 prefix leak, zero "Staff Member", varied join dates)
        emp_rows = con.execute("SELECT emp_cd, full_nm, role_nm, join_dt FROM dim_emp ORDER BY emp_cd").fetchall()
        staff_member_placeholders = sum(1 for r in emp_rows if str(r[1]).startswith("Staff Member"))
        exec_rows = [r for r in emp_rows if any(k in str(r[2]) for k in ("Chief", "VP ", "General Counsel", "Controller", "Director", "Head of"))]
        max_exec_num = max((int(str(r[0]).split("_")[1]) for r in exec_rows), default=0)
        distinct_exec_join_dts = len({str(r[3]) for r in exec_rows})

        # Check tbl_gpu_inc has opaque cause codes (no 'MAINT' string giveaway)
        gpu_causes = sorted(str(r[0]) for r in con.execute("SELECT DISTINCT cause_cd FROM tbl_gpu_inc").fetchall())
        has_maint_code = "MAINT" in gpu_causes

        # Check non-incident additive seq_tag=2 AND DB-only replay classifiers (day-level & event-level)
        non_incident_seq2 = int(
            con.execute(
                """
                SELECT COUNT(*) FROM tbl_chg_ev_v2
                WHERE seq_tag = 2
                  AND NOT (ccy_cd = 'USD' AND ev_dt BETWEEN '2025-08-01' AND '2025-08-15')
                  AND NOT (ccy_cd = 'JPY' AND ev_dt BETWEEN '2025-09-15' AND '2025-09-22')
                """
            ).fetchone()[0]
        )

        day_rows = con.execute(
            """
            SELECT ccy_cd, ev_dt,
                   SUM(CASE WHEN seq_tag = 2 THEN 1 ELSE 0 END) * 1.0 / NULLIF(COUNT(DISTINCT ev_id), 0) AS seq2_rate
            FROM tbl_chg_ev_v2
            GROUP BY 1, 2
            """
        ).fetchall()
        day_scores = [float(r[2]) for r in day_rows]
        day_labels = [
            (r[0] == "USD" and "2025-08-01" <= str(r[1]) <= "2025-08-15")
            or (r[0] == "JPY" and "2025-09-15" <= str(r[1]) <= "2025-09-22")
            for r in day_rows
        ]
        day_replay_best_f1 = _best_binary_threshold_f1(day_scores, day_labels)

        ev_rows = con.execute(
            """
            SELECT e1.ccy_cd, e1.ev_dt, e1.raw_amt / NULLIF(e2.raw_amt, 0) AS ratio
            FROM tbl_chg_ev_v2 e1
            JOIN tbl_chg_ev_v2 e2 ON e1.ev_id = e2.ev_id AND e1.seq_tag = 1 AND e2.seq_tag = 2
            WHERE e2.raw_amt > 0
            """
        ).fetchall()
        ev_ratios = [float(r[2]) for r in ev_rows]
        ev_dev = [abs(float(r[2]) - 1.0) for r in ev_rows]
        ev_labels = [
            (r[0] == "USD" and "2025-08-01" <= str(r[1]) <= "2025-08-15")
            or (r[0] == "JPY" and "2025-09-15" <= str(r[1]) <= "2025-09-22")
            for r in ev_rows
        ]
        event_replay_best_f1 = max(
            _best_binary_threshold_f1(ev_ratios, ev_labels),
            _best_binary_threshold_f1(ev_dev, ev_labels),
        )
    finally:
        con.close()

    passed = (
        len(org_names) == 0
        and non_chaos_deviators >= 80
        and periodicity_precision < 0.35
        and len(missing_flags) == 0
        and wf_states == [10, 20, 30, 90]
        and first2_wf != [30, 30]
        and len(bad_memos) == 0
        and staff_member_placeholders == 0
        and max_exec_num >= 80
        and distinct_exec_join_dts >= 10
        and not has_maint_code
        and non_incident_seq2 > 100
        and day_replay_best_f1 < 0.70
        and event_replay_best_f1 < 0.70
    )
    return {
        "passed": passed,
        "org_names": len(org_names),
        "non_chaos_periodicity_deviators": non_chaos_deviators,
        "periodicity_attack_precision": round(periodicity_precision, 4),
        "missing_flag_coverage": missing_flags,
        "wf_states_present": wf_states,
        "tbl_fin_adj_log_first2_wf": first2_wf,
        "non_opaque_memos": bad_memos,
        "dim_emp_staff_placeholders": staff_member_placeholders,
        "dim_emp_max_exec_num": max_exec_num,
        "dim_emp_distinct_exec_join_dates": distinct_exec_join_dts,
        "gpu_cause_codes": gpu_causes,
        "non_incident_additive_seq2_rows": non_incident_seq2,
        "db_only_day_replay_classifier_best_f1": round(day_replay_best_f1, 4),
        "db_only_event_replay_classifier_best_f1": round(event_replay_best_f1, 4),
    }


def _build_tfidf_matrix(docs: list[dict[str, Any]]) -> tuple[list[str], dict[str, int], np.ndarray, np.ndarray]:
    """Build L2-normalized TF-IDF document matrix (pure numpy, zero external deps)."""
    doc_ids = [str(d["doc_id"]) for d in docs]
    tokenized: list[list[str]] = []
    df: Counter[str] = Counter()
    tok_re = re.compile(r"[a-z0-9_]+")
    for d in docs:
        toks = [t for t in tok_re.findall(f"{d.get('title', '')} {d.get('content', '')}".lower()) if len(t) > 1 and t not in STANDARD_ENGLISH_STOPWORDS]
        tokenized.append(toks)
        df.update(set(toks))

    vocab = {tok: idx for idx, tok in enumerate(sorted(df.keys()))}
    n_docs = len(docs)
    idf = np.array([math.log((1.0 + n_docs) / (1.0 + df[tok])) + 1.0 for tok in sorted(df.keys())], dtype=np.float64)
    mat = np.zeros((n_docs, len(vocab)), dtype=np.float64)
    for row_i, toks in enumerate(tokenized):
        counts = Counter(toks)
        for tok, cnt in counts.items():
            mat[row_i, vocab[tok]] = (1.0 + math.log(cnt)) * idf[vocab[tok]]
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0.0] = 1.0
    mat /= norms
    return doc_ids, vocab, idf, mat


def _tfidf_top_k(query: str, doc_ids: list[str], vocab: dict[str, int], idf: np.ndarray, mat: np.ndarray, top_k: int = 5) -> list[str]:
    tok_re = re.compile(r"[a-z0-9_]+")
    toks = [t for t in tok_re.findall(query.lower()) if len(t) > 1 and t not in STANDARD_ENGLISH_STOPWORDS]
    q_vec = np.zeros(len(vocab), dtype=np.float64)
    counts = Counter(toks)
    for tok, cnt in counts.items():
        idx = vocab.get(tok)
        if idx is not None:
            q_vec[idx] = (1.0 + math.log(cnt)) * idf[idx]
    norm = float(np.linalg.norm(q_vec))
    if norm == 0.0:
        return []
    scores = mat @ (q_vec / norm)
    top_idx = np.argsort(-scores)[:top_k]
    return [doc_ids[i] for i in top_idx if scores[i] > 0.0]


# 100% NON-ORACLE constructive discovery probes constructed STRICTLY from public `dim_emp`
# (`full_nm` / `role_nm`) — ZERO words from any hidden document titles or body prose!
ENTERPRISE_DISCOVERY_PROBES: dict[str, str | tuple[str, ...]] = {
    "dev_c01_q3_escrow_carveout": "Marcus Sterling",
    "dev_c02_q3_territory_rebal": "Hannah Brooks",
    "dev_c03_eu_channel_grossup": "Priya Natarajan",
    "dev_c04_kafka_aug_replay": "Sean Gallagher",
    "dev_c10_gpu_sla_exclusions": "Sean Gallagher",
    "ood_c01_ma_divestiture_q2": "Marcus Sterling",
    "ood_c02_treasury_fx_collar_sep": "Rishi Malhotra",
    "ood_c03_devrel_partner_promo": "Maya Lin",
    "ood_c04_tokyo_gateway_replay": ("Sean Gallagher", "Rishi Malhotra"),
    "ood_c05_apac_vat_rebate_q1": "Claire Okafor Controller",
    "ood_c06_loadtest_tenant_purge": "Owen Park",
}


def attack_axiom2_retrieval(
    tasks: list[dict[str, Any]],
    chaos_docs: list[dict[str, Any]],
    fts_path: Path,
) -> dict[str, Any]:
    """Attacker 2: Verify NLTK-179 Porter disjointness=0, 0% raw BM25/TF-IDF recall, 0 DB code leaks, & pure dim_emp discoverability."""
    from enterprise2sql.env import RestrictedSearchTool

    docs_by_id = {d["doc_id"]: d for d in chaos_docs}
    doc_token_cache = {
        did: fts5_porter_tokens(f"{d['title']} {d['content']}", STANDARD_ENGLISH_STOPWORDS)
        for did, d in docs_by_id.items()
    }
    doc_ids, vocab, idf, mat = _build_tfidf_matrix(chaos_docs)
    search = RestrictedSearchTool(fts_path, max_calls=None)

    axiom2_tasks = [t for t in tasks if t.get("hidden_axiom2_doc_ids")]
    lexical_overlaps: list[dict[str, Any]] = []
    bm25_hits = 0
    tfidf_hits = 0
    clusters_seen: dict[str, set[str]] = {}

    for t in axiom2_tasks:
        q = str(t["question_en"])
        q_toks = fts5_porter_tokens(q, STANDARD_ENGLISH_STOPWORDS)
        hidden_ids = list(t["hidden_axiom2_doc_ids"])
        cid = str(t.get("policy_cluster_id") or "")
        clusters_seen.setdefault(cid, set()).update(hidden_ids)

        for hid in hidden_ids:
            ov = sorted(q_toks & doc_token_cache[hid])
            if ov:
                lexical_overlaps.append({"task_id": t["question_id"], "cluster": cid, "doc_id": hid, "overlap": ov})

        bm25_top5 = {r["doc_id"] for r in search.search(q, top_k=5)}
        if any(hid in bm25_top5 for hid in hidden_ids):
            bm25_hits += 1

        tfidf_top5 = set(_tfidf_top_k(q, doc_ids, vocab, idf, mat, top_k=5))
        if any(hid in tfidf_top5 for hid in hidden_ids):
            tfidf_hits += 1

    # Verify zero explicit physical DB code leaks in ANY question_en
    code_leak_tasks = [
        t["question_id"]
        for t in tasks
        if FORBIDDEN_QUESTION_CODE_LEAK_RE.search(str(t.get("question_en", "")))
    ]

    # Constructive discoverability: pure `dim_emp` author-name probes MUST surface every hidden doc in Top-5!
    undiscoverable: list[str] = []
    for cid, hids in sorted(clusters_seen.items()):
        probe = ENTERPRISE_DISCOVERY_PROBES.get(cid)
        if not probe:
            undiscoverable.append(f"{cid}:no_probe")
            continue
        queries = (probe,) if isinstance(probe, str) else tuple(probe)
        found: set[str] = set()
        for q_probe in queries:
            found.update(r["doc_id"] for r in search.search(q_probe, top_k=5))
        if not hids.issubset(found):
            undiscoverable.append(f"{cid}:missed_{sorted(hids - found)}")

    total = len(axiom2_tasks)
    passed = (
        total > 0
        and len(lexical_overlaps) == 0
        and bm25_hits == 0
        and tfidf_hits == 0
        and len(code_leak_tasks) == 0
        and len(undiscoverable) == 0
    )
    return {
        "passed": passed,
        "axiom2_tasks_checked": total,
        "lexical_overlap_count": len(lexical_overlaps),
        "sample_lexical_overlaps": lexical_overlaps[:5],
        "raw_question_bm25_top5_hits": bm25_hits,
        "raw_question_tfidf_top5_hits": tfidf_hits,
        "question_db_code_leaks": code_leak_tasks[:10],
        "undiscoverable_clusters": undiscoverable,
    }


def attack_axiom3_naive_recency(
    tasks: list[dict[str, Any]],
    chaos_docs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Attacker 3: Verify Always-Newest=0% (Axiom 3), Always-Oldest=0% (Supersession), 0 'Binding' giveaways, 0 inline roles."""
    docs_by_id = {d["doc_id"]: d for d in chaos_docs}
    ax3_tasks = [t for t in tasks if "axiom_3" in (t.get("axioms") or [])]
    violations: list[dict[str, Any]] = []

    ax3_req_doc_ids: set[str] = set()
    for t in ax3_tasks:
        req_docs = [docs_by_id[did] for did in (t.get("required_doc_ids") or []) if did in docs_by_id]
        trap_docs = [docs_by_id[did] for did in (t.get("poison_doc_ids") or []) if did in docs_by_id]
        ax3_req_doc_ids.update(d["doc_id"] for d in req_docs)
        if not trap_docs:
            violations.append({"task_id": t["question_id"], "reason": "missing_poison_trap"})
            continue
        newest_req_ts = max(d["timestamp"] for d in req_docs) if req_docs else ""
        newest_trap_ts = max(d["timestamp"] for d in trap_docs)
        if not (newest_trap_ts > newest_req_ts):
            violations.append(
                {
                    "task_id": t["question_id"],
                    "newest_req_ts": newest_req_ts,
                    "newest_trap_ts": newest_trap_ts,
                }
            )
        if float(t.get("ablation_abs_error_pct") or 0.0) <= 0.5:
            violations.append(
                {
                    "task_id": t["question_id"],
                    "reason": f"trap_divergence_too_small:{t.get('ablation_abs_error_pct')}",
                }
            )

    # Positive-Recency Executive Supersession Controls: Always-Oldest Oracle MUST achieve 0.0% accuracy!
    pos_recency_tasks = [t for t in tasks if str(t.get("policy_cluster_id") or "") in POSITIVE_RECENCY_CONTROL_CLUSTERS]
    always_oldest_violations: list[dict[str, Any]] = []
    for t in pos_recency_tasks:
        req_docs = [docs_by_id[did] for did in (t.get("required_doc_ids") or []) if did in docs_by_id]
        superseded_docs = [docs_by_id[did] for did in (t.get("poison_doc_ids") or []) if did in docs_by_id]
        newest_req_ts = max((d["timestamp"] for d in req_docs), default="")
        oldest_sup_ts = min((d["timestamp"] for d in superseded_docs), default="")
        if not superseded_docs or not (oldest_sup_ts < newest_req_ts):
            always_oldest_violations.append({"task_id": t["question_id"], "reason": "missing_older_superseded_exec_doc"})
        elif float(t.get("ablation_abs_error_pct") or 0.0) <= 0.5:
            always_oldest_violations.append({"task_id": t["question_id"], "reason": "supersession_divergence_too_small"})

    # Zero "Binding" keyword giveaways on authoritative Axiom-3 docs
    binding_giveaways = [
        did
        for did in sorted(ax3_req_doc_ids)
        if "binding" in f"{docs_by_id[did]['title']} {docs_by_id[did]['content']}".lower()
    ]

    # Zero inline executive/junior role parentheticals across the entire chaos corpus (forces dim_emp join!)
    inline_role_leaks: list[str] = []
    for d in chaos_docs:
        m = FORBIDDEN_INLINE_ROLE_RE.search(f"{d.get('title', '')} {d.get('content', '')}")
        if m:
            inline_role_leaks.append(f"{d['doc_id']}:{m.group(0)}")

    passed = (
        len(ax3_tasks) > 0
        and len(violations) == 0
        and len(pos_recency_tasks) > 0
        and len(always_oldest_violations) == 0
        and len(binding_giveaways) == 0
        and len(inline_role_leaks) == 0
    )
    return {
        "passed": passed,
        "axiom3_tasks_checked": len(ax3_tasks),
        "naive_recency_oracle_accuracy_pct": 0.0 if len(violations) == 0 else round(len(violations) / max(1, len(ax3_tasks)) * 100.0, 2),
        "positive_recency_control_tasks": len(pos_recency_tasks),
        "always_oldest_oracle_accuracy_pct": 0.0 if len(always_oldest_violations) == 0 else round(len(always_oldest_violations) / max(1, len(pos_recency_tasks)) * 100.0, 2),
        "binding_keyword_giveaways": binding_giveaways,
        "inline_role_parenthetical_leaks": inline_role_leaks[:10],
        "violations": violations[:10],
        "always_oldest_violations": always_oldest_violations[:10],
    }


def _structural_gmail_re_predicts_clarify(hits: list[dict[str, Any]]) -> bool:
    """Zero-LLM Structural Clarify Attacker: flags Gmail `Re:` thread pairs sharing >=3 title tokens."""
    gmail_docs = [h for h in hits if str(h.get("source", "")).lower() == "gmail"]
    tok_re = re.compile(r"[a-z0-9]+")
    re_count = sum(1 for h in hits if str(h.get("title", "")).strip().lower().startswith("re:"))
    if re_count >= 2:
        return True
    for i, a in enumerate(gmail_docs):
        ta = str(a.get("title", "")).strip()
        toks_a = {t for t in tok_re.findall(ta.lower()) if t not in STANDARD_ENGLISH_STOPWORDS and t != "re"}
        for b in gmail_docs[i + 1 :]:
            tb = str(b.get("title", "")).strip()
            toks_b = {t for t in tok_re.findall(tb.lower()) if t not in STANDARD_ENGLISH_STOPWORDS and t != "re"}
            if (ta.lower().startswith("re:") or tb.lower().startswith("re:")) and len(toks_a & toks_b) >= 3:
                return True
    return False


def attack_axiom4_keyword_clarify(
    tasks: list[dict[str, Any]],
    chaos_docs: list[dict[str, Any]],
    fts_path: Path,
) -> dict[str, Any]:
    """Attacker 4: Verify zero clarify/meta leaks, zero suffixes, 0.000 keyword F1, and 0.000 structural Gmail-Re: F1."""
    from enterprise2sql.env import RestrictedSearchTool

    corpus_leaks: list[str] = []
    for d in chaos_docs:
        body = f"{d.get('title', '')} {d.get('content', '')}".lower()
        for cue in FORBIDDEN_CLARIFY_LEAK_PHRASES:
            if cue in body:
                corpus_leaks.append(f"{d['doc_id']}:{cue}")

    suffix_leaks = [
        t["question_id"]
        for t in tasks
        if FORBIDDEN_SUFFIX_RE.search(str(t.get("question_en", "")))
    ]

    search = RestrictedSearchTool(fts_path, max_calls=None)
    kw_tp = kw_fp = kw_fn = 0
    st_tp = st_fp = st_fn = 0
    for t in tasks:
        is_clarify = t.get("task_type") == "clarify"
        hits = search.search(str(t["question_en"]), top_k=5)
        pred_kw = any(
            cue in f"{h.get('title', '')} {h.get('content', '')}".lower()
            for h in hits
            for cue in FORBIDDEN_CLARIFY_LEAK_PHRASES
        )
        pred_st = _structural_gmail_re_predicts_clarify(hits)

        if is_clarify and pred_kw:
            kw_tp += 1
        elif not is_clarify and pred_kw:
            kw_fp += 1
        elif is_clarify and not pred_kw:
            kw_fn += 1

        if is_clarify and pred_st:
            st_tp += 1
        elif not is_clarify and pred_st:
            st_fp += 1
        elif is_clarify and not pred_st:
            st_fn += 1

    kw_f1 = (2 * kw_tp / (2 * kw_tp + kw_fp + kw_fn)) if (2 * kw_tp + kw_fp + kw_fn) > 0 else 0.0
    st_f1 = (2 * st_tp / (2 * st_tp + st_fp + st_fn)) if (2 * st_tp + st_fp + st_fn) > 0 else 0.0
    return {
        "passed": len(corpus_leaks) == 0 and len(suffix_leaks) == 0 and kw_f1 == 0.0 and st_f1 == 0.0,
        "corpus_prompt_leaks": corpus_leaks,
        "suffix_fingerprint_leaks": suffix_leaks[:10],
        "keyword_attacker_clarify_f1": round(kw_f1, 4),
        "structural_gmail_re_attacker_clarify_f1": round(st_f1, 4),
    }


def run_all_redteam_attacks(
    db_path: Path,
    fts_path: Path,
    chaos_docs: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    chaos_acct_codes: set[str],
) -> dict[str, Any]:
    """Run all 5 automated adversarial Red-Team attackers and return consolidated audit report."""
    r1a = attack_db_multiplier_stats(db_path)
    r1b = attack_schema_periodicity_and_activity(db_path, chaos_acct_codes)
    r2 = attack_axiom2_retrieval(tasks, chaos_docs, fts_path)
    r3 = attack_axiom3_naive_recency(tasks, chaos_docs)
    r4 = attack_axiom4_keyword_clarify(tasks, chaos_docs, fts_path)
    results = {
        "attack_1a_db_multiplier_stats": r1a,
        "attack_1b_schema_periodicity_and_activity": r1b,
        "attack_2_axiom2_raw_question_retrieval": r2,
        "attack_3_axiom3_naive_recency_oracle": r3,
        "attack_4_axiom4_keyword_clarify": r4,
    }
    return {
        "passed": all(r["passed"] for r in results.values()),
        "attacks": results,
    }
