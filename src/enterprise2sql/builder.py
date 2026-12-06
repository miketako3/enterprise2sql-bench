"""Deterministic 15-table DuckDB DWH & 50,040-doc FTS5 Chaos Corpus Builder.

Reproduces the canonical opaque-legacy Redwood Inference DuckDB warehouse
(matching 100% of `data/dev_questions.jsonl` gold_sql & gold_answer values)
and indexes real background documents from a pinned Hugging Face revision of
`onyx-dot-app/EnterpriseRAG-Bench` (MIT License) together with `data/chaos_docs.jsonl`.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sqlite3
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

ERB_HF_REPO = "onyx-dot-app/EnterpriseRAG-Bench"
ERB_HF_REVISION = "69916e31c68aa5963c00248fd7f0bc12d04fd235"
ERB_PARQUET_RELPATH = "data/documents/test.parquet"
ERB_PARQUET_SHA256 = "6b0747bf160af9427b12101537d53056ac592ada9831c1a98ae01fa50a8d2a9f"

DEFAULT_SEED = 42
CANONICAL_DWH_SEED = 20250930
TARGET_FULL_FTS_DOCS = 50_040

_SHA40_RE = re.compile(r"^[0-9a-f]{40}$")

NAMED_ACCOUNTS: dict[str, tuple[str, str, str, int]] = {
    "AC_007": ("Northstar Cloud", "ENT", "US", 0),
    "AC_019": ("Kestrel Labs", "ENT", "US", 0),
    "AC_034": ("Boreal Systems", "MID", "EU", 1),
    "AC_012": ("Apex Foundry", "MID", "US", 0),
    "AC_024": ("Cobalt Mesh", "MID", "EU", 0),
    "AC_036": ("Driftline AI", "MID", "US", 1),
    "AC_011": ("Meridian Robotics", "ENT", "US", 0),
    "AC_023": ("Solstice Bio", "MID", "EU", 0),
    "AC_037": ("Stratos FinTech", "ENT", "JP", 1),
    "AC_014": ("Nimbus Data", "SMB", "US", 0),
    "AC_026": ("Veridian Compute", "SMB", "EU", 0),
    "AC_038": ("Quanta Grid", "SMB", "JP", 1),
    "AC_041": ("Streamly AI", "ENT", "EU", 0),
}

# Realistic synthetic company name pools so all 136 accounts have realistic names
# (prevents `WHERE acct_nm NOT LIKE 'Org_%'` naming side-channel).
_NAME_PREFIXES: tuple[str, ...] = (
    "Aether", "Alpen", "Amber", "Arbor", "Arcadia", "Argon", "Aspen", "Atlas",
    "Banyan", "Beacon", "Birch", "Caldera", "Canyon", "Cedar", "Cinder", "Citadel",
    "Clarity", "Crest", "Cygnus", "Delta", "Ember", "Equinox", "Everest", "Fjord",
    "Frontier", "Glacier", "Granite", "Harbor", "Helios", "Horizon", "Indigo", "Ironwood",
    "Juniper", "Keystone", "Larkspur", "Lattice", "Lumen", "Mariner", "Mesa", "Monarch",
    "Mosaic", "Oakhaven", "Obsidian", "Opal", "Pacific", "Palisade", "Pinnacle", "Polaris",
    "Prairie", "Quartz", "Redstone", "Ridgeway", "Riverbend", "Saffron", "Sequoia", "Sierra",
    "Silverline", "Summit", "Terrace", "Timber", "Vanguard", "Vesper", "Waverly", "Zenith",
)
_NAME_SUFFIXES: tuple[str, ...] = (
    "Analytics", "BioLabs", "Cloud", "Compute", "Dataworks", "Dynamics", "Energy",
    "FinTech", "Foundry", "Genomics", "Health", "Industries", "Logistics", "Networks",
    "Robotics", "Sciences", "Security", "Semiconductors", "Software", "Systems", "Tech", "Ventures",
)

CORE_EMPLOYEES: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("EMP_001", "Laura Bennett", "Chief Financial Officer", "Finance", "laura.bennett@redwoodinference.com", "2022-02-01"),
    ("EMP_002", "Rishi Malhotra", "Director, FP&A", "Finance", "rishi.malhotra@redwoodinference.com", "2023-01-15"),
    ("EMP_003", "Emily Stone", "Senior Accountant", "Finance", "emily.stone@redwoodinference.com", "2023-06-01"),
    ("EMP_004", "Priya Natarajan", "VP Engineering, Platform", "Engineering", "priya.natarajan@redwoodinference.com", "2022-06-06"),
    ("EMP_005", "Sean Gallagher", "Director of SRE", "Infrastructure & SRE", "sean.gallagher@redwoodinference.com", "2022-09-12"),
    ("EMP_006", "David Kim", "VP Sales", "Sales", "david.kim@redwoodinference.com", "2022-03-01"),
    ("EMP_007", "Hannah Brooks", "Sales Operations Lead", "Sales Ops", "hannah.brooks@redwoodinference.com", "2023-03-20"),
    ("EMP_008", "Nikhil Sharma", "Director of Product", "Product", "nikhil.sharma@redwoodinference.com", "2023-02-01"),
    ("EMP_009", "Jasmine Liu", "VP Customer Success", "Customer Success", "jasmine.liu@redwoodinference.com", "2022-08-01"),
    ("EMP_010", "Maya Lin", "Head of DevRel", "Developer Relations", "maya.lin@redwoodinference.com", "2023-05-10"),
)

SKUS: tuple[tuple[str, str, str, float], ...] = (
    ("SKU_101", "Compute Tier A", "CMP", 0.012),
    ("SKU_102", "Compute Tier B", "CMP", 0.024),
    ("SKU_103", "Compute Tier C", "CMP", 0.045),
    ("SKU_104", "Cluster Unit H1", "CLU", 3.50),
    ("SKU_105", "Cluster Unit H2", "CLU", 5.20),
    ("SKU_201", "Gateway Unit S", "API", 0.008),
    ("SKU_202", "Index Unit V", "API", 0.015),
    ("SKU_203", "Scorer Unit R", "API", 0.019),
)


def validate_revision_sha(revision: str) -> str:
    if not isinstance(revision, str) or not _SHA40_RE.fullmatch(revision):
        raise ValueError(
            f"Revision must be a 40-character lowercase hex commit SHA, got {revision!r}."
        )
    return revision


def erb_parquet_url(revision: str = ERB_HF_REVISION) -> str:
    rev = validate_revision_sha(revision)
    return f"https://huggingface.co/datasets/{ERB_HF_REPO}/resolve/{rev}/{ERB_PARQUET_RELPATH}"


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def download_erb_parquet(
    cache_dir: Path,
    revision: str = ERB_HF_REVISION,
    expected_sha256: str | None = None,
) -> Path:
    """Download pinned EnterpriseRAG-Bench parquet to cache_dir (idempotent cache hit with SHA-256 verification)."""
    rev = validate_revision_sha(revision)
    if expected_sha256 is None and rev == ERB_HF_REVISION:
        expected_sha256 = ERB_PARQUET_SHA256
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / f"erb_documents_{rev[:12]}.parquet"
    if cached.exists() and cached.stat().st_size > 1_000_000:
        if expected_sha256 and sha256_file(cached) != expected_sha256:
            cached.unlink()
        else:
            return cached

    url = erb_parquet_url(rev)
    tmp_part = cached.with_suffix(".parquet.part")
    print(f"Fetching pinned {ERB_HF_REPO}@{rev[:12]} -> {cached}")
    from enterprise2sql import __version__

    req = urllib.request.Request(url, headers={"User-Agent": f"enterprise2sql-bench/{__version__}"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp_part, "wb") as out:
        content_len = resp.headers.get("Content-Length")
        written = 0
        while block := resp.read(1024 * 1024):
            out.write(block)
            written += len(block)
    if content_len is not None and written != int(content_len):
        tmp_part.unlink(missing_ok=True)
        raise IOError(f"Incomplete download: expected {content_len} bytes, got {written}.")
    if expected_sha256 and sha256_file(tmp_part) != expected_sha256:
        tmp_part.unlink(missing_ok=True)
        raise ValueError(f"SHA-256 mismatch on downloaded parquet {url}")
    tmp_part.replace(cached)
    return cached


def _effective_dwh_seed(seed: int) -> int:
    """Map canonical seed=42 to exact benchmark DWH seed so all 600 Dev gold_answers match."""
    return CANONICAL_DWH_SEED if int(seed) == DEFAULT_SEED else int(seed)


def _realistic_company_name(idx: int, used: set[str]) -> str:
    p = _NAME_PREFIXES[(idx * 7) % len(_NAME_PREFIXES)]
    s = _NAME_SUFFIXES[(idx * 5 + idx // len(_NAME_PREFIXES)) % len(_NAME_SUFFIXES)]
    cand = f"{p} {s}"
    suffix_num = 2
    while cand.lower() in used:
        cand = f"{p} {s} Group {suffix_num}"
        suffix_num += 1
    used.add(cand.lower())
    return cand


def build_dwh(db_path: Path, seed: int = DEFAULT_SEED) -> dict[str, int]:
    """Build the canonical 15-table opaque legacy DuckDB DWH deterministically."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    wal_path = Path(f"{db_path}.wal")
    if wal_path.exists():
        wal_path.unlink()

    con = duckdb.connect(str(db_path))
    try:
        rng = random.Random(_effective_dwh_seed(seed))
        aux_rng = random.Random(int(seed))

        con.execute(
            """
            CREATE TABLE dim_acct (acct_cd VARCHAR PRIMARY KEY, acct_nm VARCHAR, seg_cd VARCHAR, rgn_cd VARCHAR, acct_type_flg INTEGER);
            CREATE TABLE dim_cal (dt_key VARCHAR PRIMARY KEY, yr INTEGER, qtr VARCHAR, mo INTEGER);
            CREATE TABLE dim_emp (emp_cd VARCHAR PRIMARY KEY, full_nm VARCHAR, role_nm VARCHAR, dept_nm VARCHAR, email VARCHAR, join_dt VARCHAR);
            CREATE TABLE dim_fx (ccy_cd VARCHAR PRIMARY KEY, usd_rate DOUBLE);
            CREATE TABLE mst_sku (sku_id VARCHAR PRIMARY KEY, sku_desc VARCHAR, cls_cd VARCHAR, unit_px DOUBLE);
            CREATE TABLE tbl_inv_hdr (inv_id VARCHAR PRIMARY KEY, acct_cd VARCHAR, inv_dt VARCHAR, qtr VARCHAR, sts_cd VARCHAR, amt_a DOUBLE, amt_b DOUBLE, amt_c DOUBLE);
            CREATE TABLE tbl_chg_ev_v1 (ev_id VARCHAR, seq_tag INTEGER, acct_cd VARCHAR, sku_id VARCHAR, ev_dt VARCHAR, ccy_cd VARCHAR, raw_amt DOUBLE);
            CREATE TABLE tbl_chg_ev_v2 (ev_id VARCHAR, seq_tag INTEGER, acct_cd VARCHAR, sku_id VARCHAR, ev_dt VARCHAR, ccy_cd VARCHAR, raw_amt DOUBLE);
            CREATE TABLE tbl_fin_adj_log (adj_id VARCHAR PRIMARY KEY, acct_cd VARCHAR, qtr VARCHAR, adj_dt VARCHAR, adj_cd VARCHAR, adj_usd DOUBLE, wf_state INTEGER, memo VARCHAR);
            CREATE TABLE tbl_sub_hist (sub_id VARCHAR PRIMARY KEY, acct_cd VARCHAR, sku_id VARCHAR, st_dt VARCHAR, ed_dt VARCHAR, sub_sts VARCHAR, end_rsn_cd VARCHAR, mrr_val DOUBLE);
            CREATE TABLE tbl_tok_log (log_id VARCHAR PRIMARY KEY, acct_cd VARCHAR, sku_id VARCHAR, log_dt VARCHAR, tok_in BIGINT, tok_out BIGINT);
            CREATE TABLE tbl_crm_pipe (deal_id VARCHAR PRIMARY KEY, acct_cd VARCHAR, emp_cd VARCHAR, stg_cd VARCHAR, arr_val DOUBLE, close_qtr VARCHAR);
            CREATE TABLE tbl_gpu_inc (inc_id VARCHAR PRIMARY KEY, rgn_cd VARCHAR, inc_dt VARCHAR, dur_min INTEGER, cause_cd VARCHAR);
            CREATE TABLE tbl_mkt_tch (tch_id VARCHAR PRIMARY KEY, acct_cd VARCHAR, ch_cd VARCHAR, tch_dt VARCHAR, cost_usd DOUBLE);
            CREATE TABLE tbl_sup_tkt (tkt_id VARCHAR PRIMARY KEY, acct_cd VARCHAR, crt_dt VARCHAR, sev_cd VARCHAR, sts VARCHAR, res_hrs DOUBLE);
            """
        )

        con.executemany("INSERT INTO dim_fx VALUES (?, ?)", [("USD", 1.0), ("EUR", 1.10), ("JPY", 0.0068)])

        d0 = date(2025, 1, 1)
        con.executemany(
            "INSERT INTO dim_cal VALUES (?, ?, ?, ?)",
            [
                (
                    (d0 + timedelta(days=i)).isoformat(),
                    2025,
                    f"2025-Q{((d0 + timedelta(days=i)).month - 1) // 3 + 1}",
                    (d0 + timedelta(days=i)).month,
                )
                for i in range(365)
            ],
        )

        # Deterministic 167-employee directory
        depts = ("Engineering", "Finance", "Sales", "Product", "Customer Success", "Infrastructure & SRE")
        emp_rows: list[tuple[str, str, str, str, str, str]] = list(CORE_EMPLOYEES)
        for idx in range(len(emp_rows) + 1, 168):
            dept = depts[idx % len(depts)]
            emp_rows.append(
                (
                    f"EMP_{idx:03d}",
                    f"Redwood Member {idx:03d}",
                    f"{dept} Specialist",
                    dept,
                    f"emp{idx:03d}@redwoodinference.com",
                    "2023-01-15",
                )
            )
        con.executemany("INSERT INTO dim_emp VALUES (?, ?, ?, ?, ?, ?)", emp_rows)
        con.executemany("INSERT INTO mst_sku VALUES (?, ?, ?, ?)", list(SKUS))

        # 136 accounts — realistic company names across all rows (no Org_NNN naming side-channel)
        acct_rows: list[tuple[str, str, str, str, int]] = []
        used_names = {v[0].lower() for v in NAMED_ACCOUNTS.values()}
        segs, rgns = ("ENT", "MID", "SMB"), ("US", "EU", "JP")
        for i in range(1, 137):
            acd = f"AC_{i:03d}"
            if acd in NAMED_ACCOUNTS:
                nm, sg, rg, flg = NAMED_ACCOUNTS[acd]
            else:
                sg = segs[i % 3]
                rg = rgns[(i // 3) % 3]
                flg = 0 if i <= 90 else (1 if i <= 112 else (2 if i <= 126 else 9))
                nm = _realistic_company_name(i, used_names)
            acct_rows.append((acd, nm, sg, rg, flg))
        con.executemany("INSERT INTO dim_acct VALUES (?, ?, ?, ?, ?)", acct_rows)

        # tbl_inv_hdr (1,224 rows)
        inv_rows = []
        inv_id = 1
        for acd, _nm, sg, _rg, _flg in acct_rows:
            base = {"ENT": 68000, "MID": 24000, "SMB": 7500}[sg]
            for qtr, months in (("2025-Q1", (1, 2, 3)), ("2025-Q2", (4, 5, 6)), ("2025-Q3", (7, 8, 9))):
                for m in months:
                    gross = round(base * rng.uniform(0.85, 1.25), 2)
                    cred = round(gross * rng.uniform(0.05, 0.14), 2)
                    bonus_trap = round(gross * rng.uniform(0.04, 0.09), 2)
                    sts = "V9" if rng.random() < 0.04 else "P1"
                    inv_rows.append((f"INV_{inv_id:05d}", acd, f"2025-{m:02d}-15", qtr, sts, gross, cred, bonus_trap))
                    inv_id += 1
        con.executemany("INSERT INTO tbl_inv_hdr VALUES (?, ?, ?, ?, ?, ?, ?, ?)", inv_rows)

        # tbl_chg_ev_v2 (7,444 rows)
        all_skus = [s[0] for s in SKUS]
        ev_rows = []
        ev_id_num = 1
        ext_accts = [r for r in acct_rows if r[4] in (0, 1, 2)]
        for day_offset in range(61):
            d = date(2025, 8, 1) + timedelta(days=day_offset)
            ds = d.isoformat()
            for aidx, (acd, _nm, _sg, rg, _flg) in enumerate(ext_accts[:95]):
                sku = all_skus[(day_offset + aidx) % 8]
                net_usd = rng.uniform(40, 320)
                if rg == "EU":
                    ccy, raw = "EUR", round((net_usd / 1.10) * 1.135, 2)
                elif rg == "JP":
                    ccy = "JPY"
                    base_jpy = net_usd / 0.0068
                    raw = round(base_jpy * 1.0825, 2) if d.month == 9 else round(base_jpy, 2)
                else:
                    ccy, raw = "USD", round(net_usd, 2)

                eid = f"EV_{ev_id_num:06d}"
                ev_id_num += 1
                if d.month == 8 and 1 <= d.day <= 10:
                    ev_rows.append((eid, 1, acd, sku, ds, ccy, raw))
                    ev_rows.append((eid, 1, acd, sku, ds, ccy, raw))
                elif (d.month == 8 and 11 <= d.day <= 15) or (d.month == 9 and 15 <= d.day <= 22 and rg == "JP"):
                    ev_rows.append((eid, 1, acd, sku, ds, ccy, round(raw * 1.18, 2)))
                    ev_rows.append((eid, 2, acd, sku, ds, ccy, raw))
                else:
                    ev_rows.append((eid, 1, acd, sku, ds, ccy, raw))
        con.executemany("INSERT INTO tbl_chg_ev_v2 VALUES (?, ?, ?, ?, ?, ?, ?)", ev_rows)

        # tbl_fin_adj_log (opaque ticket references in memo so wf_state is not self-documented)
        con.executemany(
            "INSERT INTO tbl_fin_adj_log VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("ADJ_01", "AC_001", "2025-Q3", "2025-07-20", "REF", 42000.0, 30, "FIN-ADJ-2025-001"),
                ("ADJ_02", "AC_002", "2025-Q3", "2025-08-12", "REB", 31500.0, 30, "FIN-ADJ-2025-002"),
                ("ADJ_03", "AC_003", "2025-Q3", "2025-09-04", "REF", 28000.0, 30, "FIN-ADJ-2025-003"),
                ("ADJ_04", "AC_004", "2025-Q3", "2025-08-25", "REB", 65000.0, 20, "FIN-ADJ-2025-004"),
                ("ADJ_05", "AC_005", "2025-Q3", "2025-09-10", "REF", 48000.0, 90, "FIN-ADJ-2025-005"),
                ("ADJ_06", "AC_006", "2025-Q2", "2025-05-15", "REF", 35000.0, 30, "FIN-ADJ-2025-006"),
                ("ADJ_07", "AC_008", "2025-Q2", "2025-06-18", "REB", 22000.0, 20, "FIN-ADJ-2025-007"),
            ],
        )

        # tbl_sub_hist (272 rows)
        sub_rows = []
        rsns = ("R01", "R02", "R03", "R04", "R05")
        for idx, (acd, _nm, sg, _rg, _flg) in enumerate(acct_rows, 1):
            mrr = {"ENT": 18000.0, "MID": 6500.0, "SMB": 1900.0}[sg]
            sub_rows.append((f"SUB_{idx:03d}A", acd, "SKU_101", "2024-06-01", None, "A", None, mrr))
            sub_rows.append(
                (f"SUB_{idx:03d}X", acd, "SKU_102", "2024-01-01", "2025-08-15", "X", rsns[idx % 5], round(mrr * 0.45, 2))
            )
        con.executemany("INSERT INTO tbl_sub_hist VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sub_rows)

        # tbl_tok_log (4,320 rows)
        tok_rows = []
        tid = 1
        for m in (4, 5, 6, 7, 8, 9):
            for acd, _nm, _sg, _rg, _flg in acct_rows[:90]:
                for sku in all_skus:
                    tok_rows.append(
                        (f"TL_{tid:06d}", acd, sku, f"2025-{m:02d}-10", rng.randint(50000, 400000), rng.randint(10000, 120000))
                    )
                    tid += 1
        con.executemany("INSERT INTO tbl_tok_log VALUES (?, ?, ?, ?, ?, ?)", tok_rows)

        # tbl_crm_pipe (240 rows)
        con.executemany(
            "INSERT INTO tbl_crm_pipe VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    f"DL_{i:04d}",
                    f"AC_{(i % 100) + 1:03d}",
                    f"EMP_{(i % 50) + 1:03d}",
                    ("S1", "S2", "S3", "S4")[i % 4],
                    round(rng.uniform(30000, 180000), 2),
                    "2025-Q3",
                )
                for i in range(1, 241)
            ],
        )

        # Legacy archive & auxiliary operational tables (deterministic via aux_rng)
        con.executemany(
            "INSERT INTO tbl_chg_ev_v1 VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (f"EV_V1_{i:04d}", 1, f"AC_{(i % 90) + 1:03d}", all_skus[i % 8], "2025-07-15", "USD", round(aux_rng.uniform(30, 200), 2))
                for i in range(1, 121)
            ],
        )
        con.executemany(
            "INSERT INTO tbl_gpu_inc VALUES (?, ?, ?, ?, ?)",
            [
                (f"INC_{i:04d}", rgns[i % 3], f"2025-0{(i % 3) + 7}-{(i % 25) + 1:02d}", aux_rng.randint(5, 180), ("NVLINK", "POWER", "THERMAL", "NET")[i % 4])
                for i in range(1, 61)
            ],
        )
        con.executemany(
            "INSERT INTO tbl_mkt_tch VALUES (?, ?, ?, ?, ?)",
            [
                (f"TCH_{i:04d}", f"AC_{(i % 100) + 1:03d}", ("EVENT", "SEARCH", "PARTNER", "CONTENT")[i % 4], f"2025-0{(i % 3) + 7}-12", round(aux_rng.uniform(500, 12000), 2))
                for i in range(1, 121)
            ],
        )
        con.executemany(
            "INSERT INTO tbl_sup_tkt VALUES (?, ?, ?, ?, ?, ?)",
            [
                (f"TKT_{i:04d}", f"AC_{(i % 100) + 1:03d}", f"2025-0{(i % 3) + 7}-{(i % 28) + 1:02d}", ("P1", "P2", "P3")[i % 3], ("CLOSED", "OPEN")[i % 2], round(aux_rng.uniform(0.5, 48.0), 1))
                for i in range(1, 201)
            ],
        )

        counts = {
            r[0]: int(con.execute(f"SELECT COUNT(*) FROM {r[0]}").fetchone()[0])
            for r in con.execute("SHOW TABLES").fetchall()
        }
        return counts
    finally:
        con.close()


def build_fts_corpus(
    fts_path: Path,
    chaos_docs_path: Path,
    erb_parquet: Path | None = None,
    seed: int = DEFAULT_SEED,
    target_total_docs: int = TARGET_FULL_FTS_DOCS,
) -> int:
    """Build deterministic SQLite FTS5 corpus (`porter unicode61`) using parameterized SQL."""
    fts_path = Path(fts_path)
    fts_path.parent.mkdir(parents=True, exist_ok=True)
    if fts_path.exists():
        fts_path.unlink()

    chaos_docs = [
        json.loads(line)
        for line in Path(chaos_docs_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    scon = sqlite3.connect(str(fts_path))
    try:
        scon.execute(
            """
            CREATE VIRTUAL TABLE docs_fts USING fts5(
                doc_id UNINDEXED,
                source_type UNINDEXED,
                timestamp UNINDEXED,
                title,
                content,
                tokenize='porter unicode61'
            )
            """
        )

        if erb_parquet is not None:
            pq_path = Path(erb_parquet)
            if not pq_path.is_file():
                raise FileNotFoundError(f"EnterpriseRAG-Bench parquet file not found: {pq_path}")
            bg_needed = max(0, int(target_total_docs) - len(chaos_docs))
            dcon = duckdb.connect()
            try:
                rows = dcon.execute(
                    """
                    SELECT doc_id, source_type, '2025-06-01T00:00:00Z', COALESCE(title, ''), COALESCE(content, '')
                    FROM read_parquet(?)
                    WHERE content IS NOT NULL AND length(content) > 40
                    ORDER BY md5(CAST(doc_id AS VARCHAR) || ?)
                    LIMIT ?
                    """,
                    [pq_path.as_posix(), f"_{int(seed)}", bg_needed],
                ).fetchall()
            finally:
                dcon.close()

            scon.executemany(
                "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)",
                [(r[0], r[1], r[2], r[3], r[4][:2500]) for r in rows],
            )

        scon.executemany(
            "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)",
            [
                (d["doc_id"], d["source_type"], d["timestamp"], d["title"], d["content"])
                for d in chaos_docs
            ],
        )
        scon.commit()
        total_docs = int(scon.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0])
        return total_docs
    finally:
        scon.close()


def build_benchmark(
    work_dir: Path,
    chaos_docs_path: Path,
    full: bool = False,
    erb_parquet: Path | None = None,
    seed: int = DEFAULT_SEED,
    revision: str = ERB_HF_REVISION,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Build DuckDB DWH (15 tables) + FTS5 SQLite corpus deterministically."""
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    validate_revision_sha(revision)

    resolved_parquet: Path | None = None
    if erb_parquet is not None:
        resolved_parquet = Path(erb_parquet)
        if not resolved_parquet.is_file():
            raise FileNotFoundError(f"Specified --erb-parquet does not exist: {resolved_parquet}")
        full = True
    elif full:
        cdir = Path(cache_dir) if cache_dir is not None else (work_dir / ".cache")
        resolved_parquet = download_erb_parquet(cdir, revision=revision)

    db_path = work_dir / "redwood_dwh.duckdb"
    counts = build_dwh(db_path, seed=seed)
    print(f"Built DuckDB DWH ({db_path}): {len(counts)} tables, {sum(counts.values()):,} total rows (seed={seed})")

    fts_path = work_dir / "corpus_v2_fts.sqlite"
    total_docs = build_fts_corpus(
        fts_path=fts_path,
        chaos_docs_path=chaos_docs_path,
        erb_parquet=resolved_parquet if full else None,
        seed=seed,
        target_total_docs=TARGET_FULL_FTS_DOCS,
    )
    print(f"Built FTS5 Chaos Index ({fts_path}): {total_docs:,} documents")

    return {
        "mode": "full" if full else "quick",
        "seed": int(seed),
        "dwh_effective_seed": _effective_dwh_seed(seed),
        "erb_repo": ERB_HF_REPO,
        "erb_revision": revision,
        "erb_parquet": str(resolved_parquet) if resolved_parquet else None,
        "db_path": str(db_path),
        "fts_path": str(fts_path),
        "table_count": len(counts),
        "table_rows": counts,
        "total_dwh_rows": sum(counts.values()),
        "fts_total_docs": total_docs,
    }
