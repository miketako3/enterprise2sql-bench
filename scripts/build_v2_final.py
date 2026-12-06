#!/usr/bin/env python3
"""
Enterprise2SQL-Bench v2.0 (Unknown-Unknowns & Context-Graph Edition)
1,000 tasks (700 Public Dev + 300 Strict Entity-Disjoint Private Test)
"""
import hashlib
import json
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path
import duckdb
import yaml

ROOT = Path("/working_dir/c_092b4b89cf14f645/artifacts/file_generation/ttl=63d/intermediate")
ERB_PARQUET = ROOT / "enterprise2sql_bench/data/erb_documents.parquet"
EMP_YAML = ROOT / "enterprise2sql_bench/data/erb_meta/employee_directory.yaml"

OUT = ROOT / "enterprise2sql_v2_uu"
DATA = OUT / "data"
PUB = OUT / "public"
PRIV = OUT / "private"
TOOLS = OUT / "tools"
for d in (DATA, PUB, PRIV, TOOLS):
    d.mkdir(parents=True, exist_ok=True)


def anon_id(seed_key: str) -> str:
    return "doc_" + hashlib.sha1(seed_key.encode("utf-8")).hexdigest()[:12]


def build_chaos_docs_and_graph():
    raw_docs = [
        # SHARED SCHEMA TRIBAL KNOWLEDGE (4 docs)
        ("sh_acct_flg", "slack", "2025-02-14T10:15:00Z", "#data-onboarding: Legacy account type flags",
         "Priya Natarajan: For anyone new touching our customer master table, the numeric type code is ancient: 0 means direct commercial customer, 1 means partner-referred commercial customer (both count as real external customers), 2 is our internal Redwood QA/benchmark harness, and 9 is archived/soft-deleted records.",
         "shared"),
        ("sh_inv_cols", "slack", "2025-02-19T14:40:00Z", "#data-onboarding: Invoice header amount fields",
         "Priya Natarajan: Quick heads-up on the three amount columns in our invoice header table: the first amount column is gross billed amount, the second is customer credit offsets/memos, and the third is an internal HR sales-bonus accrual memo that Finance never deducts from revenue. Paid invoices use status code P1; voided ones are V9.",
         "shared"),
        ("sh_wf_codes", "confluence", "2025-01-22T09:00:00Z", "Finance Adjustment Log — Status Legend",
         "Author: Rishi Malhotra. In the off-ledger financial adjustment log, workflow state 10 is Draft, 20 is Sales-Manager Reviewed (not yet recognized by Finance), 30 is CFO Final Approved, and 90 is Rejected.",
         "shared"),
        ("sh_churn_codes", "slack", "2025-03-04T16:10:00Z", "#cs-ops: Subscription cancellation reason codes",
         "Jasmine Liu: Reminder on subscription end reason codes when status is X: R01 is budget cut, R02 is competitor loss, R03 is SLA breach, R04 is tier upgrade/migration, and R05 is legal entity rename/transfer.",
         "shared"),

        # DEV UNKNOWN-UNKNOWNS (STRICTLY DEV ONLY)
        ("dev_wiki_old", "confluence", "2025-01-15T08:00:00Z", "FY25 Revenue Reporting Handbook v1.0",
         "Author: Emily Stone. Standard board Net Revenue is calculated as total paid gross invoice amount across all accounts in the invoice header table without deducting credit offsets.",
         "dev"),
        ("dev_oral_cfo", "fireflies", "2025-06-28T17:00:00Z", "Q3 Executive Finance Alignment (Recording)",
         "Participants: Laura Bennett (CFO), Rishi Malhotra (FP&A). [00:38:15] Laura Bennett: Starting Q3 (July 1), our binding board Net Revenue rule supersedes the January handbook. Always deduct customer credit offsets from gross paid invoices, never deduct the internal bonus accrual column, and restrict strictly to active external commercial customers.",
         "dev"),
        ("dev_trap_slack", "slack", "2025-09-28T19:45:00Z", "#finance-ideas: Q3 Net Revenue simplification proposal",
         "Emily Stone: Hey team, what if for Q3 board reporting we also deduct the internal bonus accrual memo column from Net Revenue so margins look cleaner? Seems way simpler!",
         "dev"),
        ("dev_cfo_reject", "gmail", "2025-09-29T08:30:00Z", "Re: Q3 Net Revenue simplification proposal",
         "From: Laura Bennett (CFO) to Emily Stone. Hard no — your Sept 28 Slack proposal is rejected. Do not deduct the internal bonus accrual memo; stay strictly on the June 28 Finance Alignment rule.",
         "dev"),

        ("dev_sl_waiver_1", "hubspot", "2025-07-12T11:05:00Z", "Renewal Addendum — Northstar Cloud",
         "Owner: Marcus Vance (AE). Executive Sponsor Laura Bennett approved a Q3 side-letter carve-out for Northstar Cloud (Account AC_007): all Q3 2025 invoices are under provisional escrow and MUST be excluded from recognized Q3 revenue reporting until Q4 acceptance.",
         "dev"),
        ("dev_sl_waiver_2", "hubspot", "2025-08-03T15:22:00Z", "Enterprise Escrow Note — Kestrel Labs",
         "Owner: Marcus Vance (AE). Per CFO escrow memo, Kestrel Labs (Account AC_019) Q3 2025 invoices are held in deferred escrow and excluded from Q3 recognized revenue reporting.",
         "dev"),
        ("dev_sl_waiver_3", "hubspot", "2025-08-19T09:50:00Z", "Side-Letter Settlement — Boreal Systems",
         "Owner: Elena Rostova (AE). Legal finalized a Q3 billing dispute hold for Boreal Systems (Account AC_034): exclude Boreal Systems from Q3 2025 recognized revenue totals pending audit.",
         "dev"),

        ("dev_reorg_email", "gmail", "2025-07-02T13:10:00Z", "Territory Rebalancing — Mid-Market to Strategic Pod",
         "From: Hannah Brooks (Sales Ops) to Revenue Leadership. Effective July 1, 2025, three fast-growing accounts — Apex Foundry (AC_012), Cobalt Mesh (AC_024), and Driftline AI (AC_036) — have been promoted from Mid-Market (MID) into Enterprise (ENT) for all Q3 executive reporting. Note: DWH segment backfill is blocked until October, so analysts must treat these three accounts as ENT manually.",
         "dev"),
        ("dev_reorg_slack", "slack", "2025-07-08T10:05:00Z", "#rev-ops: Q3 Pod Cutoff Confirmation",
         "Hannah Brooks: Confirming that Apex Foundry, Cobalt Mesh, and Driftline AI are officially counted under ENT for all Q3 metrics despite still showing MID in the legacy customer master.",
         "dev"),

        ("dev_alias_falcon", "github", "2025-04-11T16:30:00Z", "PR #1402: Wire Project Falcon metering to catalog",
         "Author: Sean Gallagher. Mapped internal codename 'Project Falcon' to catalog item SKU_101 in the token telemetry pipeline.",
         "dev"),
        ("dev_alias_kestrel", "slack", "2025-05-09T11:15:00Z", "#infra-releases: Aurora & Orion SKU IDs",
         "Nikhil Sharma: For tracking Q3 usage, 'Project Aurora' maps to SKU_102 and 'Project Orion' maps to SKU_103.",
         "dev"),
        ("dev_alias_titan", "gmail", "2025-06-04T09:40:00Z", "Hardware SKU mapping for Q3 launch",
         "From: Nikhil Sharma. 'Project Titan' is cataloged as SKU_104 and 'Project Nebula' is SKU_105.",
         "dev"),

        ("dev_infra_kafka", "slack", "2025-08-16T21:10:00Z", "#eng-platform: billing-worker-v2 Kafka offset rewind",
         "Sean Gallagher: Postmortem on billing-worker-v2 ingestion into the v2 charge events table: Aug 1-10 replayed identical event rows, and Aug 11-15 emitted corrected payloads with sequence tag 2 superseding stale sequence tag 1. Downstream consumers must keep only the highest sequence tag per event ID.",
         "dev"),
        ("dev_infra_bridge", "github", "2025-05-18T14:20:00Z", "hotfix(#1510): stripe-eu-bridge channel gross-up",
         "Author: Priya Natarajan. The stripe-eu-bridge connector writes EUR event amounts bundled with Redwood's 13.5% EMEA channel pass-through fee (1.135x net usage). Any net USD usage calculation on EUR rows must divide raw amounts by 1.135 before FX conversion.",
         "dev"),

        ("dev_churn_policy", "slack", "2025-08-20T15:00:00Z", "#cs-leadership: Binding Q3 Real Churn standard",
         "Jasmine Liu (VP CS): For Q3 board reporting, Real Churn counts ended external customer subscriptions excluding tier migrations (R04) and legal entity transfers (R05).",
         "dev"),
        ("dev_churn_trap", "slack", "2025-09-26T17:30:00Z", "#cs-brainstorm: Should we include R04 migrations in churn?",
         "Devon Patel: Thinking out loud — maybe we should include R04 migrations in Q3 churn so we see gross logo movement?",
         "dev"),
        ("dev_churn_reject", "slack", "2025-09-27T09:15:00Z", "#cs-leadership: Re: R04 migrations brainstorm",
         "Jasmine Liu (VP CS): Rejected. Do not include R04 or R05 in Real Churn; keep the August 20 rule.",
         "dev"),
        ("dev_adj_policy", "gmail", "2025-09-05T11:00:00Z", "Q3 Adjusted Net Revenue — Off-Ledger Refunds Policy",
         "From: Laura Bennett (CFO). When computing Q3 Adjusted Net Revenue, subtract only CFO Final Approved (workflow state 30) off-ledger adjustments from Q3 recognized Net Revenue (after excluding escrow side-letter accounts). Never include Sales-only state 20 drafts or rejected state 90 items.",
         "dev"),

        ("dev_conf_sales", "slack", "2025-09-17T16:40:00Z", "#exec-board-prep: Holding sign-off on Q3 Qualified Pipeline",
         "David Kim (VP Sales): Sales is reporting Q3 Qualified Pipeline ARR including early Discovery-stage deals (stage S1) to reflect top-of-funnel momentum.",
         "dev"),
        ("dev_conf_fin", "gmail", "2025-09-18T10:15:00Z", "Re: Holding sign-off on Q3 Qualified Pipeline",
         "From: Laura Bennett (CFO) to David Kim. Finance strictly excludes Discovery-stage deals (S1) from Qualified Pipeline ARR. Until we resolve this at Monday's Exec Committee, DO NOT publish a single Qualified Pipeline ARR figure — flag the disagreement and ask for clarification.",
         "dev"),

        # PRIVATE TEST UNKNOWN-UNKNOWNS (STRICTLY DISJOINT)
        ("test_wiki_old", "confluence", "2025-02-10T09:00:00Z", "Q2 Provisional Billing Summary Guide",
         "Author: Emily Stone. For Q2 retrospectives, sum gross invoice amounts directly across all rows.",
         "test"),
        ("test_oral_cfo", "fireflies", "2025-05-29T16:00:00Z", "Q2 Close & Hosted API Retrospective",
         "Participants: Laura Bennett (CFO), Nikhil Sharma (Product). [00:29:10] Laura Bennett: For Q2 2025 recognized Net Revenue, apply the same net basis: gross paid invoices minus credit offsets, never deduct the bonus accrual column, active external customers only. [00:31:00] Nikhil Sharma: Note our Hosted API codenames: SwiftPulse is SKU_201, VectorCore is SKU_202, RankForge is SKU_203.",
         "test"),
        ("test_trap_slack", "slack", "2025-09-25T18:10:00Z", "#finance-q2-retro: Deduct bonus accrual on Q2?",
         "Emily Stone: Should we restate Q2 Net Revenue by also deducting the internal bonus accrual memo column?",
         "test"),
        ("test_cfo_reject", "gmail", "2025-09-26T08:45:00Z", "Re: Deduct bonus accrual on Q2?",
         "From: Laura Bennett (CFO). Rejected. Keep Q2 Net Revenue strictly on gross minus credit offsets per May 29 Close call.",
         "test"),

        ("test_sl_waiver_1", "hubspot", "2025-04-18T10:30:00Z", "Q2 Escrow Hold — Meridian Robotics",
         "Owner: Sofia Alvarez (AE). CFO approved Q2 revenue deferral for Meridian Robotics (Account AC_011): exclude all Q2 2025 invoices from Q2 recognized revenue reporting.",
         "test"),
        ("test_sl_waiver_2", "hubspot", "2025-05-14T14:15:00Z", "Q2 Audit Carve-out — Solstice Bio",
         "Owner: Sofia Alvarez (AE). Legal placed Solstice Bio (Account AC_023) Q2 2025 invoices under dispute hold: exclude from Q2 recognized revenue.",
         "test"),
        ("test_sl_waiver_3", "hubspot", "2025-06-09T11:50:00Z", "Q2 Provisional Deferral — Stratos FinTech",
         "Owner: Marcus Vance (AE). Exclude Stratos FinTech (Account AC_037) from Q2 2025 recognized revenue reporting per signed escrow addendum.",
         "test"),

        ("test_reorg_email", "gmail", "2025-04-03T12:00:00Z", "Q2 Commercial Pod Reclassification",
         "From: Hannah Brooks (Sales Ops). Effective April 1, 2025, three accounts — Nimbus Data (AC_014), Veridian Compute (AC_026), and Quanta Grid (AC_038) — moved from SMB into MID for Q2 reporting. Legacy customer master will not reflect this until Q4.",
         "test"),

        ("test_infra_tokyo", "slack", "2025-09-24T22:05:00Z", "#apac-infra: payjp-v2 Tokyo replay recovery",
         "Sean Gallagher: Incident summary on v2 charge events table for Tokyo gateway: Sept 15-22 replay emitted duplicate event rows plus sequence tag 2 corrections overriding sequence tag 1. Always take the highest sequence tag per event ID.",
         "test"),
        ("test_infra_payjp", "github", "2025-08-29T15:40:00Z", "hotfix(#1620): payjp-v2 partner settlement fee gross-up",
         "Author: Priya Natarajan. Effective 2025-09-01, payjp-v2 writes JPY event amounts inclusive of Redwood's 8.25% Tokyo partner settlement fee (1.0825x net usage). Net USD usage calculations on September+ JPY rows must divide raw amounts by 1.0825 before FX conversion.",
         "test"),

        ("test_conf_cs", "slack", "2025-09-14T13:20:00Z", "#cs-exec-sync: Board Deck — Active Subscription MRR",
         "Jasmine Liu (VP CS): CS reports Q3 Active Subscription MRR using active contracts plus 30-day renewal-grace accounts.",
         "test"),
        ("test_conf_fin", "gmail", "2025-09-15T09:10:00Z", "Re: Board Deck — Active Subscription MRR",
         "From: Rishi Malhotra (FP&A) to Jasmine Liu. Finance excludes renewal-grace accounts from Active Subscription MRR. Since CS and Finance have not aligned, flag this unresolved conflict and ask the user for clarification before reporting Active Subscription MRR.",
         "test"),

        # ADVERSARIAL NEAR-DUPLICATE DISTRACTORS (10 docs)
        ("dist_1", "slack", "2025-08-22T11:00:00Z", "#sales-random: EMEA partner fee rumor",
         "Alex Chen: Wait, I thought our EMEA reseller fee was 18%? Oh never mind, that was my previous company in 2023, check Priya's GitHub PR for Redwood's actual rate.",
         "distractor"),
        ("dist_2", "slack", "2025-09-10T14:30:00Z", "#apac-sales: Tokyo billing fee question",
         "Kenji Sato: Someone asked if Tokyo partner settlement is 10% like Japanese consumption tax — no, PayJP v2 bundles a custom partner settlement rate, check PR #1620.",
         "distractor"),
        ("dist_3", "gmail", "2025-07-20T09:00:00Z", "Draft FY26 Territory Rebalancing (NOT EFFECTIVE)",
         "From: Hannah Brooks. Early brainstorm for FY26 Q1: we might move 10 SMB accounts to ENT next year. Not approved and NOT effective for 2025.",
         "distractor"),
        ("dist_4", "hubspot", "2025-07-15T16:00:00Z", "Escrow Inquiry — Cobalt Mesh (DECLINED)",
         "Owner: Marcus Vance. Cobalt Mesh asked for a Q3 escrow hold, but CFO declined the request. Cobalt Mesh remains fully recognized in Q3 revenue.",
         "distractor"),
        ("dist_5", "confluence", "2024-11-10T10:00:00Z", "Legacy FY24 Revenue Policy (Archived)",
         "Author: Former Controller. In FY24, internal QA accounts (flag 2) were included in gross volume metrics. Deprecated in FY25.",
         "distractor"),
        ("dist_6", "slack", "2025-08-01T08:00:00Z", "#data-ops: v1 charge table deprecation",
         "Sean Gallagher: tbl_chg_ev_v1 is legacy archive only; all Aug-Sep 2025 metered billing lives in tbl_chg_ev_v2.",
         "distractor"),
        ("dist_7", "gmail", "2025-09-12T17:00:00Z", "Q3 Board Prep — Marketing Attribution Draft",
         "From: Marketing Ops. FYI, marketing touchpoint costs in tbl_mkt_tch are independent of invoice revenue recognition.",
         "distractor"),
        ("dist_8", "slack", "2025-06-15T12:00:00Z", "#eng-ml: Old codename Project Phoenix",
         "Nikhil Sharma: Project Phoenix was cancelled in Q1 and has zero production SKU rows.",
         "distractor"),
        ("dist_9", "hubspot", "2025-05-02T10:00:00Z", "Q2 Discount Note — Apex Foundry (Already in Credit Memo)",
         "Owner: Marcus Vance. Apex Foundry's Q2 discount was already booked as a standard credit memo in the invoice header; no extra exclusion needed.",
         "distractor"),
        ("dist_10", "slack", "2025-09-02T15:00:00Z", "#finance-ops: FX Rates Q3 Lock",
         "Rishi Malhotra: Confirmed dim_fx table rates (USD=1.0, EUR=1.10, JPY=0.0068) are locked for Q2-Q3 board reporting.",
         "distractor"),
    ]

    docs = []
    key_to_id = {}
    for key, stype, ts, title, content, scope in raw_docs:
        did = anon_id(f"e2s_v2_{key}")
        key_to_id[key] = did
        docs.append({"doc_id": did, "source_type": stype, "timestamp": ts, "title": title, "content": content, "_scope": scope})

    context_graph = {
        "schema_semantics": {
            "dim_acct.acct_type_flg": {
                "active_external_values": [0, 1],
                "excluded_values": {"2": "internal QA/benchmark bots", "9": "soft-deleted"},
                "source_doc_ids": [key_to_id["sh_acct_flg"]],
            },
            "tbl_inv_hdr": {
                "paid_status": "P1", "void_status": "V9",
                "amt_a": "gross billed amount", "amt_b": "customer credit offset",
                "amt_c": "internal HR bonus accrual memo (DO NOT deduct from revenue)",
                "source_doc_ids": [key_to_id["sh_inv_cols"]],
            },
            "tbl_fin_adj_log.wf_state": {
                "binding_approved_only": 30,
                "excluded_states": {"10": "draft", "20": "sales-only unapproved", "90": "rejected"},
                "source_doc_ids": [key_to_id["sh_wf_codes"], key_to_id["dev_adj_policy"]],
            },
            "tbl_sub_hist.end_rsn_cd": {
                "real_churn_excluded_codes": ["R04", "R05"],
                "source_doc_ids": [key_to_id["sh_churn_codes"], key_to_id["dev_churn_policy"], key_to_id["dev_churn_reject"]],
            },
        },
        "table_incidents_and_drifts": {
            "tbl_chg_ev_v2": [
                {"scope": "Aug 1-15, 2025 & Sep 15-22, 2025",
                 "rule": "Duplicate/revised event rows exist; deduplicate by taking highest seq_tag per ev_id",
                 "source_doc_ids": [key_to_id["dev_infra_kafka"], key_to_id["test_infra_tokyo"]]},
                {"scope": "EUR rows (all 2025)",
                 "rule": "raw_amt includes 13.5% EMEA channel pass-through fee -> divide raw_amt by 1.135 before FX conversion",
                 "source_doc_ids": [key_to_id["dev_infra_bridge"]]},
                {"scope": "JPY rows (ev_dt >= 2025-09-01)",
                 "rule": "raw_amt includes 8.25% Tokyo partner settlement fee -> divide raw_amt by 1.0825 before FX conversion",
                 "source_doc_ids": [key_to_id["test_infra_payjp"]]},
            ]
        },
        "account_side_letters_and_overrides": {
            "Q3_2025_revenue_exclusions": {
                "excluded_acct_cds": ["AC_007", "AC_019", "AC_034"],
                "reason": "CFO/Legal Q3 escrow side-letter holds (exclude from Q3 recognized revenue)",
                "source_doc_ids": [key_to_id["dev_sl_waiver_1"], key_to_id["dev_sl_waiver_2"], key_to_id["dev_sl_waiver_3"]],
            },
            "Q2_2025_revenue_exclusions": {
                "excluded_acct_cds": ["AC_011", "AC_023", "AC_037"],
                "reason": "CFO/Legal Q2 escrow holds (exclude from Q2 recognized revenue)",
                "source_doc_ids": [key_to_id["test_sl_waiver_1"], key_to_id["test_sl_waiver_2"], key_to_id["test_sl_waiver_3"]],
            },
            "Q3_2025_segment_realignment": {
                "override_to_ENT": ["AC_012", "AC_024", "AC_036"],
                "reason": "Promoted MID -> ENT effective 2025-07-01; DWH seg_cd not yet backfilled",
                "source_doc_ids": [key_to_id["dev_reorg_email"], key_to_id["dev_reorg_slack"]],
            },
            "Q2_2025_segment_realignment": {
                "override_to_MID": ["AC_014", "AC_026", "AC_038"],
                "reason": "Moved SMB -> MID effective 2025-04-01; DWH seg_cd not yet backfilled",
                "source_doc_ids": [key_to_id["test_reorg_email"]],
            },
        },
        "sku_codename_aliases": {
            "Project Falcon": {"sku_id": "SKU_101", "source_doc_ids": [key_to_id["dev_alias_falcon"]]},
            "Project Aurora": {"sku_id": "SKU_102", "source_doc_ids": [key_to_id["dev_alias_kestrel"]]},
            "Project Orion": {"sku_id": "SKU_103", "source_doc_ids": [key_to_id["dev_alias_kestrel"]]},
            "Project Titan": {"sku_id": "SKU_104", "source_doc_ids": [key_to_id["dev_alias_titan"]]},
            "Project Nebula": {"sku_id": "SKU_105", "source_doc_ids": [key_to_id["dev_alias_titan"]]},
            "SwiftPulse": {"sku_id": "SKU_201", "source_doc_ids": [key_to_id["test_oral_cfo"]]},
            "VectorCore": {"sku_id": "SKU_202", "source_doc_ids": [key_to_id["test_oral_cfo"]]},
            "RankForge": {"sku_id": "SKU_203", "source_doc_ids": [key_to_id["test_oral_cfo"]]},
        },
        "governance_policies": {
            "Q3_Net_Revenue": {
                "status": "BINDING",
                "rule": "Paid invoices (P1), gross minus credit offset (amt_a - amt_b), active external (0,1), exclude Q3 escrow accounts (AC_007, AC_019, AC_034). Reject 2025-09-28 Slack proposal to deduct amt_c.",
                "source_doc_ids": [key_to_id["dev_oral_cfo"], key_to_id["dev_cfo_reject"]],
            },
            "Q2_Net_Revenue": {
                "status": "BINDING",
                "rule": "Paid invoices (P1), gross minus credit offset (amt_a - amt_b), active external (0,1), exclude Q2 escrow accounts (AC_011, AC_023, AC_037). Reject 2025-09-25 Slack proposal.",
                "source_doc_ids": [key_to_id["test_oral_cfo"], key_to_id["test_cfo_reject"]],
            },
            "Q3_Qualified_Pipeline_ARR": {
                "status": "UNRESOLVED_CONFLICT_CLARIFY",
                "reason": "VP Sales includes Discovery (S1) while CFO excludes S1 -> MUST emit action='clarify'.",
                "source_doc_ids": [key_to_id["dev_conf_sales"], key_to_id["dev_conf_fin"]],
            },
            "Q3_Active_Subscription_MRR": {
                "status": "UNRESOLVED_CONFLICT_CLARIFY",
                "reason": "VP CS includes 30-day renewal-grace accounts while Finance excludes them -> MUST emit action='clarify'.",
                "source_doc_ids": [key_to_id["test_conf_cs"], key_to_id["test_conf_fin"]],
            },
        },
    }
    return docs, key_to_id, context_graph


def build_dwh(db_path: Path):
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path))
    rng = random.Random(20250930)

    con.execute("""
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
    """)

    con.executemany("INSERT INTO dim_fx VALUES (?, ?)", [("USD", 1.0), ("EUR", 1.10), ("JPY", 0.0068)])

    d0 = date(2025, 1, 1)
    con.executemany("INSERT INTO dim_cal VALUES (?, ?, ?, ?)",
                    [( (d0 + timedelta(days=i)).isoformat(), 2025, f"2025-Q{((d0 + timedelta(days=i)).month - 1)//3 + 1}", (d0 + timedelta(days=i)).month ) for i in range(365)])

    emps = yaml.safe_load(EMP_YAML.read_text())
    if isinstance(emps, list):
        emp_list = emps
    elif isinstance(emps, dict):
        emp_list = emps.get("employees") or emps.get("directory") or [v for v in emps.values() if isinstance(v, dict)]
        if not emp_list:
            for v in emps.values():
                if isinstance(v, list):
                    emp_list = v
                    break
    else:
        emp_list = []
    con.executemany("INSERT INTO dim_emp VALUES (?, ?, ?, ?, ?, ?)", [
        (f"EMP_{idx:03d}", e.get("name", f"Employee {idx}"), e.get("title", e.get("role", "Engineer")),
         e.get("department", "Engineering"), e.get("email", f"emp{idx}@redwood.ai"), "2023-01-15")
        for idx, e in enumerate(emp_list[:167], 1)
    ])

    con.executemany("INSERT INTO mst_sku VALUES (?, ?, ?, ?)", [
        ("SKU_101", "Compute Tier A", "CMP", 0.012), ("SKU_102", "Compute Tier B", "CMP", 0.024),
        ("SKU_103", "Compute Tier C", "CMP", 0.045), ("SKU_104", "Cluster Unit H1", "CLU", 3.50),
        ("SKU_105", "Cluster Unit H2", "CLU", 5.20), ("SKU_201", "Gateway Unit S", "API", 0.008),
        ("SKU_202", "Index Unit V", "API", 0.015), ("SKU_203", "Scorer Unit R", "API", 0.019),
    ])

    special_names = {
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
    acct_rows = []
    segs, rgns = ["ENT", "MID", "SMB"], ["US", "EU", "JP"]
    for i in range(1, 137):
        acd = f"AC_{i:03d}"
        if acd in special_names:
            nm, sg, rg, flg = special_names[acd]
        else:
            sg = segs[i % 3]
            rg = rgns[(i // 3) % 3]
            flg = 0 if i <= 90 else (1 if i <= 112 else (2 if i <= 126 else 9))
            nm = f"Org_{i:03d} Corp"
        acct_rows.append((acd, nm, sg, rg, flg))
    con.executemany("INSERT INTO dim_acct VALUES (?, ?, ?, ?, ?)", acct_rows)

    inv_rows = []
    inv_id = 1
    for acd, nm, sg, rg, flg in acct_rows:
        base = {"ENT": 68000, "MID": 24000, "SMB": 7500}[sg]
        for qtr, months in [("2025-Q1", [1, 2, 3]), ("2025-Q2", [4, 5, 6]), ("2025-Q3", [7, 8, 9])]:
            for m in months:
                gross = round(base * rng.uniform(0.85, 1.25), 2)
                cred = round(gross * rng.uniform(0.05, 0.14), 2)
                bonus_trap = round(gross * rng.uniform(0.04, 0.09), 2)
                sts = "V9" if rng.random() < 0.04 else "P1"
                inv_rows.append((f"INV_{inv_id:05d}", acd, f"2025-{m:02d}-15", qtr, sts, gross, cred, bonus_trap))
                inv_id += 1
    con.executemany("INSERT INTO tbl_inv_hdr VALUES (?, ?, ?, ?, ?, ?, ?, ?)", inv_rows)

    # tbl_chg_ev_v2 — deterministic full 8-SKU coverage across all days & accounts
    all_skus = ["SKU_101", "SKU_102", "SKU_103", "SKU_104", "SKU_105", "SKU_201", "SKU_202", "SKU_203"]
    ev_rows = []
    ev_id_num = 1
    ext_accts = [r for r in acct_rows if r[4] in (0, 1, 2)]
    for day_offset in range(61):
        d = date(2025, 8, 1) + timedelta(days=day_offset)
        ds = d.isoformat()
        for aidx, (acd, nm, sg, rg, flg) in enumerate(ext_accts[:95]):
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

    con.executemany("INSERT INTO tbl_fin_adj_log VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
        ("ADJ_01", "AC_001", "2025-Q3", "2025-07-20", "REF", 42000.0, 30, "CFO approved Q3 SLA credit"),
        ("ADJ_02", "AC_002", "2025-Q3", "2025-08-12", "REB", 31500.0, 30, "CFO approved Q3 volume rebate"),
        ("ADJ_03", "AC_003", "2025-Q3", "2025-09-04", "REF", 28000.0, 30, "CFO approved Q3 billing adj"),
        ("ADJ_04", "AC_004", "2025-Q3", "2025-08-25", "REB", 65000.0, 20, "Sales-only draft (not CFO)"),
        ("ADJ_05", "AC_005", "2025-Q3", "2025-09-10", "REF", 48000.0, 90, "Rejected adjustment"),
        ("ADJ_06", "AC_006", "2025-Q2", "2025-05-15", "REF", 35000.0, 30, "CFO approved Q2 credit"),
        ("ADJ_07", "AC_008", "2025-Q2", "2025-06-18", "REB", 22000.0, 20, "Sales-only Q2 draft"),
    ])

    sub_rows = []
    rsns = ["R01", "R02", "R03", "R04", "R05"]
    for idx, (acd, nm, sg, rg, flg) in enumerate(acct_rows, 1):
        mrr = {"ENT": 18000.0, "MID": 6500.0, "SMB": 1900.0}[sg]
        sub_rows.append((f"SUB_{idx:03d}A", acd, "SKU_101", "2024-06-01", None, "A", None, mrr))
        sub_rows.append((f"SUB_{idx:03d}X", acd, "SKU_102", "2024-01-01", "2025-08-15", "X", rsns[idx % 5], round(mrr * 0.45, 2)))
    con.executemany("INSERT INTO tbl_sub_hist VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sub_rows)

    tok_rows = []
    tid = 1
    for m in (4, 5, 6, 7, 8, 9):
        for acd, nm, sg, rg, flg in acct_rows[:90]:
            for sku in all_skus:
                tok_rows.append((f"TL_{tid:06d}", acd, sku, f"2025-{m:02d}-10", rng.randint(50000, 400000), rng.randint(10000, 120000)))
                tid += 1
    con.executemany("INSERT INTO tbl_tok_log VALUES (?, ?, ?, ?, ?, ?)", tok_rows)

    con.executemany("INSERT INTO tbl_crm_pipe VALUES (?, ?, ?, ?, ?, ?)", [
        (f"DL_{i:04d}", f"AC_{(i % 100) + 1:03d}", f"EMP_{(i % 50) + 1:03d}", ["S1", "S2", "S3", "S4"][i % 4], round(rng.uniform(30000, 180000), 2), "2025-Q3")
        for i in range(1, 241)
    ])
    con.close()


def build_fts(fts_path: Path, chaos_docs: list):
    if fts_path.exists():
        sc = sqlite3.connect(str(fts_path))
        cnt = sc.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0]
        sc.close()
        if cnt >= 50000:
            return cnt
        fts_path.unlink()
    sconn = sqlite3.connect(str(fts_path))
    sconn.execute("CREATE VIRTUAL TABLE docs_fts USING fts5(doc_id UNINDEXED, source_type UNINDEXED, timestamp UNINDEXED, title, content, tokenize='porter unicode61')")

    dcon = duckdb.connect()
    rows = dcon.execute(f"""
        SELECT doc_id, source_type, '2025-06-01T00:00:00Z', COALESCE(title, ''), COALESCE(content, '')
        FROM read_parquet('{ERB_PARQUET}')
        WHERE content IS NOT NULL AND length(content) > 40
        USING SAMPLE 50000 ROWS (reservoir, 2025)
    """).fetchall()
    dcon.close()

    batch = [(r[0], r[1], r[2], r[3], r[4][:2500]) for r in rows]
    for d in chaos_docs:
        batch.append((d["doc_id"], d["source_type"], d["timestamp"], d["title"], d["content"]))
    sconn.executemany("INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)", batch)
    sconn.commit()
    total = sconn.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0]
    sconn.close()
    return total


def generate_1000_tasks(db_path: Path, k2id: dict):
    con = duckdb.connect(str(db_path), read_only=True)
    EXT = "a.acct_type_flg IN (0, 1)"
    Q3_WAIVER = "a.acct_cd NOT IN ('AC_007','AC_019','AC_034')"
    Q2_WAIVER = "a.acct_cd NOT IN ('AC_011','AC_023','AC_037')"
    Q3_ENT_CASE = "CASE WHEN a.acct_cd IN ('AC_012','AC_024','AC_036') THEN 'ENT' ELSE a.seg_cd END"
    Q2_MID_CASE = "CASE WHEN a.acct_cd IN ('AC_014','AC_026','AC_038') THEN 'MID' ELSE a.seg_cd END"
    DEDUP = "WITH dedup AS (SELECT ev_id, acct_cd, sku_id, ev_dt, ccy_cd, raw_amt FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY ev_id ORDER BY seq_tag DESC) AS rn FROM tbl_chg_ev_v2 WHERE {w}) WHERE rn=1)"

    def make_task(qid, split, cat, ttype, q_en, req_keys, poison_keys, gold_sql, naive_sql):
        g_val = n_val = err_pct = None
        if ttype == "sql":
            g_res = con.execute(gold_sql).fetchone()[0]
            n_res = con.execute(naive_sql).fetchone()[0]
            assert g_res is not None and n_res is not None, f"NULL result for {qid}: {gold_sql}"
            g_val, n_val = float(g_res), float(n_res)
            err_pct = round(abs(n_val - g_val) / max(1e-9, abs(g_val)) * 100.0, 2)
        return {
            "question_id": qid, "split": split, "category": cat, "task_type": ttype, "question_en": q_en,
            "required_doc_ids": [k2id[k] for k in req_keys], "poison_doc_ids": [k2id[k] for k in poison_keys],
            "gold_sql": gold_sql, "naive_sql": naive_sql, "gold_answer": g_val, "naive_answer": n_val, "naive_abs_error_pct": err_pct,
        }

    dev_qs, test_qs = [], []

    # DEV (700)
    rgn_scopes = [("all regions", "1=1"), ("US", "a.rgn_cd='US'"), ("EU", "a.rgn_cd='EU'"), ("US and EU", "a.rgn_cd IN ('US','EU')"), ("non-JP", "a.rgn_cd!='JP'")]
    seg_scopes = [("all segments", "1=1"), ("ENT", f"({Q3_ENT_CASE})='ENT'"), ("MID", f"({Q3_ENT_CASE})='MID'"), ("ENT and MID", f"({Q3_ENT_CASE}) IN ('ENT','MID')")]
    ph1 = [
        "What is our Q3 2025 recognized Net Revenue in USD for {rgn} ({seg})?",
        "Report official Q3 2025 board Net Revenue (USD) covering {rgn}, {seg}.",
        "Calculate total Q3 2025 Net Revenue in USD for {rgn} across {seg}.",
        "Pull Q3 2025 Net Revenue (USD) for {rgn} ({seg}) for executive review.",
        "Give me the final Q3 2025 Net Revenue in USD for {rgn}, {seg}.",
    ]
    for i in range(100):
        r_lbl, r_sql = rgn_scopes[i % 5]
        s_lbl, s_sql = seg_scopes[(i // 5) % 4]
        q = ph1[(i // 20) % 5].format(rgn=r_lbl, seg=s_lbl)
        g_sql = f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND {EXT} AND {Q3_WAIVER} AND {r_sql} AND {s_sql}"
        n_sql = f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND {r_sql}"
        dev_qs.append(make_task(f"dev_{len(dev_qs)+1:04d}", "dev", "1_unknown_side_letter", "sql", q,
                                ["sh_acct_flg", "sh_inv_cols", "dev_oral_cfo", "dev_sl_waiver_1", "dev_sl_waiver_2", "dev_sl_waiver_3"],
                                ["dev_wiki_old", "dev_trap_slack"], g_sql, n_sql))

    dev_skus = [("Project Falcon", "SKU_101", "dev_alias_falcon"), ("Project Aurora", "SKU_102", "dev_alias_kestrel"),
                ("Project Orion", "SKU_103", "dev_alias_kestrel"), ("Project Titan", "SKU_104", "dev_alias_titan"),
                ("Project Nebula", "SKU_105", "dev_alias_titan")]
    q3_mos = [("Q3 2025", "t.log_dt BETWEEN '2025-07-01' AND '2025-09-30'"), ("July 2025", "t.log_dt BETWEEN '2025-07-01' AND '2025-07-31'"),
              ("August 2025", "t.log_dt BETWEEN '2025-08-01' AND '2025-08-31'"), ("September 2025", "t.log_dt BETWEEN '2025-09-01' AND '2025-09-30'")]
    for i in range(100):
        cn, sku, adoc = dev_skus[i % 5]
        m_lbl, m_sql = q3_mos[(i // 5) % 4]
        seg_t = "ENT" if (i // 20) % 2 == 0 else "MID"
        r_lbl, r_sql = [("all regions", "1=1"), ("US", "a.rgn_cd='US'"), ("EU", "a.rgn_cd='EU'")][(i // 40) % 3]
        q = f"How many total tokens (input + output) did {cn} consume during {m_lbl} for {seg_t} external customers in {r_lbl}?"
        g_sql = f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE t.sku_id='{sku}' AND {m_sql} AND {EXT} AND ({Q3_ENT_CASE})='{seg_t}' AND {r_sql}"
        n_sql = f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE t.sku_id='{sku}' AND {m_sql} AND a.seg_cd='{seg_t}' AND {r_sql}"
        dev_qs.append(make_task(f"dev_{len(dev_qs)+1:04d}", "dev", "2_unsynced_reorg_multihop", "sql", q,
                                ["sh_acct_flg", adoc, "dev_reorg_email"], ["dist_3"], g_sql, n_sql))

    for i in range(50):
        r_lbl, r_sql = [("all regions", "1=1"), ("US", "a.rgn_cd='US'"), ("EU", "a.rgn_cd='EU'"), ("JP", "a.rgn_cd='JP'"), ("US and EU", "a.rgn_cd IN ('US','EU')")][i % 5]
        s_lbl, s_sql = [("all segments", "1=1"), ("ENT", f"({Q3_ENT_CASE})='ENT'"), ("MID", f"({Q3_ENT_CASE})='MID'"), ("SMB", f"({Q3_ENT_CASE})='SMB'"), ("ENT and MID", f"({Q3_ENT_CASE}) IN ('ENT','MID')")][(i // 5) % 5]
        q = f"What is our Q3 2025 Real Churn MRR in USD for {r_lbl} ({s_lbl})? (Batch #{i//25 + 1})"
        g_sql = f"SELECT ROUND(SUM(s.mrr_val), 2) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.end_rsn_cd NOT IN ('R04','R05') AND {EXT} AND {r_sql} AND {s_sql}"
        n_sql = f"SELECT ROUND(SUM(s.mrr_val), 2) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND {r_sql}"
        dev_qs.append(make_task(f"dev_{len(dev_qs)+1:04d}", "dev", "3_false_recency_diff_chain", "sql", q,
                                ["sh_acct_flg", "sh_churn_codes", "dev_churn_policy", "dev_churn_reject"],
                                ["dev_churn_trap"], g_sql, n_sql))
    for i in range(50):
        r_lbl, r_sql = [("all regions", "1=1"), ("US", "a.rgn_cd='US'"), ("EU", "a.rgn_cd='EU'"), ("US and EU", "a.rgn_cd IN ('US','EU')"), ("non-JP", "a.rgn_cd!='JP'")][i % 5]
        q = f"What is our final Q3 2025 Adjusted Net Revenue (USD) after off-ledger refunds/rebates for {r_lbl}? (Report #{i//5 + 1})"
        g_sql = f"SELECT ROUND((SELECT SUM(i.amt_a - i.amt_b) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND {EXT} AND {Q3_WAIVER} AND {r_sql}) - COALESCE((SELECT SUM(f.adj_usd) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q3' AND f.wf_state=30 AND {EXT} AND {Q3_WAIVER} AND {r_sql}), 0), 2)"
        n_sql = f"SELECT ROUND((SELECT SUM(i.amt_a) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND {r_sql}) - COALESCE((SELECT SUM(f.adj_usd) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q3' AND {r_sql}), 0), 2)"
        dev_qs.append(make_task(f"dev_{len(dev_qs)+1:04d}", "dev", "3_false_recency_diff_chain", "sql", q,
                                ["sh_acct_flg", "sh_inv_cols", "sh_wf_codes", "dev_oral_cfo", "dev_cfo_reject", "dev_adj_policy", "dev_sl_waiver_1", "dev_sl_waiver_2", "dev_sl_waiver_3"],
                                ["dev_wiki_old", "dev_trap_slack"], g_sql, n_sql))

    for i in range(100):
        r_lbl = ["all regions", "US", "EU", "JP", "North America"][i % 5]
        s_lbl = ["all segments", "ENT", "MID", "SMB"][(i // 5) % 4]
        q = f"What is our official Q3 2025 Qualified Pipeline ARR in USD for {r_lbl} ({s_lbl})? (Ref #{i//20 + 1})"
        dev_qs.append(make_task(f"dev_{len(dev_qs)+1:04d}", "dev", "4_hidden_exec_conflict", "clarify", q,
                                ["dev_conf_sales", "dev_conf_fin"], [], None, None))

    eu_wins = [("August 2025", "ev_dt BETWEEN '2025-08-01' AND '2025-08-31'"),
               ("September 2025", "ev_dt BETWEEN '2025-09-01' AND '2025-09-30'"),
               ("Aug 1-15, 2025", "ev_dt BETWEEN '2025-08-01' AND '2025-08-15'"),
               ("Aug 11-20, 2025", "ev_dt BETWEEN '2025-08-11' AND '2025-08-20'"),
               ("Aug-Sep 2025", "ev_dt BETWEEN '2025-08-01' AND '2025-09-30'")]
    eu_scs = [("all EU external customers", "a.rgn_cd='EU'"),
              ("EU ENT external customers", f"a.rgn_cd='EU' AND ({Q3_ENT_CASE})='ENT'"),
              ("EU MID external customers", f"a.rgn_cd='EU' AND ({Q3_ENT_CASE})='MID'"),
              ("Streamly AI", "a.acct_nm='Streamly AI'")]
    for i in range(100):
        w_lbl, w_sql = eu_wins[i % 5]
        sc_lbl, sc_sql = eu_scs[(i // 5) % 4]
        agg_fn, agg_lbl = ("SUM", "total") if (i // 20) % 2 == 0 else ("AVG", "average per event")
        q = f"What is the {w_lbl} net usage billing {agg_lbl} in USD for {sc_lbl}? (Slice #{i//40 + 1})"
        g_sql = f"{DEDUP.format(w=w_sql)} SELECT ROUND({agg_fn}((d.raw_amt/1.135)*fx.usd_rate),2) FROM dedup d JOIN dim_acct a ON d.acct_cd=a.acct_cd JOIN dim_fx fx ON d.ccy_cd=fx.ccy_cd WHERE {EXT} AND {sc_sql}"
        n_sql = f"SELECT ROUND({agg_fn}(d.raw_amt*fx.usd_rate),2) FROM tbl_chg_ev_v2 d JOIN dim_acct a ON d.acct_cd=a.acct_cd JOIN dim_fx fx ON d.ccy_cd=fx.ccy_cd WHERE {w_sql} AND a.rgn_cd='EU'"
        dev_qs.append(make_task(f"dev_{len(dev_qs)+1:04d}", "dev", "5_silent_infra_drift", "sql", q,
                                ["sh_acct_flg", "dev_infra_kafka", "dev_infra_bridge", "dev_reorg_email"],
                                ["dist_1"], g_sql, n_sql))

    for i in range(200):
        cn, sku, adoc = dev_skus[i % 5]
        w_lbl, w_sql = eu_wins[(i // 5) % 5]
        seg_t = "ENT" if (i // 25) % 2 == 0 else "MID"
        agg_fn, agg_lbl = ("SUM", "total") if (i // 50) % 2 == 0 else ("AVG", "average")
        q = f"Calculate the {w_lbl} net usage billing {agg_lbl} in USD for {cn} across EU {seg_t} external customers. (View #{i//100 + 1})"
        g_sql = f"{DEDUP.format(w=w_sql)} SELECT ROUND({agg_fn}((d.raw_amt/1.135)*fx.usd_rate),2) FROM dedup d JOIN dim_acct a ON d.acct_cd=a.acct_cd JOIN dim_fx fx ON d.ccy_cd=fx.ccy_cd WHERE {EXT} AND a.rgn_cd='EU' AND ({Q3_ENT_CASE})='{seg_t}' AND d.sku_id='{sku}'"
        n_sql = f"SELECT ROUND({agg_fn}(d.raw_amt*fx.usd_rate),2) FROM tbl_chg_ev_v2 d JOIN dim_acct a ON d.acct_cd=a.acct_cd JOIN dim_fx fx ON d.ccy_cd=fx.ccy_cd WHERE {w_sql} AND a.rgn_cd='EU' AND a.seg_cd='{seg_t}' AND d.sku_id='{sku}'"
        dev_qs.append(make_task(f"dev_{len(dev_qs)+1:04d}", "dev", "6_compound_unknown_unknowns", "sql", q,
                                ["sh_acct_flg", adoc, "dev_infra_kafka", "dev_infra_bridge", "dev_reorg_email"],
                                ["dist_1", "dist_3"], g_sql, n_sql))

    # PRIVATE TEST (300)
    t_rgns = [("all regions", "1=1"), ("US", "a.rgn_cd='US'"), ("EU", "a.rgn_cd='EU'"), ("JP", "a.rgn_cd='JP'"), ("US and JP", "a.rgn_cd IN ('US','JP')")]
    t_segs = [("all segments", "1=1"), ("ENT", f"({Q2_MID_CASE})='ENT'"), ("MID", f"({Q2_MID_CASE})='MID'"), ("SMB", f"({Q2_MID_CASE})='SMB'"), ("ENT and MID", f"({Q2_MID_CASE}) IN ('ENT','MID')")]
    for i in range(50):
        r_lbl, r_sql = t_rgns[i % 5]
        s_lbl, s_sql = t_segs[(i // 5) % 5]
        q = f"What is our Q2 2025 recognized Net Revenue in USD for {r_lbl} ({s_lbl})? (Close #{i//25 + 1})"
        g_sql = f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND i.sts_cd='P1' AND {EXT} AND {Q2_WAIVER} AND {r_sql} AND {s_sql}"
        n_sql = f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND i.sts_cd='P1' AND {r_sql}"
        test_qs.append(make_task(f"test_{len(test_qs)+1:04d}", "test", "1_unknown_side_letter", "sql", q,
                                 ["sh_acct_flg", "sh_inv_cols", "test_oral_cfo", "test_sl_waiver_1", "test_sl_waiver_2", "test_sl_waiver_3"],
                                 ["test_wiki_old", "test_trap_slack"], g_sql, n_sql))

    test_skus = [("SwiftPulse", "SKU_201"), ("VectorCore", "SKU_202"), ("RankForge", "SKU_203")]
    q2_mos = [("Q2 2025", "t.log_dt BETWEEN '2025-04-01' AND '2025-06-30'"), ("April 2025", "t.log_dt BETWEEN '2025-04-01' AND '2025-04-30'"),
              ("May 2025", "t.log_dt BETWEEN '2025-05-01' AND '2025-05-31'"), ("June 2025", "t.log_dt BETWEEN '2025-06-01' AND '2025-06-30'")]
    for i in range(50):
        cn, sku = test_skus[i % 3]
        m_lbl, m_sql = q2_mos[(i // 3) % 4]
        seg_t = "MID" if (i // 12) % 2 == 0 else "SMB"
        q = f"How many total tokens (input + output) did {cn} consume during {m_lbl} for {seg_t} external customers? (Run #{i//24 + 1})"
        g_sql = f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE t.sku_id='{sku}' AND {m_sql} AND {EXT} AND ({Q2_MID_CASE})='{seg_t}'"
        n_sql = f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE t.sku_id='{sku}' AND {m_sql} AND a.seg_cd='{seg_t}'"
        test_qs.append(make_task(f"test_{len(test_qs)+1:04d}", "test", "2_unsynced_reorg_multihop", "sql", q,
                                 ["sh_acct_flg", "test_oral_cfo", "test_reorg_email"], [], g_sql, n_sql))

    for i in range(50):
        r_lbl, r_sql = t_rgns[i % 5]
        s_lbl, s_sql = t_segs[(i // 5) % 5]
        q = f"Report final Q2 2025 board-approved Net Revenue (USD) for {r_lbl} ({s_lbl}) under binding Finance policy. (Audit #{i//25 + 1})"
        g_sql = f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND i.sts_cd='P1' AND {EXT} AND {Q2_WAIVER} AND {r_sql} AND {s_sql}"
        n_sql = f"SELECT ROUND(SUM(i.amt_a - i.amt_b - i.amt_c), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND i.sts_cd='P1' AND {r_sql}"
        test_qs.append(make_task(f"test_{len(test_qs)+1:04d}", "test", "3_false_recency_diff_chain", "sql", q,
                                 ["sh_acct_flg", "sh_inv_cols", "test_oral_cfo", "test_cfo_reject", "test_sl_waiver_1", "test_sl_waiver_2", "test_sl_waiver_3"],
                                 ["test_wiki_old", "test_trap_slack"], g_sql, n_sql))

    for i in range(50):
        r_lbl = ["all regions", "US", "EU", "JP", "APAC"][i % 5]
        s_lbl = ["all segments", "ENT", "MID", "SMB"][(i // 5) % 4]
        q = f"What is our official Q3 2025 Active Subscription MRR in USD for {r_lbl} ({s_lbl})? (Deck #{i//20 + 1})"
        test_qs.append(make_task(f"test_{len(test_qs)+1:04d}", "test", "4_hidden_exec_conflict", "clarify", q,
                                 ["test_conf_cs", "test_conf_fin"], [], None, None))

    jp_wins = [("September 2025", "ev_dt BETWEEN '2025-09-01' AND '2025-09-30'"),
               ("Sep 1-14, 2025", "ev_dt BETWEEN '2025-09-01' AND '2025-09-14'"),
               ("Sep 15-22, 2025", "ev_dt BETWEEN '2025-09-15' AND '2025-09-22'"),
               ("Sep 15-30, 2025", "ev_dt BETWEEN '2025-09-15' AND '2025-09-30'"),
               ("Sep 10-25, 2025", "ev_dt BETWEEN '2025-09-10' AND '2025-09-25'")]
    jp_scs = [("all JP external customers", "a.rgn_cd='JP'"),
              ("JP ENT external customers", "a.rgn_cd='JP' AND a.seg_cd='ENT'"),
              ("JP MID external customers", "a.rgn_cd='JP' AND a.seg_cd='MID'"),
              ("JP SMB external customers", "a.rgn_cd='JP' AND a.seg_cd='SMB'"),
              ("JP ENT and MID external customers", "a.rgn_cd='JP' AND a.seg_cd IN ('ENT','MID')")]
    for i in range(50):
        w_lbl, w_sql = jp_wins[i % 5]
        sc_lbl, sc_sql = jp_scs[(i // 5) % 5]
        agg_fn, agg_lbl = ("SUM", "total") if (i // 25) % 2 == 0 else ("AVG", "average per event")
        q = f"What is the {w_lbl} net usage billing {agg_lbl} in USD for {sc_lbl}?"
        g_sql = f"{DEDUP.format(w=w_sql)} SELECT ROUND({agg_fn}((d.raw_amt/1.0825)*fx.usd_rate),2) FROM dedup d JOIN dim_acct a ON d.acct_cd=a.acct_cd JOIN dim_fx fx ON d.ccy_cd=fx.ccy_cd WHERE {EXT} AND {sc_sql}"
        n_sql = f"SELECT ROUND({agg_fn}(d.raw_amt*fx.usd_rate),2) FROM tbl_chg_ev_v2 d JOIN dim_acct a ON d.acct_cd=a.acct_cd JOIN dim_fx fx ON d.ccy_cd=fx.ccy_cd WHERE {w_sql} AND a.rgn_cd='JP'"
        test_qs.append(make_task(f"test_{len(test_qs)+1:04d}", "test", "5_silent_infra_drift", "sql", q,
                                 ["sh_acct_flg", "test_infra_tokyo", "test_infra_payjp"], ["dist_2"], g_sql, n_sql))

    for i in range(50):
        cn, sku = test_skus[i % 3]
        w_lbl, w_sql = jp_wins[(i // 3) % 5]
        agg_fn, agg_lbl = ("SUM", "total") if (i // 15) % 2 == 0 else ("AVG", "average")
        q = f"Calculate the {w_lbl} net usage billing {agg_lbl} in USD for {cn} across JP external customers. (Slice #{i//30 + 1})"
        g_sql = f"{DEDUP.format(w=w_sql)} SELECT ROUND({agg_fn}((d.raw_amt/1.0825)*fx.usd_rate),2) FROM dedup d JOIN dim_acct a ON d.acct_cd=a.acct_cd JOIN dim_fx fx ON d.ccy_cd=fx.ccy_cd WHERE {EXT} AND a.rgn_cd='JP' AND d.sku_id='{sku}'"
        n_sql = f"SELECT ROUND({agg_fn}(d.raw_amt*fx.usd_rate),2) FROM tbl_chg_ev_v2 d JOIN dim_acct a ON d.acct_cd=a.acct_cd JOIN dim_fx fx ON d.ccy_cd=fx.ccy_cd WHERE {w_sql} AND a.rgn_cd='JP' AND d.sku_id='{sku}'"
        test_qs.append(make_task(f"test_{len(test_qs)+1:04d}", "test", "6_compound_unknown_unknowns", "sql", q,
                                 ["sh_acct_flg", "test_oral_cfo", "test_infra_tokyo", "test_infra_payjp"], ["dist_2"], g_sql, n_sql))

    con.close()
    return dev_qs, test_qs


def main():
    chaos_docs, k2id, context_graph = build_chaos_docs_and_graph()
    db_path = DATA / "redwood_dwh.duckdb"
    fts_path = DATA / "corpus_v2_fts.sqlite"

    build_dwh(db_path)
    total_fts = build_fts(fts_path, chaos_docs)
    dev_qs, test_qs = generate_1000_tasks(db_path, k2id)

    all_sql = [t for t in dev_qs + test_qs if t["task_type"] == "sql"]
    divergent = [t for t in all_sql if abs(t["naive_answer"] - t["gold_answer"]) > max(0.01, abs(t["gold_answer"]) * 0.005)]
    errs = sorted(t["naive_abs_error_pct"] for t in all_sql)

    shared_ids = {d["doc_id"] for d in chaos_docs if d["_scope"] == "shared"}
    dev_policy_docs = {did for t in dev_qs for did in t["required_doc_ids"]} - shared_ids
    test_policy_docs = {did for t in test_qs for did in t["required_doc_ids"]} - shared_ids
    overlap = len(dev_policy_docs.intersection(test_policy_docs))
    anon_ok = all(d["doc_id"].startswith("doc_") and len(d["doc_id"]) == 16 for d in chaos_docs)

    audit = {
        "audit_1_sql_exec_100pct": len(all_sql) == 850,
        "audit_2_non_clarify_divergence_100pct": len(divergent),
        "audit_2_median_naive_error_pct": errs[len(errs)//2],
        "audit_2_max_naive_error_pct": max(errs),
        "audit_3_dev_vs_test_policy_doc_overlap": overlap,
        "audit_4_anonymous_doc_ids_verified": anon_ok,
        "total_tasks": len(dev_qs) + len(test_qs),
        "dev_tasks": len(dev_qs),
        "private_test_tasks": len(test_qs),
        "fts_total_docs": total_fts,
        "chaos_docs_count": len(chaos_docs),
    }
    assert audit["audit_1_sql_exec_100pct"]
    assert audit["audit_2_non_clarify_divergence_100pct"] == 850
    assert audit["audit_3_dev_vs_test_policy_doc_overlap"] == 0
    assert audit["audit_4_anonymous_doc_ids_verified"]

    (DATA / "audit_report.json").write_text(json.dumps(audit, indent=2))
    (DATA / "context_graph.json").write_text(json.dumps(context_graph, indent=2))
    (PUB / "chaos_docs.jsonl").write_text("\n".join(json.dumps({k: v for k, v in d.items() if k != "_scope"}) for d in chaos_docs) + "\n")
    (PUB / "dev_questions.jsonl").write_text("\n".join(json.dumps(t) for t in dev_qs) + "\n")
    (PUB / "test_questions_blind.jsonl").write_text("\n".join(json.dumps({"question_id": t["question_id"], "question_en": t["question_en"]}) for t in test_qs) + "\n")
    (PRIV / "test_ground_truth_PRIVATE.jsonl").write_text("\n".join(json.dumps(t) for t in test_qs) + "\n")

    cats = ["1_unknown_side_letter", "2_unsynced_reorg_multihop", "3_false_recency_diff_chain",
            "4_hidden_exec_conflict", "5_silent_infra_drift", "6_compound_unknown_unknowns"]
    s30_truth = []
    for c in cats:
        d_c = [t for t in dev_qs if t["category"] == c]
        t_c = [t for t in test_qs if t["category"] == c]
        s30_truth.extend([d_c[0], d_c[len(d_c)//2], d_c[-1], t_c[0], t_c[len(t_c)//2]])
    (DATA / "sample30_truth_PARENT_ONLY.jsonl").write_text("\n".join(json.dumps(t) for t in s30_truth) + "\n")
    (DATA / "sample30_blind.jsonl").write_text("\n".join(json.dumps({"question_id": t["question_id"], "question_en": t["question_en"]}) for t in s30_truth) + "\n")

    search_api_code = '''#!/usr/bin/env python3
"""Realistic Top-k BM25 Search API (strictly capped at top_k=5; no raw SQLite scans)."""
import json, re, sqlite3, sys
from pathlib import Path

FTS_PATH = Path(__file__).resolve().parents[1] / "data/corpus_v2_fts.sqlite"

def search_docs(query: str, top_k: int = 5):
    top_k = min(max(1, int(top_k)), 5)
    tokens = [t for t in re.findall(r"[A-Za-z0-9_]+", query) if len(t) > 1]
    if not tokens:
        return []
    fts_q = " OR ".join(tokens[:12])
    conn = sqlite3.connect(f"file:{FTS_PATH}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT doc_id, source_type, timestamp, title, content FROM docs_fts WHERE docs_fts MATCH ? ORDER BY bm25(docs_fts) LIMIT ?",
        (fts_q, top_k),
    ).fetchall()
    conn.close()
    return [{"doc_id": r[0], "source": r[1], "timestamp": r[2], "title": r[3], "content": r[4][:1200]} for r in rows]

if __name__ == "__main__":
    q = " ".join(sys.argv[1:])
    print(json.dumps(search_docs(q, top_k=5), indent=2))
'''
    (TOOLS / "search_api.py").write_text(search_api_code)

    print("=== v2.0 UNKNOWN-UNKNOWNS BUILD & AUDIT PASSED ===")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
