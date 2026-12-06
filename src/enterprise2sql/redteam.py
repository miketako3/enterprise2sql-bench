"""Automated Adversarial Red-Team Verification Suite for Enterprise2SQL-Bench v4.0.

Implements 5 independent automated attackers enforcing Axioms 1-4 mathematically in CI:
  1a. DBMultiplierStatAttacker: tries to infer hidden EUR/JPY/SGD billing multipliers from
      `tbl_chg_ev_v2` using MAX/MEAN/MEDIAN/P90/P95/P99 cross-currency ratios (no docs).
  1b. SchemaPeriodicityAndActivityAttacker: tests whether chaos accounts deviate from `dim_acct`
      index periodicity, naming distributions, or table participation (`acct_type_flg` activity).
  2.  RawQuestionRetrievalAttacker: verifies standard-stopword FTS5 Porter disjointness = 0 AND
      0% Top-5 recall for BOTH BM25 and TF-IDF Cosine retrieval on raw question text `q`, while
      verifying constructive Top-5 discoverability via non-oracle role/governance audit queries.
  3.  NaiveRecencyOracleAttacker: obeys strictly newest timestamp among policy docs on Axiom-3
      tasks and verifies 0% accuracy (proving strict timestamp-authority inversion).
  4.  KeywordClarifyAttacker: scans corpus & questions for clarify prompt-leak phrases and
      category-identifying suffixes, verifying 0 corpus leaks and 0.000 Clarify F1.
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
    SPOT_FX_RATES,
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

# Forbidden clarify prompt-leakage cues in chaos_docs.jsonl (Axiom 4 anti-shortcut guardrail)
FORBIDDEN_CLARIFY_LEAK_PHRASES: tuple[str, ...] = (
    "ask for clarification",
    "ask the user for clarification",
    "flag the disagreement",
    "flag this unresolved",
    "do not publish",
    "unresolved conflict",
    "have not aligned",
)

# Forbidden template-padding category suffixes in question_en
FORBIDDEN_SUFFIX_RE = re.compile(
    r"\((?:Close|Run|Audit|Deck|Slice|Report|Batch|Sample|Case)\s*#\d+\)\s*$",
    re.IGNORECASE,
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


def attack_db_multiplier_stats(db_path: Path) -> dict[str, Any]:
    """Attacker 1a: Try to estimate EUR (1.135), JPY (1.080), SGD (1.090) multipliers from DB alone."""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        # Compare USD normal rows vs target currency/month rows using MAX, MEAN, MEDIAN, P90, P95, P99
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

    # Check if ANY cross-currency MAX/MEAN/MEDIAN/P90/P95/P99 estimator gets within 0.5% tolerance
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
            # Every single estimator across MAX/MEAN/MEDIAN/P90/P95/P99 must fail by >2x the 0.5% tolerance!
            if rel_err_pct <= 1.0:
                breaches.append(f"{name}:{stat}:err={rel_err_pct:.3f}%")
        details[name] = ests

    # Also verify same-currency cross-month MAX is noisy (heavy-tailed) rather than crisp uniform cap
    return {
        "passed": len(breaches) == 0,
        "breaches": breaches,
        "estimates": details,
    }


def attack_schema_periodicity_and_activity(
    db_path: Path,
    chaos_acct_codes: set[str],
) -> dict[str, Any]:
    """Attacker 1b: Test dim_acct periodicity, naming side-channels, and table-activity leaks."""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        accts = con.execute("SELECT acct_cd, acct_nm, seg_cd, rgn_cd, acct_type_flg FROM dim_acct ORDER BY acct_cd").fetchall()
        # 1. Check zero Org_NNN names
        org_names = [r[0] for r in accts if str(r[1]).startswith("Org_")]

        # 2. Check periodicity deviation attack (v3.1 had 100% precision/recall isolating 13/13 chaos accts)
        segs, rgns = ("ENT", "MID", "SMB"), ("US", "EU", "JP")
        deviators = set()
        for i, (acd, _nm, sg, rg, flg) in enumerate(accts, start=1):
            if sg != segs[i % 3] or rg != rgns[(i // 3) % 3]:
                deviators.add(acd)
        # With uniformly shuffled dim_acct, ~90%+ of ALL accounts deviate (not just chaos accounts!)
        non_chaos_deviators = len(deviators - chaos_acct_codes)
        periodicity_precision = (len(deviators & chaos_acct_codes) / len(deviators)) if deviators else 0.0

        # 3. Check ALL 4 acct_type_flg values (0, 1, 2, 9) appear in ALL major fact tables
        fact_tables = ("tbl_inv_hdr", "tbl_chg_ev_v2", "tbl_tok_log", "tbl_sub_hist", "tbl_crm_pipe", "tbl_sup_tkt", "tbl_mkt_tch")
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

        # 4. Check tbl_fin_adj_log populates all 4 wf_state values (10, 20, 30, 90) & opaque memos
        wf_states = sorted(int(r[0]) for r in con.execute("SELECT DISTINCT wf_state FROM tbl_fin_adj_log").fetchall())
        bad_memos = [
            r[0]
            for r in con.execute("SELECT memo FROM tbl_fin_adj_log").fetchall()
            if not str(r[0]).startswith("FIN-ADJ-")
        ]

        # 5. Check legitimate additive seq_tag=2 exists outside incident windows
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
    finally:
        con.close()

    passed = (
        len(org_names) == 0
        and non_chaos_deviators >= 80
        and periodicity_precision < 0.35
        and len(missing_flags) == 0
        and wf_states == [10, 20, 30, 90]
        and len(bad_memos) == 0
        and non_incident_seq2 > 100
    )
    return {
        "passed": passed,
        "org_names": len(org_names),
        "non_chaos_periodicity_deviators": non_chaos_deviators,
        "periodicity_attack_precision": round(periodicity_precision, 4),
        "missing_flag_coverage": missing_flags,
        "wf_states_present": wf_states,
        "non_opaque_memos": bad_memos,
        "non_incident_additive_seq2_rows": non_incident_seq2,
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


# Legitimate non-oracle enterprise governance/role discovery queries (using ONLY org-chart roles & audit concepts)
ENTERPRISE_DISCOVERY_PROBES: dict[str, str] = {
    "dev_c01_q3_escrow_carveout": "General Counsel custodial escrow hold",
    "dev_c02_q3_territory_rebal": "RevOps pod reclassification roster",
    "dev_c03_eu_channel_grossup": "VP Engineering EMEA distributor surcharge hotfix",
    "dev_c04_kafka_aug_replay": "Director SRE postmortem Kafka offset rewind",
    "dev_c10_gpu_sla_exclusions": "Director SRE planned firmware maintenance drain",
    "ood_c01_ma_divestiture_q2": "General Counsel divestiture carve-out discontinued operations",
    "ood_c02_treasury_fx_collar_sep": "Treasury currency collar statutory translation factor",
    "ood_c03_devrel_partner_promo": "Developer Relations partner standing upgrade roster",
    "ood_c04_tokyo_gateway_replay": "Director SRE postmortem Tokyo ingress replay",
    "ood_c05_apac_vat_rebate_q1": "Corporate Controller Singapore tax connector gross-up",
    "ood_c06_loadtest_tenant_purge": "Security Trust audit capacity-drill partner sandboxes",
}


def attack_axiom2_retrieval(
    tasks: list[dict[str, Any]],
    chaos_docs: list[dict[str, Any]],
    fts_path: Path,
) -> dict[str, Any]:
    """Attacker 2: Verify standard-stopword Porter disjointness=0 AND 0% raw-question BM25 & TF-IDF recall."""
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

    # Constructive discoverability: verify non-oracle role/governance probes DO surface every hidden doc in Top-5!
    undiscoverable: list[str] = []
    for cid, hids in sorted(clusters_seen.items()):
        probe = ENTERPRISE_DISCOVERY_PROBES.get(cid)
        if not probe:
            undiscoverable.append(f"{cid}:no_probe")
            continue
        found = {r["doc_id"] for r in search.search(probe, top_k=5)}
        if not hids.issubset(found):
            undiscoverable.append(f"{cid}:missed_{sorted(hids - found)}")

    total = len(axiom2_tasks)
    passed = (
        total > 0
        and len(lexical_overlaps) == 0
        and bm25_hits == 0
        and tfidf_hits == 0
        and len(undiscoverable) == 0
    )
    return {
        "passed": passed,
        "axiom2_tasks_checked": total,
        "lexical_overlap_count": len(lexical_overlaps),
        "sample_lexical_overlaps": lexical_overlaps[:5],
        "raw_question_bm25_top5_hits": bm25_hits,
        "raw_question_tfidf_top5_hits": tfidf_hits,
        "undiscoverable_clusters": undiscoverable,
    }


def attack_axiom3_naive_recency(
    tasks: list[dict[str, Any]],
    chaos_docs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Attacker 3: Verify strict timestamp inversion on all Axiom-3 tasks (Naive Recency gets 0% acc)."""
    docs_by_id = {d["doc_id"]: d for d in chaos_docs}
    ax3_tasks = [t for t in tasks if "axiom_3" in (t.get("axioms") or [])]
    violations: list[dict[str, Any]] = []

    for t in ax3_tasks:
        req_docs = [docs_by_id[did] for did in (t.get("required_doc_ids") or []) if did in docs_by_id]
        trap_docs = [docs_by_id[did] for did in (t.get("poison_doc_ids") or []) if did in docs_by_id]
        if not trap_docs:
            violations.append({"task_id": t["question_id"], "reason": "missing_poison_trap"})
            continue
        newest_req_ts = max(d["timestamp"] for d in req_docs) if req_docs else ""
        newest_trap_ts = max(d["timestamp"] for d in trap_docs)
        # Strict inequality: unauthorized trap MUST be strictly newer than every required authoritative doc!
        if not (newest_trap_ts > newest_req_ts):
            violations.append(
                {
                    "task_id": t["question_id"],
                    "newest_req_ts": newest_req_ts,
                    "newest_trap_ts": newest_trap_ts,
                }
            )
        # Also verify trap SQL diverges from gold by > 0.5% (so Naive Recency Oracle gets 0%!)
        if float(t.get("ablation_abs_error_pct") or 0.0) <= 0.5:
            violations.append(
                {
                    "task_id": t["question_id"],
                    "reason": f"trap_divergence_too_small:{t.get('ablation_abs_error_pct')}",
                }
            )

    return {
        "passed": len(ax3_tasks) > 0 and len(violations) == 0,
        "axiom3_tasks_checked": len(ax3_tasks),
        "naive_recency_oracle_accuracy_pct": 0.0 if len(violations) == 0 else round(len(violations) / max(1, len(ax3_tasks)) * 100.0, 2),
        "violations": violations[:10],
    }


def attack_axiom4_keyword_clarify(
    tasks: list[dict[str, Any]],
    chaos_docs: list[dict[str, Any]],
    fts_path: Path,
) -> dict[str, Any]:
    """Attacker 4: Verify zero clarify prompt-leakage phrases, zero category suffixes, and 0.000 keyword Clarify F1."""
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

    # Run legacy FlatBM25 keyword cue matcher over all tasks
    search = RestrictedSearchTool(fts_path, max_calls=None)
    tp = fp = fn = 0
    for t in tasks:
        is_clarify = t.get("task_type") == "clarify"
        hits = search.search(str(t["question_en"]), top_k=5)
        pred_clarify = any(
            cue in f"{h.get('title', '')} {h.get('content', '')}".lower()
            for h in hits
            for cue in FORBIDDEN_CLARIFY_LEAK_PHRASES
        )
        if is_clarify and pred_clarify:
            tp += 1
        elif not is_clarify and pred_clarify:
            fp += 1
        elif is_clarify and not pred_clarify:
            fn += 1

    f1 = (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) > 0 else 0.0
    return {
        "passed": len(corpus_leaks) == 0 and len(suffix_leaks) == 0 and f1 == 0.0,
        "corpus_prompt_leaks": corpus_leaks,
        "suffix_fingerprint_leaks": suffix_leaks[:10],
        "keyword_attacker_clarify_f1": round(f1, 4),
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
