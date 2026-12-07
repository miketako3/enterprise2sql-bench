"""Deterministic 15-table DuckDB DWH & FTS5 Chaos Corpus Builder (Enterprise2SQL-Bench v4.2).

Anti-exploit guarantees verified by automated Red-Team CI (`enterprise2sql.redteam`):
1. Heavy-tailed Log-Normal billing & invoice amounts with per-account and per-SKU random scales,
   eliminating uniform-support MAX()/MEAN()/MEDIAN() multiplier estimation side-channels.
2. Uniformly shuffled `dim_acct` attributes (`seg_cd`, `rgn_cd`, `acct_type_flg`) and realistic
   company names across all 160 accounts — zero periodic index patterns or naming side-channels.
3. All `acct_type_flg` values (0, 1, 2, 9) and `tbl_fin_adj_log.wf_state` values (10, 20, 30, 90)
   actively participate across operational tables so schema scanning cannot infer exclusion rules.
4. Legitimate additive multi-part `seq_tag IN (1, 2)` rows exist during normal periods alongside
   incident-window replay overwrites, defeating blind DB-only deduplication heuristics.
5. Pinned Hugging Face revision + SHA-256 verification for upstream `EnterpriseRAG-Bench` (MIT).
"""

from __future__ import annotations

import hashlib
import json
import math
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
CANONICAL_DWH_SEED = 20251201
TARGET_OFFLINE_FTS_DOCS = 5_000
TARGET_FULL_FTS_DOCS = 50_000
NUM_ACCOUNTS = 160

_SHA40_RE = re.compile(r"^[0-9a-f]{40}$")

# Exact mathematical rate constants (programmatically shared between DWH builder & prose docs
# so stated bps / multipliers are guaranteed exact to < 1e-9).
EU_CHANNEL_GROSSUP = 1.135  # 13.5% EMEA channel pass-through fee (EUR rows, Aug 2025)
JP_COLLAR_DIVISOR = 1.080   # Exact 1.08x divisor -> effective JPY rate = 0.0068 / 1.08 (740.74 bps below spot)
APAC_GST_GROSSUP = 1.090    # 9.0% Singapore GST/VAT gross-up bug (SGD/APAC rows, Q1 2025)
SPOT_FX_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 1.10,
    "JPY": 0.0068,
    "SGD": 0.74,
}

# Realistic synthetic company name pools for all 160 accounts (shuffled deterministically).
_NAME_PREFIXES: tuple[str, ...] = (
    "Aether", "Alpen", "Amber", "Apex", "Arbor", "Arcadia", "Argon", "Aspen", "Atlas",
    "Banyan", "Beacon", "Birch", "Boreal", "Caldera", "Canyon", "Cedar", "Cinder", "Citadel",
    "Clarity", "Cobalt", "Crest", "Cygnus", "Delta", "Driftline", "Ember", "Equinox", "Everest",
    "Fjord", "Frontier", "Glacier", "Granite", "Harbor", "Helios", "Horizon", "Indigo", "Ironwood",
    "Juniper", "Kestrel", "Keystone", "Larkspur", "Lattice", "Lumen", "Mariner", "Meridian", "Mesa",
    "Monarch", "Mosaic", "Nimbus", "Northstar", "Oakhaven", "Obsidian", "Opal", "Pacific", "Palisade",
    "Pinnacle", "Polaris", "Prairie", "Quanta", "Quartz", "Redstone", "Ridgeway", "Riverbend",
    "Saffron", "Sequoia", "Sierra", "Silverline", "Solstice", "Stratos", "Summit", "Terrace",
    "Timber", "Vanguard", "Veridian", "Vesper", "Waverly", "Zenith",
)
_NAME_SUFFIXES: tuple[str, ...] = (
    "Analytics", "BioLabs", "Cloud", "Compute", "Dataworks", "Dynamics", "Energy",
    "FinTech", "Foundry", "Genomics", "Health", "Industries", "Labs", "Logistics",
    "Mesh", "Networks", "Robotics", "Sciences", "Security", "Semiconductors",
    "Software", "Systems", "Tech", "Ventures",
)

_EMP_FIRST_NAMES: tuple[str, ...] = (
    "Aaron", "Abigail", "Adrian", "Aisha", "Alex", "Alicia", "Amara", "Andre", "Anika", "Benjamin",
    "Bianca", "Caleb", "Camila", "Carlos", "Celine", "Daniel", "Diana", "Dylan", "Eleanor", "Ethan",
    "Farah", "Felix", "Gabriela", "Gavin", "Grace", "Hana", "Henry", "Imani", "Isaac", "Isabella",
    "Jacob", "Jada", "Jonas", "Jordan", "Julian", "Kaitlyn", "Kenji", "Kira", "Landon", "Leila",
    "Lucas", "Malia", "Mateo", "Mei", "Micah", "Naomi", "Nathan", "Nora", "Oliver", "Olivia",
    "Omar", "Paige", "Quentin", "Rachel", "Rafael", "Rina", "Rowan", "Samuel", "Sana", "Sienna",
    "Simon", "Sofia", "Soren", "Talia", "Tariq", "Victor", "Vivian", "Wesley", "Yuki", "Zara",
)
_EMP_LAST_NAMES: tuple[str, ...] = (
    "Patel", "Nakamura", "Morales", "Chen", "Sato", "Kowalski", "Osei", "Lindqvist", "Bhatia", "Silva",
    "Keller", "Nguyen", "Haddad", "Reyes", "Murphy", "Rossi", "Park", "Weber", "Fernandez", "Bauer",
    "Ito", "Novak", "Gomez", "Fischer", "Rao", "Diaz", "Almeida", "Sorensen", "Cho", "Mehta",
)

# Realistic corporate org chart roles in `dim_emp` (shuffled into non-contiguous EMP_xxx IDs in build_dwh!)
# Supports Axiom-3 authority hierarchy & Axiom-4 peer-VP undecidability without ID/join-date leakage.
CORE_EMPLOYEES: tuple[tuple[str, str, str, str, str], ...] = (
    ("Arthur Vance", "Chief Executive Officer", "Executive", "arthur.vance@redwoodinference.com", "2021-01-10"),
    ("Laura Bennett", "Chief Financial Officer", "Finance", "laura.bennett@redwoodinference.com", "2022-02-01"),
    ("Marcus Sterling", "General Counsel", "Legal", "marcus.sterling@redwoodinference.com", "2022-04-12"),
    ("Claire Okafor", "Corporate Controller", "Finance", "claire.okafor@redwoodinference.com", "2022-07-01"),
    ("Rishi Malhotra", "Director, Treasury & FP&A", "Treasury", "rishi.malhotra@redwoodinference.com", "2023-01-15"),
    ("Priya Natarajan", "VP Engineering", "Engineering", "priya.natarajan@redwoodinference.com", "2022-06-06"),
    ("David Kim", "VP Sales", "Sales", "david.kim@redwoodinference.com", "2022-03-01"),
    ("Jasmine Liu", "VP Customer Success", "Customer Success", "jasmine.liu@redwoodinference.com", "2022-08-01"),
    ("Nikhil Sharma", "VP Product", "Product", "nikhil.sharma@redwoodinference.com", "2023-02-01"),
    ("Elena Vasquez", "VP Marketing", "Marketing", "elena.vasquez@redwoodinference.com", "2022-11-01"),
    ("Sean Gallagher", "Director of SRE", "Infrastructure & SRE", "sean.gallagher@redwoodinference.com", "2022-09-12"),
    ("Hannah Brooks", "Director, Revenue Operations", "RevOps", "hannah.brooks@redwoodinference.com", "2023-03-20"),
    ("Maya Lin", "Head of Developer Relations", "Developer Relations", "maya.lin@redwoodinference.com", "2023-05-10"),
    ("Owen Park", "Security & Trust Lead", "Security", "owen.park@redwoodinference.com", "2023-08-14"),
    # Non-authoritative / junior staff used for Axiom-3 false-recency notes (varied realistic join dates)
    ("Emily Stone", "Junior Billing Analyst", "Finance", "emily.stone@redwoodinference.com", "2023-04-03"),
    ("Devon Patel", "Customer Success Coordinator", "Customer Success", "devon.patel@redwoodinference.com", "2022-10-17"),
    ("Tessa Alvarez", "Associate Sales Operations Analyst", "Sales", "tessa.alvarez@redwoodinference.com", "2023-06-12"),
    ("Liam O'Connor", "Junior Financial Analyst", "Finance", "liam.oconnor@redwoodinference.com", "2023-02-20"),
    ("Chloe Tan", "Junior Customer Success Specialist", "Customer Success", "chloe.tan@redwoodinference.com", "2022-12-05"),
    ("Noah Brooks", "Billing Support Associate", "Finance", "noah.brooks@redwoodinference.com", "2023-07-10"),
)

# Note: SKU_203 has cls_cd='MLR' (not 'API') so `cls_cd='API'` CANNOT shortcut the resolved API codename bundle!
SKUS: tuple[tuple[str, str, str, float], ...] = (
    ("SKU_101", "Compute Tier A", "CMP", 0.012),
    ("SKU_102", "Compute Tier B", "CMP", 0.024),
    ("SKU_103", "Compute Tier C", "CMP", 0.045),
    ("SKU_104", "Cluster Unit H1", "CLU", 3.50),
    ("SKU_105", "Cluster Unit H2", "CLU", 5.20),
    ("SKU_201", "Gateway Unit S", "API", 0.008),
    ("SKU_202", "Index Unit V", "API", 0.015),
    ("SKU_203", "Scorer Unit R", "MLR", 0.019),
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
    return CANONICAL_DWH_SEED if int(seed) == DEFAULT_SEED else int(seed)


def generate_shuffled_accounts(seed: int = DEFAULT_SEED) -> tuple[list[tuple[str, str, str, str, int]], dict[str, list[dict[str, Any]]]]:
    """Generate 160 uniformly shuffled accounts with zero periodic/naming side-channels,
    and select strictly disjoint chaos account cohorts from the already-shuffled master table.
    """
    rng = random.Random(_effective_dwh_seed(seed))

    # Build a shuffled pool of 160 unique realistic company names
    all_combos = [f"{p} {s}" for p in _NAME_PREFIXES for s in _NAME_SUFFIXES]
    rng.shuffle(all_combos)
    names = all_combos[:NUM_ACCOUNTS]

    # Balanced but uniformly shuffled segment, region, and account type flag pools
    # Active external commercial: 0 (96 accts), 1 (32 accts); Internal QA: 2 (16 accts); Archived: 9 (16 accts)
    flags = [0] * 96 + [1] * 32 + [2] * 16 + [9] * 16
    segs = (["ENT"] * 54 + ["MID"] * 53 + ["SMB"] * 53)
    rgns = (["US"] * 44 + ["EU"] * 42 + ["JP"] * 38 + ["APAC"] * 36)
    rng.shuffle(flags)
    rng.shuffle(segs)
    rng.shuffle(rgns)

    acct_rows: list[tuple[str, str, str, str, int]] = []
    for i in range(1, NUM_ACCOUNTS + 1):
        acct_rows.append((f"AC_{i:03d}", names[i - 1], segs[i - 1], rgns[i - 1], flags[i - 1]))

    # Select strictly disjoint chaos account cohorts from existing shuffled external accounts
    # (no mutation of dim_acct attributes -> zero periodic or distribution deviation!).
    used_codes: set[str] = set()

    def _pick_cohort(
        *,
        allowed_flags: tuple[int, ...] = (0, 1),
        seg: str | None = None,
        rgn: str | None = None,
        count: int = 1,
    ) -> list[dict[str, Any]]:
        cands = [
            {"acct_cd": r[0], "acct_nm": r[1], "seg_cd": r[2], "rgn_cd": r[3], "acct_type_flg": r[4]}
            for r in acct_rows
            if r[0] not in used_codes
            and r[4] in allowed_flags
            and (seg is None or r[2] == seg)
            and (rgn is None or r[3] == rgn)
        ]
        if len(cands) < count:
            raise RuntimeError(f"Insufficient accounts for seg={seg}, rgn={rgn}, flags={allowed_flags}")
        chosen = rng.sample(cands, count)
        for c in chosen:
            used_codes.add(c["acct_cd"])
        return chosen

    # Dev cohorts (disjoint from all OOD cohorts)
    # Dev C01: Q3 escrow carve-out (1 ENT/MID per major region US, EU, JP, APAC -> broad slice coverage)
    dev_escrow = (
        _pick_cohort(seg="ENT", rgn="US", count=1)
        + _pick_cohort(seg="ENT", rgn="EU", count=1)
        + _pick_cohort(seg="MID", rgn="JP", count=1)
        + _pick_cohort(seg="MID", rgn="APAC", count=1)
        + _pick_cohort(seg="SMB", rgn="US", count=1)
        + _pick_cohort(seg="SMB", rgn="EU", count=1)
    )
    # Dev C02: Q3 MID -> ENT territory promotion (across US, EU, JP, APAC)
    dev_rebal_mid_to_ent = (
        _pick_cohort(seg="MID", rgn="US", count=2)
        + _pick_cohort(seg="MID", rgn="EU", count=2)
        + _pick_cohort(seg="MID", rgn="JP", count=1)
        + _pick_cohort(seg="MID", rgn="APAC", count=1)
    )

    # Test OOD cohorts (completely disjoint from Dev cohorts)
    # OOD C01: Q2 M&A divestiture (ASC 205-20) spanning ENT, MID, SMB and US, EU, JP, APAC
    ood_ma_divest = (
        _pick_cohort(seg="ENT", rgn="US", count=1)
        + _pick_cohort(seg="ENT", rgn="EU", count=1)
        + _pick_cohort(seg="MID", rgn="EU", count=1)
        + _pick_cohort(seg="MID", rgn="JP", count=1)
        + _pick_cohort(seg="SMB", rgn="US", count=1)
        + _pick_cohort(seg="SMB", rgn="APAC", count=1)
    )
    # OOD C03: Q2 DevRel Spring Builder Jam promotional SMB -> MID upgrade (all 4 regions)
    ood_devrel_smb_to_mid = (
        _pick_cohort(seg="SMB", rgn="US", count=2)
        + _pick_cohort(seg="SMB", rgn="EU", count=2)
        + _pick_cohort(seg="SMB", rgn="JP", count=1)
        + _pick_cohort(seg="SMB", rgn="APAC", count=1)
    )
    # OOD C06: Q2 mis-flagged synthetic stress-test partner tenants (look like acct_type_flg=0 in DB!)
    ood_loadtest_tenants = (
        _pick_cohort(allowed_flags=(0,), seg="ENT", rgn="US", count=1)
        + _pick_cohort(allowed_flags=(0,), seg="ENT", rgn="JP", count=1)
        + _pick_cohort(allowed_flags=(0,), seg="MID", rgn="EU", count=1)
        + _pick_cohort(allowed_flags=(0,), seg="MID", rgn="APAC", count=1)
        + _pick_cohort(allowed_flags=(0,), seg="SMB", rgn="EU", count=1)
        + _pick_cohort(allowed_flags=(0,), seg="SMB", rgn="JP", count=1)
    )

    # Normal decoy accounts (mentioned in non-effective/declined memos so corpus mentions don't leak chaos accounts)
    decoy_accounts = _pick_cohort(count=6)

    cohorts = {
        "dev_escrow": dev_escrow,
        "dev_rebal_mid_to_ent": dev_rebal_mid_to_ent,
        "ood_ma_divest": ood_ma_divest,
        "ood_devrel_smb_to_mid": ood_devrel_smb_to_mid,
        "ood_loadtest_tenants": ood_loadtest_tenants,
        "decoy_accounts": decoy_accounts,
    }
    return acct_rows, cohorts


def build_dwh(db_path: Path, seed: int = DEFAULT_SEED) -> dict[str, int]:
    """Build the canonical 15-table opaque legacy DuckDB DWH deterministically (v4.2)."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    wal_path = Path(f"{db_path}.wal")
    if wal_path.exists():
        wal_path.unlink()

    acct_rows, _cohorts = generate_shuffled_accounts(seed=seed)

    con = duckdb.connect(str(db_path))
    try:
        rng = random.Random(_effective_dwh_seed(seed) + 17)
        aux_rng = random.Random(int(seed) + 99)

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

        con.executemany("INSERT INTO dim_fx VALUES (?, ?)", list(SPOT_FX_RATES.items()))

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

        # Deterministic 167-employee directory with realistic names, varied join dates, and uniformly shuffled EMP_xxx IDs
        depts = ("Engineering", "Finance", "Sales", "Product", "Customer Success", "Infrastructure & SRE", "Marketing")
        role_suffixes = ("Engineer", "Analyst", "Specialist", "Manager", "Associate", "Coordinator", "Lead")
        emp_rng = random.Random(_effective_dwh_seed(seed) + 503)
        used_emp_names = {e[0] for e in CORE_EMPLOYEES}
        name_pool = [
            f"{fn} {ln}"
            for fn in _EMP_FIRST_NAMES
            for ln in _EMP_LAST_NAMES
            if f"{fn} {ln}" not in used_emp_names
        ]
        emp_rng.shuffle(name_pool)

        raw_emps: list[tuple[str, str, str, str, str]] = list(CORE_EMPLOYEES)
        for idx in range(167 - len(raw_emps)):
            dept = depts[idx % len(depts)]
            full_nm = name_pool[idx]
            email_slug = re.sub(r"[^a-z]+", ".", full_nm.lower()).strip(".")
            role_nm = f"{dept} {role_suffixes[idx % len(role_suffixes)]}"
            j_yr = emp_rng.choice((2021, 2022, 2023, 2024))
            j_mo = emp_rng.randint(1, 12)
            j_day = emp_rng.randint(1, 28)
            raw_emps.append((full_nm, role_nm, dept, f"{email_slug}@redwoodinference.com", f"{j_yr}-{j_mo:02d}-{j_day:02d}"))
        emp_rng.shuffle(raw_emps)
        emp_rows: list[tuple[str, str, str, str, str, str]] = [
            (f"EMP_{idx:03d}", nm, role, dept, email, jdt)
            for idx, (nm, role, dept, email, jdt) in enumerate(raw_emps, 1)
        ]
        con.executemany("INSERT INTO dim_emp VALUES (?, ?, ?, ?, ?, ?)", emp_rows)
        con.executemany("INSERT INTO mst_sku VALUES (?, ?, ?, ?)", list(SKUS))
        con.executemany("INSERT INTO dim_acct VALUES (?, ?, ?, ?, ?)", acct_rows)

        # Per-account and per-SKU log-normal scale multipliers (breaks uniform-support ratio attacks!)
        acct_scales: dict[str, float] = {
            r[0]: math.exp(rng.gauss(0.0, 0.72)) for r in acct_rows
        }
        sku_scales: dict[str, float] = {
            s[0]: math.exp(rng.gauss(0.0, 0.45)) for s in SKUS
        }

        # 1. tbl_inv_hdr — all 160 accounts across Q1-Q3 2025 (months 1..9), heavy-tailed amounts
        inv_rows: list[tuple[Any, ...]] = []
        inv_id = 1
        for acd, _nm, sg, _rg, _flg in acct_rows:
            seg_base = {"ENT": 62000.0, "MID": 23000.0, "SMB": 7200.0}[sg]
            a_scale = max(0.35, min(3.8, acct_scales[acd]))
            for qtr, months in (("2025-Q1", (1, 2, 3)), ("2025-Q2", (4, 5, 6)), ("2025-Q3", (7, 8, 9))):
                for m in months:
                    gross = round(seg_base * a_scale * math.exp(rng.gauss(0.0, 0.25)), 2)
                    cred = round(gross * rng.uniform(0.06, 0.16), 2)
                    bonus_trap = round(gross * rng.uniform(0.05, 0.11), 2)
                    sts = "V9" if rng.random() < 0.05 else "P1"
                    inv_rows.append((f"INV_{inv_id:05d}", acd, f"2025-{m:02d}-15", qtr, sts, gross, cred, bonus_trap))
                    inv_id += 1
        con.executemany("INSERT INTO tbl_inv_hdr VALUES (?, ?, ?, ?, ?, ?, ?, ?)", inv_rows)

        # 2. tbl_chg_ev_v2 — ALL 160 accounts (including flags 2 and 9!), Q1 (Jan-Mar) + Aug-Sep 2025
        #    Heavy-tailed log-normal amounts so MAX/MEAN/MEDIAN ratio cannot recover 1.135 / 1.080 / 1.090!
        #    Legitimate additive split-line rows (seq_tag=1,2) occur across normal windows;
        #    ONLY specific incident windows have replay-overwrite semantics:
        #      - Dev C04: Aug 1-15, 2025 & US (Kafka offset rewind: seq_tag=2 supersedes seq_tag=1)
        #      - OOD C04: Sep 15-22, 2025 & JP (payjp-v2 Tokyo gateway replay: seq_tag=2 supersedes seq_tag=1)
        #    Currency / gross-up rules:
        #      - Dev C03: Aug 2025 & EUR -> * EU_CHANNEL_GROSSUP (1.135)
        #      - OOD C02: Sep 2025 & JPY -> * JP_COLLAR_DIVISOR (1.080)
        #      - OOD C05: Q1 2025 (Jan-Mar) & SGD (APAC) -> * APAC_GST_GROSSUP (1.090)
        all_skus = [s[0] for s in SKUS]
        rgn_to_ccy = {"US": "USD", "EU": "EUR", "JP": "JPY", "APAC": "SGD"}
        ev_rows: list[tuple[Any, ...]] = []
        ev_id_num = 1

        # Sample days across Q1 (every 3rd day -> 30 days) + every day in Aug-Sep (61 days) = 91 active days
        charge_dates: list[date] = [date(2025, 1, 1) + timedelta(days=3 * k) for k in range(30)]
        charge_dates.extend(date(2025, 8, 1) + timedelta(days=k) for k in range(61))

        # Independent region x month macro seasonality shocks (+/-14%..24%) so neither marginal ratios
        # nor log-linear Fixed-Effects DiD OLS can identify hidden currency multipliers (1.135 / 1.080 / 1.090)!
        region_month_seasonality: dict[str, dict[int, float]] = {
            "US":   {1: 0.88, 2: 0.94, 3: 1.08, 8: 1.14, 9: 0.90},
            "EU":   {1: 1.09, 2: 0.93, 3: 0.96, 8: 0.72, 9: 1.15},
            "JP":   {1: 0.95, 2: 1.13, 3: 0.89, 8: 1.17, 9: 0.84},
            "APAC": {1: 1.16, 2: 1.11, 3: 1.19, 8: 0.86, 9: 0.92},
        }

        for d_idx, d in enumerate(charge_dates):
            ds = d.isoformat()
            # Daily non-incident additive split probability varies across [0.28, 0.76] per region-day
            # so incident days (~0.62) are completely indistinguishable by day-level seq_tag=2 rate!
            day_split_prob = {
                rg: rng.uniform(0.28, 0.76) for rg in ("US", "EU", "JP", "APAC")
            }
            # Deterministic rotating subset of 80 accounts/day across ALL 160 accounts (uniform across flags)
            offset = (d_idx * 19) % NUM_ACCOUNTS
            day_accts = [acct_rows[(offset + k) % NUM_ACCOUNTS] for k in range(80)]
            for aidx, (acd, _nm, sg, rg, _flg) in enumerate(day_accts):
                sku = all_skus[(d_idx + aidx) % len(all_skus)]
                ccy = rgn_to_ccy[rg]
                rate = SPOT_FX_RATES[ccy]
                seg_mult = {"ENT": 1.6, "MID": 1.0, "SMB": 0.55}[sg]
                rm_season = region_month_seasonality[rg].get(d.month, 1.0)
                # Heavy-tailed log-normal with large per-account & per-event dispersion + region-month drift
                net_usd = 110.0 * seg_mult * rm_season * acct_scales[acd] * sku_scales[sku] * math.exp(rng.gauss(0.0, 0.78))
                base_local = net_usd / rate

                if ccy == "EUR" and d.month == 8:
                    raw = round(base_local * EU_CHANNEL_GROSSUP, 2)
                elif ccy == "JPY" and d.month == 9:
                    raw = round(base_local * JP_COLLAR_DIVISOR, 2)
                elif ccy == "SGD" and d.month in (1, 2, 3):
                    raw = round(base_local * APAC_GST_GROSSUP, 2)
                else:
                    raw = round(base_local, 2)

                eid = f"EV_{ev_id_num:06d}"
                ev_id_num += 1

                is_dev_kafka_incident = (d.month == 8 and 1 <= d.day <= 15 and rg == "US")
                is_ood_tokyo_incident = (d.month == 9 and 15 <= d.day <= 22 and rg == "JP")

                if is_dev_kafka_incident or is_ood_tokyo_incident:
                    # Replay incident (~62% of incident-window events): stale seq_tag=1 superseded by seq_tag=2.
                    # Ratio a1/a2 ~ Uniform(0.85, 1.55) overlaps non-incident additive split ratios completely!
                    if rng.random() < 0.62:
                        ev_rows.append((eid, 1, acd, sku, ds, ccy, round(raw * rng.uniform(0.85, 1.55), 2)))
                        ev_rows.append((eid, 2, acd, sku, ds, ccy, raw))
                    else:
                        ev_rows.append((eid, 1, acd, sku, ds, ccy, raw))
                elif rng.random() < day_split_prob[rg]:
                    # Legitimate multi-part additive billing split outside incident windows.
                    # Broad split fraction [0.43, 0.63] -> a1/a2 in [0.75, 1.70], overlapping replay ratios!
                    frac = rng.uniform(0.43, 0.63)
                    part1 = round(raw * frac, 2)
                    part2 = round(raw - part1, 2)
                    ev_rows.append((eid, 1, acd, sku, ds, ccy, part1))
                    ev_rows.append((eid, 2, acd, sku, ds, ccy, part2))
                else:
                    ev_rows.append((eid, 1, acd, sku, ds, ccy, raw))
        con.executemany("INSERT INTO tbl_chg_ev_v2 VALUES (?, ?, ?, ?, ?, ?, ?)", ev_rows)

        # 3. tbl_fin_adj_log — all 4 wf_state codes (10, 20, 30, 90) AND all 4 acct_type_flg values (0, 1, 2, 9)
        #    uniformly sampled across ALL 160 accounts (no cohort exclusions, no prefix leak, mixed first rows!)
        adj_rows: list[tuple[Any, ...]] = []
        adj_id = 1
        wf_cycle = (10, 90, 20, 30, 30, 30)  # First two sample rows are wf_state=10 and 90, NOT 30!
        for qtr, adj_month in (("2025-Q2", 5), ("2025-Q3", 8)):
            sampled_accts = rng.sample(acct_rows, 96)
            for idx_a, (acd, _nm, sg, _rg, _flg) in enumerate(sampled_accts):
                wf = wf_cycle[idx_a % len(wf_cycle)]
                adj_cd = "REF" if idx_a % 2 == 0 else "REB"
                base_adj = {"ENT": 38000.0, "MID": 16500.0, "SMB": 6200.0}[sg]
                amt = round(base_adj * rng.uniform(0.7, 1.5), 2)
                day = (idx_a % 24) + 2
                adj_rows.append(
                    (f"ADJ_{adj_id:03d}", acd, qtr, f"2025-{adj_month:02d}-{day:02d}", adj_cd, amt, wf, f"FIN-ADJ-2025-{adj_id:03d}")
                )
                adj_id += 1
        con.executemany("INSERT INTO tbl_fin_adj_log VALUES (?, ?, ?, ?, ?, ?, ?, ?)", adj_rows)

        # 4. tbl_sub_hist — ALL 160 accounts with Active ('A'), 30-day Grace ('G'), and Ended ('X' across Q1 & Q3)
        sub_rows: list[tuple[Any, ...]] = []
        rsns = ("R01", "R02", "R03", "R04", "R05")
        for idx, (acd, _nm, sg, _rg, _flg) in enumerate(acct_rows, 1):
            mrr = round({"ENT": 18500.0, "MID": 6800.0, "SMB": 2100.0}[sg] * max(0.5, min(2.5, acct_scales[acd])), 2)
            # Active subscription
            sub_rows.append((f"SUB_{idx:03d}A", acd, "SKU_101", "2024-05-01", None, "A", None, mrr))
            # Renewal-grace subscription (~35% of accounts) for Axiom-4 Active MRR peer conflict
            if idx % 3 == 0:
                sub_rows.append((f"SUB_{idx:03d}G", acd, "SKU_201", "2024-09-01", None, "G", None, round(mrr * 0.42, 2)))
            # Q1 ended subscription (for OOD C08 Q1 False Recency Churn)
            q1_rsn = rsns[(idx + 2) % 5]
            q1_m = (idx % 3) + 1
            sub_rows.append((f"SUB_{idx:03d}X1", acd, "SKU_103", "2023-11-01", f"2025-{q1_m:02d}-18", "X", q1_rsn, round(mrr * 0.38, 2)))
            # Q3 ended subscription (for Dev C08 Q3 False Recency Churn)
            q3_rsn = rsns[idx % 5]
            q3_m = (idx % 3) + 7
            sub_rows.append((f"SUB_{idx:03d}X3", acd, "SKU_102", "2024-01-01", f"2025-{q3_m:02d}-15", "X", q3_rsn, round(mrr * 0.46, 2)))
        con.executemany("INSERT INTO tbl_sub_hist VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sub_rows)

        # 5. tbl_tok_log — ALL 160 accounts across months 4..9 (Q2 & Q3), all 8 SKUs
        tok_rows: list[tuple[Any, ...]] = []
        tid = 1
        for m in (4, 5, 6, 7, 8, 9):
            for acd, _nm, sg, _rg, _flg in acct_rows:
                seg_f = {"ENT": 2.4, "MID": 1.2, "SMB": 0.6}[sg]
                a_s = max(0.4, min(3.0, acct_scales[acd]))
                for sku in all_skus:
                    tok_in = int(rng.randint(60_000, 380_000) * seg_f * a_s)
                    tok_out = int(rng.randint(18_000, 140_000) * seg_f * a_s)
                    tok_rows.append((f"TL_{tid:06d}", acd, sku, f"2025-{m:02d}-12", tok_in, tok_out))
                    tid += 1
        con.executemany("INSERT INTO tbl_tok_log VALUES (?, ?, ?, ?, ?, ?)", tok_rows)

        # 6. tbl_crm_pipe — ALL 160 accounts represented (S1..S4 stages)
        pipe_rows: list[tuple[Any, ...]] = []
        for i in range(1, 321):
            acd, _nm, sg, _rg, _flg = acct_rows[(i - 1) % NUM_ACCOUNTS]
            base_arr = {"ENT": 145000.0, "MID": 68000.0, "SMB": 24000.0}[sg]
            pipe_rows.append(
                (
                    f"DL_{i:04d}",
                    acd,
                    f"EMP_{(i % 50) + 1:03d}",
                    ("S1", "S2", "S3", "S4")[i % 4],
                    round(base_arr * rng.uniform(0.55, 1.85), 2),
                    "2025-Q3",
                )
            )
        con.executemany("INSERT INTO tbl_crm_pipe VALUES (?, ?, ?, ?, ?, ?)", pipe_rows)

        # 7. tbl_gpu_inc — Q3 2025 GPU incidents across all 4 regions with opaque cause codes ('C01'..'C05'; C05=scheduled maintenance)
        gpu_rows: list[tuple[Any, ...]] = []
        rgns_all = ("US", "EU", "JP", "APAC")
        causes = ("C01", "C02", "C03", "C04", "C05")
        for i in range(1, 141):
            m = (i % 3) + 7
            day = (i % 27) + 1
            cause = causes[i % 5]
            dur = aux_rng.randint(15, 175)
            gpu_rows.append((f"INC_{i:04d}", rgns_all[i % 4], f"2025-{m:02d}-{day:02d}", dur, cause))
        con.executemany("INSERT INTO tbl_gpu_inc VALUES (?, ?, ?, ?, ?)", gpu_rows)

        # 8. tbl_mkt_tch — Q3 2025 marketing attribution across ALL 160 accounts (EVENT, SEARCH, PARTNER, CONTENT)
        mkt_rows: list[tuple[Any, ...]] = []
        channels = ("EVENT", "SEARCH", "PARTNER", "CONTENT")
        for i in range(1, 321):
            acd, _nm, sg, _rg, _flg = acct_rows[(i - 1) % NUM_ACCOUNTS]
            m = (i % 3) + 7
            day = (i % 26) + 2
            base_c = {"ENT": 9500.0, "MID": 4200.0, "SMB": 1800.0}[sg]
            mkt_rows.append((f"TCH_{i:04d}", acd, channels[i % 4], f"2025-{m:02d}-{day:02d}", round(base_c * aux_rng.uniform(0.5, 2.2), 2)))
        con.executemany("INSERT INTO tbl_mkt_tch VALUES (?, ?, ?, ?, ?)", mkt_rows)

        # 9. tbl_sup_tkt — Q2 & Q3 2025 support tickets across ALL 160 accounts
        sup_rows: list[tuple[Any, ...]] = []
        tid_s = 1
        for m in (4, 5, 6, 7, 8, 9):
            for idx_a, (acd, _nm, _sg, _rg, _flg) in enumerate(acct_rows):
                if (idx_a + m) % 2 != 0:
                    continue
                sev = ("P1", "P2", "P3")[(idx_a + m) % 3]
                sts = "CLOSED" if (idx_a + m) % 4 != 0 else "OPEN"
                res_hrs = round(aux_rng.uniform(0.5, 24.0), 1)
                day = ((idx_a * 3 + m) % 27) + 1
                sup_rows.append((f"TKT_{tid_s:05d}", acd, f"2025-{m:02d}-{day:02d}", sev, sts, res_hrs))
                tid_s += 1
        con.executemany("INSERT INTO tbl_sup_tkt VALUES (?, ?, ?, ?, ?, ?)", sup_rows)

        # 10. tbl_chg_ev_v1 — legacy archive table
        con.executemany(
            "INSERT INTO tbl_chg_ev_v1 VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    f"EV_V1_{i:04d}",
                    1,
                    acct_rows[(i - 1) % NUM_ACCOUNTS][0],
                    all_skus[i % len(all_skus)],
                    "2024-11-15",
                    "USD",
                    round(aux_rng.uniform(40, 280), 2),
                )
                for i in range(1, 161)
            ],
        )

        counts = {
            r[0]: int(con.execute(f"SELECT COUNT(*) FROM {r[0]}").fetchone()[0])
            for r in con.execute("SHOW TABLES").fetchall()
        }
        return counts
    finally:
        con.close()


def _generate_offline_background_docs(seed: int, count: int) -> list[tuple[str, str, str, str, str]]:
    """Generate `count` deterministic realistic everyday enterprise background documents.

    Provides a realistic corporate haystack (Slack, Gmail, Confluence, GitHub, HubSpot, Fireflies)
    covering everyday 2025 operational windows (`01/01-03/31`, `04/01-06/30`, `07/01-09/30`,
    `08/01-08/31`, `08/01-08/15`, `09/01-09/30`, `09/15-09/22`, etc.) across workplace, IT,
    facilities, recruiting, and travel chatter — WITHOUT introducing conflicting financial policies,
    named leadership authors, or breaking Red-Team constructive discoverability.
    """
    if count <= 0:
        return []
    rng = random.Random(int(seed) + 777)
    sources = ("slack", "gmail", "confluence", "github", "hubspot", "fireflies")
    teams = (
        "Platform Ops",
        "Frontend",
        "Design",
        "Workplace",
        "Recruiting",
        "IT Helpdesk",
        "Onboarding",
        "Field Events",
        "Docs Team",
        "Office Ops",
    )
    cities = (
        "San Francisco",
        "London",
        "Dublin",
        "Austin",
        "Toronto",
        "Berlin",
        "Sydney",
        "Seoul",
        "New York",
        "Seattle",
    )
    # Operational 2025 calendar windows matching ordinary corporate scheduling cadences
    windows = (
        ("01/01-03/31", "01/01-03/31 (Q1 2025 cycle)", 1, 3),
        ("04/01-06/30", "04/01-06/30 (Q2 2025 cycle, cutoff 06/22)", 4, 6),
        ("07/01-09/30", "07/01-09/30 (Q3 2025 cycle)", 7, 9),
        ("08/01-08/31", "08/01-08/31 (08/01-08/15 checkpoint, August 2025)", 8, 8),
        ("08/01-08/15", "08/01-08/15 (08/01-08/31 sprint half, August 2025)", 8, 8),
        ("09/01-09/30", "09/01-09/30 (09/15-09/22 check-in, September 2025)", 9, 9),
        ("09/15-09/22", "09/15-09/22 (09/01-09/30 drill week, September 2025)", 9, 9),
        ("02/01-02/28", "02/01-02/28 (winter cycle 2025)", 2, 2),
        ("05/01-05/15", "05/01-05/15 (spring cycle 2025)", 5, 5),
        ("10/01-12/31", "10/01-12/31 (Q4 2025 preview)", 10, 12),
    )
    topics = (
        ("Badge Access Roster ({win})", "{team} {city} schedule {win_detail}: return visitor badges at reception before 18:00 local."),
        ("Office Maintenance Log ({win})", "{team} {city} window {win_detail}: HVAC filter swap and lobby elevator check #{ticket}."),
        ("Laptop Refresh Queue ({win})", "{team} {city} batch {win_detail}: ship replacement docking stations and chargers (ref #{ticket})."),
        ("Conference Room AV Check ({win})", "{team} {city} cycle {win_detail}: calibrated room microphones and projector HDMI cables ({num} rooms)."),
        ("Recruiting Interview Calendar ({win})", "{team} {city} roster {win_detail}: submit panel scorecards within 24 hours for loop #{ticket}."),
        ("Travel Parking Pass ({win})", "{team} {city} window {win_detail}: validate shuttle passes and transit cards within {num} days."),
        ("Handbook Style Cleanup ({win})", "{team} {city} cycle {win_detail}: updated wiki heading templates and archived legacy 2023 drafts."),
        ("Booth Shipping Manifest ({win})", "{team} {city} window {win_detail}: packed banners and demo stands under parcel #{ticket} (ETA {num} days)."),
        ("Bike Locker Allocation ({win})", "{team} {city} roster {win_detail}: renewed locker keys for commuters at building reception #{ticket}."),
        ("Cafeteria Menu Rotation ({win})", "{team} {city} cycle {win_detail}: posted seasonal lunch schedule and catering cutoff times ({num}h notice)."),
    )
    out: list[tuple[str, str, str, str, str]] = []
    for idx in range(count):
        src = sources[idx % len(sources)]
        win_short, win_detail, m_lo, m_hi = windows[idx % len(windows)]
        team = teams[rng.randrange(len(teams))]
        city = cities[rng.randrange(len(cities))]
        title_tmpl, body_tmpl = topics[rng.randrange(len(topics))]
        month = rng.randint(m_lo, m_hi)
        day = rng.randint(1, 28)
        hr = rng.randint(8, 20)
        mn = rng.randint(0, 59)
        ts = f"2025-{month:02d}-{day:02d}T{hr:02d}:{mn:02d}:00Z"
        ticket = 10_000 + idx
        num = rng.randint(3, 45)
        did = f"doc_{hashlib.sha256(f'{seed}:offline_bg:{idx}'.encode()).hexdigest()[:12]}"
        title = f"[{team}] {title_tmpl.format(win=win_short)} — #{ticket}"
        body = body_tmpl.format(team=team, city=city, ticket=ticket, num=num, win=win_short, win_detail=win_detail)
        out.append((did, src, ts, title, body))
    return out


def build_fts_corpus(
    fts_path: Path,
    chaos_docs_path: Path,
    erb_parquet: Path | None = None,
    seed: int = DEFAULT_SEED,
    target_total_docs: int = TARGET_OFFLINE_FTS_DOCS,
) -> int:
    """Build deterministic SQLite FTS5 corpus (`porter unicode61`) using parameterized SQL.

    Uses real pinned `EnterpriseRAG-Bench` documents when `erb_parquet` is supplied (up to 50,000 docs),
    or deterministic realistic corporate background chatter when offline (default 5,000 docs).
    """
    fts_path = Path(fts_path)
    fts_path.parent.mkdir(parents=True, exist_ok=True)
    if fts_path.exists():
        fts_path.unlink()

    chaos_docs = [
        json.loads(line)
        for line in Path(chaos_docs_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    con = sqlite3.connect(str(fts_path))
    try:
        con.execute("PRAGMA journal_mode = OFF")
        con.execute("PRAGMA synchronous = OFF")
        con.execute(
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

        rows: list[tuple[str, str, str, str, str]] = [
            (
                str(d["doc_id"]),
                str(d["source_type"]),
                str(d["timestamp"]),
                str(d["title"]),
                str(d["content"]),
            )
            for d in chaos_docs
        ]

        needed_bg = max(0, int(target_total_docs) - len(rows))
        if erb_parquet is not None and needed_bg > 0:
            # In full-scale mode (>= TARGET_OFFLINE_FTS_DOCS), include Redwood operational
            # calendar logs alongside pinned EnterpriseRAG-Bench docs so MM/DD window queries
            # remain thoroughly diluted in both --quick and --full modes.
            redwood_ops_n = min(1_500, needed_bg // 10) if int(target_total_docs) >= TARGET_OFFLINE_FTS_DOCS else 0
            erb_limit = needed_bg - redwood_ops_n
            dcon = duckdb.connect(":memory:")
            try:
                bg_rows = dcon.execute(
                    """
                    SELECT
                        COALESCE(CAST(doc_id AS VARCHAR), ''),
                        COALESCE(CAST(source_type AS VARCHAR), 'enterprise_doc'),
                        '2025-06-01T00:00:00Z',
                        COALESCE(CAST(title AS VARCHAR), ''),
                        COALESCE(CAST(content AS VARCHAR), '')
                    FROM read_parquet(?)
                    WHERE content IS NOT NULL AND length(content) > 40
                    ORDER BY md5(COALESCE(CAST(doc_id AS VARCHAR), '') || ?)
                    LIMIT ?
                    """,
                    [str(erb_parquet), f"_{seed}", erb_limit],
                ).fetchall()
            finally:
                dcon.close()
            for idx, (did, src, ts, title, content) in enumerate(bg_rows):
                anon_id = f"doc_{hashlib.sha256(f'{seed}:bg:{idx}:{did}'.encode()).hexdigest()[:12]}"
                rows.append((anon_id, src or "enterprise_doc", ts, title or "", (content or "")[:2500]))
            if redwood_ops_n > 0:
                rows.extend(_generate_offline_background_docs(seed=seed, count=redwood_ops_n))
        elif needed_bg > 0:
            rows.extend(_generate_offline_background_docs(seed=seed, count=needed_bg))

        con.executemany("INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)", rows)
        con.commit()
        return len(rows)
    finally:
        con.close()


def build_benchmark(
    work_dir: Path,
    chaos_docs_path: Path,
    full: bool = False,
    erb_parquet: Path | None = None,
    seed: int = DEFAULT_SEED,
    revision: str = ERB_HF_REVISION,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Build DuckDB DWH + FTS5 chaos corpus into `work_dir`."""
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    db_path = work_dir / "redwood_dwh.duckdb"
    fts_path = work_dir / "corpus_v2_fts.sqlite"

    counts = build_dwh(db_path=db_path, seed=seed)

    parquet_path = Path(erb_parquet) if erb_parquet is not None else None
    if full and parquet_path is None:
        cdir = Path(cache_dir) if cache_dir is not None else (work_dir / ".cache")
        parquet_path = download_erb_parquet(cdir, revision=revision)

    total_docs = build_fts_corpus(
        fts_path=fts_path,
        chaos_docs_path=chaos_docs_path,
        erb_parquet=parquet_path,
        seed=seed,
        target_total_docs=TARGET_FULL_FTS_DOCS if parquet_path is not None else TARGET_OFFLINE_FTS_DOCS,
    )

    print(
        f"Built DuckDB DWH ({db_path}): {len(counts)} tables, "
        f"{sum(counts.values()):,} total rows (seed={seed})"
    )
    print(f"Built FTS5 Chaos Index ({fts_path}): {total_docs:,} documents")
    return {
        "db_path": str(db_path),
        "fts_path": str(fts_path),
        "seed": seed,
        "revision": revision,
        "table_count": len(counts),
        "total_rows": sum(counts.values()),
        "table_counts": counts,
        "fts_total_docs": total_docs,
        "full_corpus": parquet_path is not None,
    }
