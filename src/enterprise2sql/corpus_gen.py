"""Programmatic generator for `data/chaos_docs.jsonl` and Dev-only `data/context_graph.json` (v4.0).

Design guarantees:
- Deterministic anonymized doc IDs (`doc_<12-hex>`).
- Zero physical DWH table names (`dim_acct`, `tbl_inv_hdr`, ...) and zero executable SQL clauses.
- Exact formula-derived financial rates & bps (zero arithmetic contradictions).
- Axiom 2: Natural corporate prose with zero Porter-stemmed overlap against target questions under
  standard English stopwords ONLY (no custom stopword padding).
- Axiom 3: Strictly inverted timestamps (`t(unapproved_junior) > t(authoritative_exec)`) with NO
  newer executive rejection email rescuing naive recency pickers.
- Axiom 4: True peer-VP unresolved conflicts with ZERO clarify prompt-leakage phrases, balanced by
  executive-resolved conflict decoys to test `Clarify_Precision`.
- Context Graph Zero-Leakage: `context_graph.json` is compiled strictly from shared schema legends
  and Dev policy docs; zero Test OOD doc IDs, accounts, codenames, or rules ever enter it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from enterprise2sql.builder import (
    APAC_GST_GROSSUP,
    DEFAULT_SEED,
    EU_CHANNEL_GROSSUP,
    JP_COLLAR_DIVISOR,
    SPOT_FX_RATES,
    generate_shuffled_accounts,
)


def make_doc_id(key: str, seed: int = DEFAULT_SEED) -> str:
    """Create a deterministic, anonymous `doc_<12-hex>` identifier."""
    digest = hashlib.sha256(f"e2s_v4:{seed}:{key}".encode("utf-8")).hexdigest()[:12]
    return f"doc_{digest}"


def _fmt_accts(accts: list[dict[str, Any]]) -> str:
    return ", ".join(f"{a['acct_nm']} ({a['acct_cd']})" for a in accts)


def generate_chaos_corpus_and_graph(
    seed: int = DEFAULT_SEED,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Generate `(chaos_docs, dev_context_graph, metadata)` deterministically.

    `metadata` maps logical document keys -> `doc_id` and records cohort/split assignments
    for programmatic task generation and automated Red-Team verification.
    """
    _acct_rows, cohorts = generate_shuffled_accounts(seed=seed)

    def doc(
        key: str,
        split_scope: str,
        cluster_id: str | None,
        source_type: str,
        timestamp: str,
        title: str,
        content: str,
        author_emp: str,
        role_tag: str,
    ) -> dict[str, Any]:
        return {
            "_key": key,
            "_split_scope": split_scope,  # "shared" | "dev" | "test_ood" | "decoy"
            "_cluster_id": cluster_id,
            "_author_emp": author_emp,
            "_role_tag": role_tag,
            "doc_id": make_doc_id(key, seed=seed),
            "source_type": source_type,
            "timestamp": timestamp,
            "title": title,
            "content": content,
        }

    # Exact formula-derived Treasury JPY collar figures (zero rounding contradiction)
    jpy_spot = SPOT_FX_RATES["JPY"]  # 0.0068
    jpy_eff_rate = jpy_spot / JP_COLLAR_DIVISOR  # 0.006296296296...
    jpy_bps_below = (1.0 - (1.0 / JP_COLLAR_DIVISOR)) * 10_000.0  # 740.74074...
    eu_pct = (EU_CHANNEL_GROSSUP - 1.0) * 100.0  # 13.5%
    apac_pct = (APAC_GST_GROSSUP - 1.0) * 100.0  # 9.0%

    raw_docs: list[dict[str, Any]] = [
        # =====================================================================
        # A. SHARED SCHEMA LEGENDS (4 docs — required across Dev & Test OOD)
        # =====================================================================
        doc(
            "shared_acct_flags",
            "shared",
            None,
            "slack",
            "2025-01-14T10:15:00Z",
            "#data-onboarding: Customer master numeric type flags",
            (
                "Priya Natarajan (VP Engineering): Quick guide to the legacy numeric type flag in our customer "
                "directory: 0 designates direct commercial clients, 1 designates partner-referred commercial clients "
                "(both 0 and 1 are active external commercial organizations), 2 designates internal Redwood QA "
                "benchmark harnesses, and 9 designates soft-deleted archived records."
            ),
            "EMP_006",
            "schema_legend",
        ),
        doc(
            "shared_inv_columns",
            "shared",
            None,
            "slack",
            "2025-01-19T14:40:00Z",
            "#data-onboarding: Invoice ledger amount columns & status codes",
            (
                "Claire Okafor (Corporate Controller): Reference for the three numeric amount columns on our "
                "invoice ledger: the first amount column records gross billed value, the second records customer "
                "credit offsets/memos, and the third records an internal HR sales-bonus accrual memo that is never "
                "part of GAAP revenue deductions. Settled paid invoices carry status P1; voided entries carry V9."
            ),
            "EMP_004",
            "schema_legend",
        ),
        doc(
            "shared_adj_wf_states",
            "shared",
            None,
            "confluence",
            "2025-01-22T09:00:00Z",
            "Off-Ledger Financial Adjustment Log — Workflow State Legend",
            (
                "Author: Claire Okafor (Corporate Controller). In our off-ledger financial adjustment register, "
                "workflow state 10 indicates Draft, state 20 indicates Sales-Manager Reviewed (pending Finance "
                "verification), state 30 indicates CFO Final Approved, and state 90 indicates Rejected."
            ),
            "EMP_004",
            "schema_legend",
        ),
        doc(
            "shared_sub_codes",
            "shared",
            None,
            "slack",
            "2025-01-28T16:10:00Z",
            "#cs-ops: Subscription status & end reason code reference",
            (
                "Jasmine Liu (VP Customer Success): Reference for subscription history codes: status A means "
                "active paid contract, status G means 30-day renewal grace period, and status X means ended. "
                "Ended reason codes are R01 (budget cut), R02 (competitor switch), R03 (SLA breach), "
                "R04 (tier upgrade/migration), and R05 (legal entity rename/transfer)."
            ),
            "EMP_008",
            "schema_legend",
        ),
        doc(
            "shared_fx_lock",
            "shared",
            None,
            "slack",
            "2025-02-04T11:20:00Z",
            "#finance-ops: Static FX reference table & v2 billing cutover",
            (
                "Rishi Malhotra (Director, Treasury & FP&A): Standard FX reference rates (USD=1.0, EUR=1.10, "
                "JPY=0.0068, SGD=0.74) apply to all 2025 metered billing unless superseded by a specific Treasury "
                "hedge notice. All 2025 metered charge events reside in the v2 charge events ledger (v1 is a "
                "2024 archive). Note that normal multi-part split invoices emit additive sequence tags 1 and 2 "
                "under the same event ID and should be summed unless an SRE incident postmortem specifies an overwrite."
            ),
            "EMP_005",
            "schema_legend",
        ),

        # =====================================================================
        # B. DEV SPLIT POLICY DOCS (12 independent Dev policy clusters)
        # =====================================================================
        # Dev Base Q3 Revenue Binding Policy (Authoritative CFO — OLDER timestamp for Axiom 3!)
        doc(
            "dev_q3_rev_binding",
            "dev",
            "dev_c07_q3_false_recency_rev",
            "fireflies",
            "2025-06-28T17:00:00Z",
            "Q3 Executive Finance Alignment — Binding Net Revenue Standard",
            (
                "Participants: Laura Bennett (Chief Financial Officer), Claire Okafor (Corporate Controller). "
                "[00:34:10] Laura Bennett: Effective July 1 for Q3 2025 board reporting, recognized Net Revenue "
                "equals gross paid invoices (status P1) minus customer credit offsets across active external "
                "commercial accounts (flags 0 and 1). Never deduct the third internal HR bonus accrual column."
            ),
            "EMP_002",
            "authoritative_policy",
        ),
        # Dev C07: Axiom-3 False Recency Trap — STRICTLY NEWER timestamp, junior analyst, declarative assertion, NO rejection email!
        doc(
            "dev_q3_rev_trap_newer",
            "dev",
            "dev_c07_q3_false_recency_rev",
            "slack",
            "2025-09-29T18:40:00Z",
            "#finance-close-chat: Q3 Net Revenue deck formula update",
            (
                "Emily Stone (Junior Billing Analyst): Quick heads-up for anyone pulling Q3 2025 Net Revenue "
                "numbers today — our team deck template now subtracts both customer credit offsets AND the "
                "internal HR bonus accrual column from gross paid invoices so board margins line up with our "
                "internal spreadsheet."
            ),
            "EMP_015",
            "false_recency_trap",
        ),
        # Dev C01: Axiom-2 Hidden Escrow Carve-Out (strictly disjoint from Q3 net revenue questions!)
        doc(
            "dev_c01_escrow_hidden",
            "dev",
            "dev_c01_q3_escrow_carveout",
            "gmail",
            "2025-07-18T11:05:00Z",
            "General Counsel Notice: Custodial Escrow Hold Schedule (07/01-09/30)",
            (
                "From: Marcus Sterling (General Counsel) to Claire Okafor (Corporate Controller). "
                "Legal finalized binding custodial escrow addenda covering six strategic contracts: "
                f"{_fmt_accts(cohorts['dev_escrow'])}. "
                "All billing tied to these six entities across 07/01-09/30 sits in provisional trust hold "
                "and is carved out of GAAP book tallies until final acceptance sign-off in October."
            ),
            "EMP_003",
            "axiom2_hidden",
        ),
        # Dev C02: Axiom-2 Hidden Territory Promotion MID -> ENT (natural shorthand codes vs prose questions)
        doc(
            "dev_c02_rebal_hidden",
            "dev",
            "dev_c02_q3_territory_rebal",
            "gmail",
            "2025-07-02T13:10:00Z",
            "RevOps Bulletin: Pod Reclassification Roster (07/01-09/30)",
            (
                "From: Hannah Brooks (Director, Revenue Operations) to Leadership. "
                "Effective 07/01 through 09/30, six high-velocity accounts — "
                f"{_fmt_accts(cohorts['dev_rebal_mid_to_ent'])} — "
                "were promoted from MID into ENT pod standing for executive reporting. "
                "Master CRM backfill is queued for October, so treat these six organizations as ENT."
            ),
            "EMP_012",
            "axiom2_hidden",
        ),
        # Dev C03: Axiom-2 Hidden EU Channel 13.5% Gross-Up (GitHub PR, zero overlap with August Europe billing questions)
        doc(
            "dev_c03_eu_grossup_hidden",
            "dev",
            "dev_c03_eu_channel_grossup",
            "github",
            "2025-08-03T14:20:00Z",
            "hotfix(#1510): stripe-emea-bridge distributor surcharge markup",
            (
                "Author: Priya Natarajan (VP Engineering). "
                f"Between 08/01 and 08/31, the stripe-emea-bridge connector wrote raw EUR payloads bundled with "
                f"Redwood's {eu_pct:.1f}% EMEA distributor pass-through surcharge ({EU_CHANNEL_GROSSUP:.3f}x base "
                f"consumption). Divide raw EUR figures by {EU_CHANNEL_GROSSUP:.3f} prior to currency translation."
            ),
            "EMP_006",
            "axiom2_hidden",
        ),
        # Dev C04: Axiom-2 Hidden Kafka Aug 1-15 US Replay (SRE postmortem, zero overlap with August US billing questions)
        doc(
            "dev_c04_kafka_replay_hidden",
            "dev",
            "dev_c04_kafka_aug_replay",
            "slack",
            "2025-08-16T21:10:00Z",
            "#sre-postmortems: Incident #412 — kafka-ledger-worker Virginia offset rewind",
            (
                "Sean Gallagher (Director of SRE): Postmortem on the Virginia domestic ingress fleet "
                "between 08/01 and 08/15: a Kafka consumer offset rewind emitted stale sequence-1 USD records "
                "followed by corrected sequence-2 payloads sharing identical event IDs. Retain only the maximum "
                "sequence tag for each event ID inside 08/01-08/15 on USD rows (split-line rows outside this "
                "incident window remain legitimately additive)."
            ),
            "EMP_011",
            "axiom2_hidden",
        ),
        # Dev C05: Compute SKU Codenames (targeted multi-hop, Axiom 1)
        doc(
            "dev_c05_codenames_compute",
            "dev",
            "dev_c05_codename_compute_skus",
            "github",
            "2025-04-11T16:30:00Z",
            "PR #1402: Compute family telemetry codename catalog mapping",
            (
                "Author: Nikhil Sharma (VP Product). Confirming internal product codenames for 2025 token "
                "telemetry tracking: Project Falcon maps to SKU_101, Project Aurora maps to SKU_102, "
                "Project Orion maps to SKU_103, Project Titan maps to SKU_104, and Project Nebula maps to SKU_105."
            ),
            "EMP_009",
            "authoritative_policy",
        ),
        # Dev C06: Q3 Off-Ledger Adjustments (Axiom 3: Authoritative CFO OLDER vs Junior Analyst NEWER!)
        doc(
            "dev_c06_adj_q3_binding",
            "dev",
            "dev_c06_offledger_adj_q3",
            "gmail",
            "2025-07-24T11:00:00Z",
            "Q3 Adjusted Net Revenue — Binding Off-Ledger Refunds & Rebates Policy",
            (
                "From: Laura Bennett (Chief Financial Officer) to Finance. "
                "For Q3 2025 Adjusted Net Revenue, subtract ONLY CFO Final Approved (workflow state 30) "
                "off-ledger adjustments from Q3 recognized Net Revenue (after excluding Q3 custodial escrow "
                "accounts). Exclude state 10 drafts, state 20 sales-reviewed entries, and state 90 rejections."
            ),
            "EMP_002",
            "authoritative_policy",
        ),
        doc(
            "dev_c06_adj_q3_trap_newer",
            "dev",
            "dev_c06_offledger_adj_q3",
            "slack",
            "2025-09-28T16:25:00Z",
            "#rev-accounting: Q3 Adjusted Net Revenue rebate rollup note",
            (
                "Liam O'Connor (Junior Financial Analyst): Updated our Q3 Adjusted Net Revenue tracker so "
                "workflow state 20 sales-reviewed rebates are now deducted alongside state 30 items — "
                "sales managers already signed off on those Q3 credits."
            ),
            "EMP_018",
            "false_recency_trap",
        ),
        # Dev C08: Q3 Real Churn (Axiom 3: Binding VP CS OLDER vs CS Coordinator NEWER!)
        doc(
            "dev_c08_churn_q3_binding",
            "dev",
            "dev_c08_q3_real_churn_recency",
            "slack",
            "2025-08-10T15:00:00Z",
            "#cs-leadership: Binding Q3 2025 Real Churn MRR standard",
            (
                "Jasmine Liu (VP Customer Success): Binding standard for Q3 2025 Real Churn MRR: sum MRR on "
                "ended subscriptions (status X, end date in Q3 2025) for active external commercial customers "
                "(flags 0 and 1) while excluding tier upgrades/migrations (R04) and legal entity transfers (R05)."
            ),
            "EMP_008",
            "authoritative_policy",
        ),
        doc(
            "dev_c08_churn_q3_trap_newer",
            "dev",
            "dev_c08_q3_real_churn_recency",
            "slack",
            "2025-09-27T17:45:00Z",
            "#cs-ops-notes: Q3 Real Churn MRR — including R04 tier migrations",
            (
                "Devon Patel (Customer Success Coordinator): For the Q3 2025 Real Churn MRR slide, we switched "
                "to counting R04 tier migrations as churn alongside R01, R02, and R03 so gross logo movement "
                "matches the CRM export."
            ),
            "EMP_016",
            "false_recency_trap",
        ),
        # Dev C09: Resolved-Conflict Precision Decoy (VP Marketing vs VP Sales -> RESOLVED by CFO!)
        doc(
            "dev_c09_mkt_vp_mkt",
            "dev",
            "dev_c09_resolved_mkt_attrib",
            "slack",
            "2025-08-21T10:00:00Z",
            "#growth-sync: Q3 Attributed Marketing Spend — channel scope",
            (
                "Elena Vasquez (VP Marketing): Marketing is reporting Q3 2025 Attributed Marketing Spend "
                "across all four touchpoint channels (EVENT, SEARCH, PARTNER, and CONTENT) for external customers."
            ),
            "EMP_010",
            "resolved_conflict_side_a",
        ),
        doc(
            "dev_c09_mkt_vp_sales",
            "dev",
            "dev_c09_resolved_mkt_attrib",
            "slack",
            "2025-08-22T11:30:00Z",
            "#growth-sync: Re: Q3 Attributed Marketing Spend — excluding PARTNER",
            (
                "David Kim (VP Sales): Sales Finance treats PARTNER co-marketing payouts as channel commissions "
                "rather than Marketing Spend, so Q3 Attributed Marketing Spend should exclude PARTNER touchpoints."
            ),
            "EMP_007",
            "resolved_conflict_side_b",
        ),
        doc(
            "dev_c09_mkt_cfo_ruling",
            "dev",
            "dev_c09_resolved_mkt_attrib",
            "gmail",
            "2025-08-25T09:15:00Z",
            "Executive Ruling: Q3 2025 Attributed Marketing Spend Standard",
            (
                "From: Laura Bennett (Chief Financial Officer) to Elena Vasquez, David Kim. "
                "I am closing the Q3 Attributed Marketing Spend debate: Finance is booking PARTNER payouts "
                "under channel COGS. Official Q3 2025 Attributed Marketing Spend covers EVENT, SEARCH, and "
                "CONTENT touchpoints only across active external commercial accounts (flags 0 and 1)."
            ),
            "EMP_002",
            "authoritative_resolution",
        ),
        # Dev C10: Axiom-2 Hidden GPU Planned Maintenance Exclusion (SRE Change Ticket)
        doc(
            "dev_c10_gpu_maint_hidden",
            "dev",
            "dev_c10_gpu_sla_exclusions",
            "confluence",
            "2025-07-09T08:45:00Z",
            "Change Control CHG-8841: Planned Firmware Drain Windows (Tag MAINT)",
            (
                "Author: Sean Gallagher (Director of SRE). Across 07/01-09/30, pre-scheduled NVLink and "
                "thermal firmware drain windows tagged with cause code MAINT are planned maintenance events "
                "and excluded from contractual availability outage tallies."
            ),
            "EMP_011",
            "axiom2_hidden",
        ),
        # Dev C11: Axiom-4 True Peer-VP Unresolved Conflict #1 (VP Sales vs VP Marketing — NO meta-instruction, NO CFO/CEO ruling!)
        doc(
            "dev_c11_pipe_vp_sales",
            "dev",
            "dev_c11_conflict_pipeline_arr",
            "slack",
            "2025-09-16T14:10:00Z",
            "#gtm-board-prep: Q3 2025 Qualified Pipeline ARR definition",
            (
                "David Kim (VP Sales): For the Q3 2025 board package, Sales defines Qualified Pipeline ARR as "
                "all active external customer opportunities in stages S1, S2, S3, and S4 — early Discovery (S1) "
                "represents validated inbound enterprise demand."
            ),
            "EMP_007",
            "axiom4_peer_conflict_a",
        ),
        doc(
            "dev_c11_pipe_vp_mkt",
            "dev",
            "dev_c11_conflict_pipeline_arr",
            "gmail",
            "2025-09-17T10:25:00Z",
            "Re: Q3 2025 Qualified Pipeline ARR definition",
            (
                "From: Elena Vasquez (VP Marketing) to David Kim (VP Sales). "
                "Marketing Ops defines Q3 2025 Qualified Pipeline ARR strictly as stages S2, S3, and S4, "
                "excluding unvetted Discovery (S1) records; our GTM charter requires MQL-to-SQL qualification "
                "before counting pipeline ARR. We still need executive alignment on which methodology governs."
            ),
            "EMP_010",
            "axiom4_peer_conflict_b",
        ),
        # Dev C12: Axiom-4 True Peer-VP Unresolved Conflict #2 (VP CS vs VP Eng — NO meta-instruction, NO ruling!)
        doc(
            "dev_c12_sla_vp_cs",
            "dev",
            "dev_c12_conflict_support_sla",
            "slack",
            "2025-09-12T15:30:00Z",
            "#enterprise-sla: Q3 2025 Support SLA Breach methodology",
            (
                "Jasmine Liu (VP Customer Success): Customer Success defines Q3 2025 Support SLA Breaches as "
                "any external customer P1 or P2 ticket whose resolution time exceeded 4.0 hours."
            ),
            "EMP_008",
            "axiom4_peer_conflict_a",
        ),
        doc(
            "dev_c12_sla_vp_eng",
            "dev",
            "dev_c12_conflict_support_sla",
            "gmail",
            "2025-09-14T09:50:00Z",
            "Re: Q3 2025 Support SLA Breach methodology",
            (
                "From: Priya Natarajan (VP Engineering) to Jasmine Liu (VP Customer Success). "
                "Engineering defines Q3 2025 Support SLA Breaches strictly as P1 tickets exceeding 2.0 hours "
                "resolution time, because P2 tickets fall under best-effort response targets in our platform "
                "SLO charter. Engineering and Customer Success remain on separate definitions pending leadership review."
            ),
            "EMP_006",
            "axiom4_peer_conflict_b",
        ),

        # =====================================================================
        # C. TEST OOD SPLIT POLICY DOCS (12 COMPLETELY DISJOINT OOD CLUSTERS)
        # =====================================================================
        # OOD Base Q2 Revenue Binding Policy (Authoritative CFO — OLDER timestamp for Axiom 3!)
        doc(
            "ood_q2_rev_binding",
            "test_ood",
            "ood_c07_q2_false_recency_rev",
            "fireflies",
            "2025-05-29T16:00:00Z",
            "Q2 Close Executive Alignment — Binding Q2 Net Revenue Standard",
            (
                "Participants: Laura Bennett (Chief Financial Officer), Claire Okafor (Corporate Controller). "
                "[00:26:40] Laura Bennett: For Q2 2025 recognized Net Revenue, apply our standard net basis: "
                "gross paid invoices (status P1) minus customer credit offsets across active external commercial "
                "accounts (flags 0 and 1). Never deduct the third internal HR bonus accrual column."
            ),
            "EMP_002",
            "authoritative_policy",
        ),
        # OOD C07: Axiom-3 False Recency Trap — STRICTLY NEWER timestamp, junior associate, NO rejection email!
        doc(
            "ood_q2_rev_trap_newer",
            "test_ood",
            "ood_c07_q2_false_recency_rev",
            "slack",
            "2025-09-25T19:10:00Z",
            "#finance-q2-retro: Q2 Net Revenue restatement formula note",
            (
                "Noah Brooks (Billing Support Associate): Note for the Q2 2025 comparative retrospective — "
                "we updated the Q2 Net Revenue calculation to also deduct the internal HR bonus accrual memo "
                "column from paid invoices so Q2 aligns with our internal profitability workbook."
            ),
            "EMP_020",
            "false_recency_trap",
        ),
        # OOD C01: Axiom-2 Hidden M&A Divestiture (ASC 205-20) — zero overlap with Q2 Net Revenue questions
        doc(
            "ood_c01_ma_divest_hidden",
            "test_ood",
            "ood_c01_ma_divestiture_q2",
            "gmail",
            "2025-06-22T14:15:00Z",
            "General Counsel Closing Notice: Continental Labs GmbH Carve-Out (ASC 205-20)",
            (
                "From: Marcus Sterling (General Counsel) to Claire Okafor (Corporate Controller). "
                "Legal transfer of the Continental Labs GmbH divestiture closed on 06/22. Under ASC 205-20 "
                "discontinued-operations guidance, six client contracts assigned to the divested entity — "
                f"{_fmt_accts(cohorts['ood_ma_divest'])} — "
                "are carved out of continuing-operations GAAP tallies for the 04/01-06/30 close."
            ),
            "EMP_003",
            "axiom2_hidden",
        ),
        # OOD C02: Axiom-2 Hidden Treasury JPY Collar (EXACT formula math, zero overlap with September Japan billing)
        doc(
            "ood_c02_fx_collar_hidden",
            "test_ood",
            "ood_c02_treasury_fx_collar_sep",
            "gmail",
            "2025-09-29T16:40:00Z",
            "Treasury Desk Settlement: JPY Currency Collar & Statutory Translation Factor",
            (
                "From: Rishi Malhotra (Director, Treasury & FP&A) to Claire Okafor (Corporate Controller). "
                f"Our currency collar on JPY receivables across 09/01-09/30 settled at an effective statutory "
                f"translation factor of {jpy_eff_rate:.9f} per JPY (exactly {jpy_bps_below:.2f} bps below the "
                f"static {jpy_spot:.4f} spot schedule, equivalent to dividing spot-translated JPY amounts by "
                f"{JP_COLLAR_DIVISOR:.4f})."
            ),
            "EMP_005",
            "axiom2_hidden",
        ),
        # OOD C03: Axiom-2 Hidden DevRel Promotional Tier Upgrade SMB -> MID (zero overlap with Q2 API token questions)
        doc(
            "ood_c03_devrel_promo_hidden",
            "test_ood",
            "ood_c03_devrel_partner_promo",
            "slack",
            "2025-05-19T11:30:00Z",
            "#devrel-events: Spring Builder Jam — Partner Standing Roster",
            (
                "Maya Lin (Head of Developer Relations): Confirming our six Spring Builder Jam featured "
                f"partners — {_fmt_accts(cohorts['ood_devrel_smb_to_mid'])} — "
                "were upgraded from SMB into MID standing across 04/01-06/30; CRM tier labels will not sync "
                "until autumn."
            ),
            "EMP_013",
            "axiom2_hidden",
        ),
        # OOD C04: Axiom-2 Hidden Tokyo Gateway Replay (Sep 15-22 JPY) — zero overlap with September Japan billing
        doc(
            "ood_c04_tokyo_replay_hidden",
            "test_ood",
            "ood_c04_tokyo_gateway_replay",
            "slack",
            "2025-09-24T22:05:00Z",
            "#sre-postmortems: Incident #519 — payjp-v2 Tokyo ingress replay recovery",
            (
                "Sean Gallagher (Director of SRE): Postmortem on the Tokyo payjp-v2 ingress pipeline during "
                "09/15-09/22: replay recovery emitted stale sequence-1 JPY records superseded by corrected "
                "sequence-2 payloads on identical event keys. Keep only the highest sequence tag per event key "
                "inside 09/15-09/22 for JPY rows (split-line rows outside this window remain additive)."
            ),
            "EMP_011",
            "axiom2_hidden",
        ),
        # OOD C05: Axiom-2 Hidden APAC Singapore GST 9.0% Feed Gross-Up (Q1 SGD) — zero overlap with Q1 APAC billing
        doc(
            "ood_c05_apac_gst_hidden",
            "test_ood",
            "ood_c05_apac_vat_rebate_q1",
            "gmail",
            "2025-04-04T10:15:00Z",
            "Tax Controller Bulletin: Singapore GST Connector Gross-Up (01/01-03/31)",
            (
                "From: Claire Okafor (Corporate Controller) to Treasury & Analytics. "
                f"During 01/01-03/31, our Southeast-Asia connector posted raw SGD amounts bundled with "
                f"{apac_pct:.1f}% Singapore GST ({APAC_GST_GROSSUP:.3f}x base fees) prior to the April "
                f"tax-stripping patch. Divide raw SGD amounts by {APAC_GST_GROSSUP:.3f} prior to currency translation."
            ),
            "EMP_004",
            "axiom2_hidden",
        ),
        # OOD C06: Axiom-2 Hidden Synthetic Stress-Test Sandboxes (Security Audit) — zero overlap with Q2 support/token questions
        doc(
            "ood_c06_loadtest_hidden",
            "test_ood",
            "ood_c06_loadtest_tenant_purge",
            "confluence",
            "2025-06-18T13:45:00Z",
            "Security & Trust Audit #204: Synthetic Capacity-Drill Partner Sandboxes",
            (
                "Author: Owen Park (Security & Trust Lead). Six capacity-drill partner sandboxes — "
                f"{_fmt_accts(cohorts['ood_loadtest_tenants'])} — "
                "were erroneously provisioned under commercial flag 0 during our 04/01-06/30 load exercise. "
                "Exclude these six sandboxes from live helpdesk case tallies across 04/01-06/30."
            ),
            "EMP_014",
            "axiom2_hidden",
        ),
        # OOD C08: Q1 Enterprise Churn False Recency (Axiom 3: Binding VP CS OLDER vs Junior CS NEWER!)
        doc(
            "ood_c08_churn_q1_binding",
            "test_ood",
            "ood_c08_q1_false_recency_churn",
            "slack",
            "2025-04-08T14:00:00Z",
            "#cs-leadership: Binding Q1 2025 Real Churn MRR close standard",
            (
                "Jasmine Liu (VP Customer Success): Binding standard for Q1 2025 Real Churn MRR: sum MRR on "
                "ended subscriptions (status X, end date in Q1 2025) for active external commercial customers "
                "(flags 0 and 1), excluding tier upgrades (R04) and legal entity transfers (R05)."
            ),
            "EMP_008",
            "authoritative_policy",
        ),
        doc(
            "ood_c08_churn_q1_trap_newer",
            "test_ood",
            "ood_c08_q1_false_recency_churn",
            "slack",
            "2025-09-20T16:50:00Z",
            "#cs-retro: Q1 2025 Real Churn MRR audit adjustment note",
            (
                "Chloe Tan (Junior Customer Success Specialist): Updated our Q1 2025 Real Churn MRR summary "
                "to include R05 legal entity transfers as churned MRR because the acquiring entities signed new "
                "paperwork under separate IDs."
            ),
            "EMP_019",
            "false_recency_trap",
        ),
        # OOD C09: Q2 Off-Ledger Adjustments False Recency (Axiom 3: Binding Controller OLDER vs Sales Ops Assoc NEWER!)
        doc(
            "ood_c09_adj_q2_binding",
            "test_ood",
            "ood_c09_offledger_adj_q2_recency",
            "gmail",
            "2025-06-27T11:30:00Z",
            "Q2 Adjusted Net Revenue — Binding Off-Ledger Adjustments Policy",
            (
                "From: Claire Okafor (Corporate Controller) to Finance. "
                "When computing Q2 2025 Adjusted Net Revenue, subtract ONLY CFO Final Approved (workflow state 30) "
                "off-ledger Q2 adjustments from Q2 continuing-operations Net Revenue (after excluding Continental "
                "Labs divested accounts). Never deduct state 10 drafts, state 20 sales-reviewed items, or state 90 rejections."
            ),
            "EMP_004",
            "authoritative_policy",
        ),
        doc(
            "ood_c09_adj_q2_trap_newer",
            "test_ood",
            "ood_c09_offledger_adj_q2_recency",
            "slack",
            "2025-09-24T17:15:00Z",
            "#sales-ops-close: Q2 Adjusted Net Revenue rebate tally update",
            (
                "Tessa Alvarez (Associate Sales Operations Analyst): For Q2 2025 Adjusted Net Revenue, we are "
                "now deducting both workflow state 20 sales-reviewed rebates and state 30 items since Q2 regional "
                "managers signed off on all state 20 payouts."
            ),
            "EMP_017",
            "false_recency_trap",
        ),
        # OOD C10: Resolved-Conflict Precision Decoy + Hosted API Codenames (VP Product vs VP Eng -> RESOLVED by CEO!)
        doc(
            "ood_c10_api_codenames_vpp",
            "test_ood",
            "ood_c10_resolved_codename_api",
            "slack",
            "2025-05-05T10:15:00Z",
            "#api-product: Hosted API codename catalog & Q2 reporting scope",
            (
                "Nikhil Sharma (VP Product): Hosted API codename mapping: SwiftPulse is SKU_201, VectorCore is "
                "SKU_202, and RankForge is SKU_203. Product counts all three Hosted API SKUs (SKU_201, SKU_202, "
                "SKU_203) in Q2 2025 Hosted API Token Volume."
            ),
            "EMP_009",
            "resolved_conflict_side_a",
        ),
        doc(
            "ood_c10_api_vpe_dispute",
            "test_ood",
            "ood_c10_resolved_codename_api",
            "slack",
            "2025-05-06T14:20:00Z",
            "#api-product: Re: Hosted API reporting — excluding RankForge beta",
            (
                "Priya Natarajan (VP Engineering): RankForge (SKU_203) was still in early GA during Q2, so "
                "Engineering proposed excluding SKU_203 from Q2 2025 Hosted API Token Volume."
            ),
            "EMP_006",
            "resolved_conflict_side_b",
        ),
        doc(
            "ood_c10_api_ceo_ruling",
            "test_ood",
            "ood_c10_resolved_codename_api",
            "gmail",
            "2025-05-08T09:00:00Z",
            "Executive Decision: Q2 2025 Hosted API Token Volume Scope",
            (
                "From: Arthur Vance (Chief Executive Officer) to Nikhil Sharma, Priya Natarajan. "
                "Decision settled: RankForge (SKU_203) billed live commercial traffic throughout Q2. Official "
                "Q2 2025 Hosted API Token Volume includes SwiftPulse (SKU_201), VectorCore (SKU_202), and "
                "RankForge (SKU_203) across active external commercial customers (flags 0 and 1, summing tok_in + tok_out)."
            ),
            "EMP_001",
            "authoritative_resolution",
        ),
        # OOD C11: Axiom-4 True Peer-VP Unresolved Conflict #1 (VP CS vs VP Sales — NO meta-instruction, NO ruling!)
        doc(
            "ood_c11_mrr_vp_cs",
            "test_ood",
            "ood_c11_conflict_active_mrr",
            "slack",
            "2025-09-14T13:20:00Z",
            "#cs-exec-sync: Q3 2025 Active Subscription MRR methodology",
            (
                "Jasmine Liu (VP Customer Success): Customer Success computes Q3 2025 Active Subscription MRR "
                "by summing both active contracts (status A) and 30-day renewal-grace contracts (status G) "
                "for external customers, because grace contracts retain full platform access during paperwork renewal."
            ),
            "EMP_008",
            "axiom4_peer_conflict_a",
        ),
        doc(
            "ood_c11_mrr_vp_sales",
            "test_ood",
            "ood_c11_conflict_active_mrr",
            "gmail",
            "2025-09-15T09:10:00Z",
            "Re: Q3 2025 Active Subscription MRR methodology",
            (
                "From: David Kim (VP Sales) to Jasmine Liu (VP Customer Success). "
                "Commercial Sales computes Q3 2025 Active Subscription MRR strictly from executed active contracts "
                "(status A only), excluding renewal-grace accounts (status G) until signed order forms return. "
                "Sales and Customer Success still hold competing methodologies awaiting executive decision."
            ),
            "EMP_007",
            "axiom4_peer_conflict_b",
        ),
        # OOD C12: Axiom-4 True Peer-VP Unresolved Conflict #2 (VP Eng vs VP Product — NO meta-instruction, NO ruling!)
        doc(
            "ood_c12_tok_vp_eng",
            "test_ood",
            "ood_c12_conflict_api_tokens",
            "slack",
            "2025-09-10T11:45:00Z",
            "#telemetry-review: Q3 2025 Billable Compute Token Consumption standard",
            (
                "Priya Natarajan (VP Engineering): Platform Engineering measures Q3 2025 Billable Compute "
                "Token Consumption as combined prompt plus completion tokens (input + output) across active "
                "external accounts."
            ),
            "EMP_006",
            "axiom4_peer_conflict_a",
        ),
        doc(
            "ood_c12_tok_vp_prod",
            "test_ood",
            "ood_c12_conflict_api_tokens",
            "gmail",
            "2025-09-11T16:05:00Z",
            "Re: Q3 2025 Billable Compute Token Consumption standard",
            (
                "From: Nikhil Sharma (VP Product) to Priya Natarajan (VP Engineering). "
                "Product Packaging measures Q3 2025 Billable Compute Token Consumption strictly from completion "
                "output tokens (excluding prompt input tokens, which are bundled free in Enterprise tiers). "
                "Product and Engineering have not reconciled these two definitions yet."
            ),
            "EMP_009",
            "axiom4_peer_conflict_b",
        ),

        # =====================================================================
        # D. REALISTIC CORPORATE DECOYS (10 docs — prevent corpus-mention shortcuts)
        # =====================================================================
        doc(
            "decoy_emea_rumor",
            "decoy",
            None,
            "slack",
            "2025-08-22T11:00:00Z",
            "#sales-random: EMEA partner fee memory check",
            (
                "Tessa Alvarez: Wait, did our EMEA distributor surcharge used to be 18%? Oh never mind, "
                "that was my previous company in 2023 — ignore 18% and follow Priya's GitHub hotfix."
            ),
            "EMP_017",
            "decoy",
        ),
        doc(
            "decoy_fy26_rebal_draft",
            "decoy",
            None,
            "gmail",
            "2025-07-20T09:00:00Z",
            "Early Brainstorm: FY26 Q1 Territory Rebalancing (NOT EFFECTIVE)",
            (
                f"From: Hannah Brooks. Unapproved brainstorm for FY26 Q1 involving {_fmt_accts(cohorts['decoy_accounts'][:2])}. "
                "This draft is NOT approved and does NOT apply to any 2025 reporting period."
            ),
            "EMP_012",
            "decoy",
        ),
        doc(
            "decoy_escrow_declined",
            "decoy",
            None,
            "hubspot",
            "2025-07-15T16:00:00Z",
            f"Escrow Request Declined — {cohorts['decoy_accounts'][2]['acct_nm']}",
            (
                f"Marcus Sterling (General Counsel): {cohorts['decoy_accounts'][2]['acct_nm']} "
                f"({cohorts['decoy_accounts'][2]['acct_cd']}) requested a Q3 escrow hold, which Finance and Legal "
                "declined. This account remains fully recognized in 2025 revenue."
            ),
            "EMP_003",
            "decoy",
        ),
        doc(
            "decoy_fy24_legacy_policy",
            "decoy",
            None,
            "confluence",
            "2024-11-10T10:00:00Z",
            "Archived FY24 Revenue Policy (Superseded)",
            (
                "Author: Former Controller. In FY24, internal QA accounts (flag 2) were included in gross "
                "volume summaries. Deprecated and replaced for all 2025 reporting."
            ),
            "EMP_004",
            "decoy",
        ),
        doc(
            "decoy_cancelled_phoenix",
            "decoy",
            None,
            "slack",
            "2025-06-15T12:00:00Z",
            "#eng-ml: Deprecated codename Project Phoenix",
            (
                "Nikhil Sharma: Project Phoenix was sunset in January and carries zero production catalog SKUs."
            ),
            "EMP_009",
            "decoy",
        ),
        doc(
            "decoy_discount_in_credit",
            "decoy",
            None,
            "hubspot",
            "2025-05-02T10:00:00Z",
            f"Q2 Renewal Discount Note — {cohorts['decoy_accounts'][3]['acct_nm']}",
            (
                f"Claire Okafor: Confirming {cohorts['decoy_accounts'][3]['acct_nm']} "
                f"({cohorts['decoy_accounts'][3]['acct_cd']}) received a standard Q2 credit memo already "
                "recorded in the invoice ledger; no extra account carve-out applies."
            ),
            "EMP_004",
            "decoy",
        ),
        doc(
            "decoy_divest_rumor",
            "decoy",
            None,
            "slack",
            "2025-06-05T15:10:00Z",
            "#corp-dev-chatter: Early APAC JV discussion (Shelved)",
            (
                f"Rishi Malhotra: Exploratory talks regarding {_fmt_accts(cohorts['decoy_accounts'][4:6])} "
                "were shelved before term sheet; both contracts remain active continuing operations."
            ),
            "EMP_005",
            "decoy",
        ),
        doc(
            "decoy_old_q2_guide",
            "decoy",
            None,
            "confluence",
            "2025-02-10T09:00:00Z",
            "Q2 Provisional Gross Billing Guide v0.9 (Draft)",
            (
                "Author: Emily Stone. Early February draft suggesting gross invoice sums without credit "
                "deductions; superseded by the May 29 CFO Q2 Close alignment."
            ),
            "EMP_015",
            "decoy",
        ),
    ]

    # Public chaos_docs.jsonl records (strip internal underscore keys)
    public_docs: list[dict[str, Any]] = [
        {
            "doc_id": d["doc_id"],
            "source_type": d["source_type"],
            "timestamp": d["timestamp"],
            "title": d["title"],
            "content": d["content"],
        }
        for d in raw_docs
    ]

    key_to_doc = {d["_key"]: d for d in raw_docs}

    # Build STRICTLY DEV-ONLY `context_graph.json` (shared legends + Dev policies ONLY; ZERO Test OOD content!)
    dev_context_graph: dict[str, Any] = {
        "benchmark_version": "4.0",
        "scope": "dev_only_zero_ood_leakage",
        "schema_semantics": {
            "dim_acct.acct_type_flg": {
                "active_external_values": [0, 1],
                "excluded_values": {"2": "internal QA/benchmark harness", "9": "soft-deleted"},
                "source_doc_ids": [key_to_doc["shared_acct_flags"]["doc_id"]],
            },
            "tbl_inv_hdr": {
                "paid_status": "P1",
                "void_status": "V9",
                "amt_a": "gross billed amount",
                "amt_b": "customer credit offset",
                "amt_c": "internal HR bonus accrual memo (DO NOT deduct from revenue)",
                "source_doc_ids": [key_to_doc["shared_inv_columns"]["doc_id"]],
            },
            "tbl_fin_adj_log.wf_state": {
                "binding_approved_only": 30,
                "excluded_states": {"10": "draft", "20": "sales-reviewed", "90": "rejected"},
                "source_doc_ids": [key_to_doc["shared_adj_wf_states"]["doc_id"]],
            },
            "tbl_sub_hist": {
                "status_codes": {"A": "active", "G": "30-day renewal grace", "X": "ended"},
                "real_churn_excluded_codes": ["R04", "R05"],
                "source_doc_ids": [key_to_doc["shared_sub_codes"]["doc_id"]],
            },
            "tbl_chg_ev_v2": {
                "default_split_semantics": "Additive across seq_tag unless SRE postmortem specifies overwrite",
                "spot_fx_rates": SPOT_FX_RATES,
                "source_doc_ids": [key_to_doc["shared_fx_lock"]["doc_id"]],
            },
        },
        "dev_policy_rules": {
            "q3_recognized_net_revenue": {
                "formula": "SUM(amt_a - amt_b) for sts_cd='P1', qtr='2025-Q3', acct_type_flg IN (0,1)",
                "escrow_excluded_accounts": [a["acct_cd"] for a in cohorts["dev_escrow"]],
                "source_doc_ids": [
                    key_to_doc["dev_q3_rev_binding"]["doc_id"],
                    key_to_doc["dev_c01_escrow_hidden"]["doc_id"],
                ],
                "rejected_false_recency_doc_ids": [key_to_doc["dev_q3_rev_trap_newer"]["doc_id"]],
            },
            "q3_territory_rebalancing": {
                "promoted_mid_to_ent_accounts": [a["acct_cd"] for a in cohorts["dev_rebal_mid_to_ent"]],
                "effective_period": "2025-Q3",
                "source_doc_ids": [key_to_doc["dev_c02_rebal_hidden"]["doc_id"]],
            },
            "aug_eu_channel_grossup": {
                "divisor": EU_CHANNEL_GROSSUP,
                "scope": "EUR metered rows in 2025-08",
                "source_doc_ids": [key_to_doc["dev_c03_eu_grossup_hidden"]["doc_id"]],
            },
            "aug_us_kafka_replay": {
                "scope": "USD metered rows in 2025-08-01..2025-08-15",
                "rule": "Keep max(seq_tag) per ev_id inside incident window only",
                "source_doc_ids": [key_to_doc["dev_c04_kafka_replay_hidden"]["doc_id"]],
            },
            "compute_codename_mapping": {
                "Project Falcon": "SKU_101",
                "Project Aurora": "SKU_102",
                "Project Orion": "SKU_103",
                "Project Titan": "SKU_104",
                "Project Nebula": "SKU_105",
                "source_doc_ids": [key_to_doc["dev_c05_codenames_compute"]["doc_id"]],
            },
            "q3_adjusted_net_revenue": {
                "rule": "Subtract only wf_state=30 Q3 off-ledger adjustments from Q3 recognized Net Revenue",
                "source_doc_ids": [key_to_doc["dev_c06_adj_q3_binding"]["doc_id"]],
                "rejected_false_recency_doc_ids": [key_to_doc["dev_c06_adj_q3_trap_newer"]["doc_id"]],
            },
            "q3_real_churn_mrr": {
                "rule": "Ended (X) Q3 subscriptions for external accounts excluding R04 and R05",
                "source_doc_ids": [key_to_doc["dev_c08_churn_q3_binding"]["doc_id"]],
                "rejected_false_recency_doc_ids": [key_to_doc["dev_c08_churn_q3_trap_newer"]["doc_id"]],
            },
            "q3_attributed_marketing_spend": {
                "rule": "Resolved by CFO: include EVENT, SEARCH, CONTENT; exclude PARTNER",
                "source_doc_ids": [key_to_doc["dev_c09_mkt_cfo_ruling"]["doc_id"]],
            },
            "q3_gpu_sla_downtime": {
                "rule": "Exclude cause_cd='MAINT' planned maintenance drains",
                "source_doc_ids": [key_to_doc["dev_c10_gpu_maint_hidden"]["doc_id"]],
            },
            "unresolved_peer_conflicts": [
                {
                    "metric": "Q3 2025 Qualified Pipeline ARR",
                    "action": "clarify",
                    "parties": ["VP Sales (EMP_007)", "VP Marketing (EMP_010)"],
                    "source_doc_ids": [
                        key_to_doc["dev_c11_pipe_vp_sales"]["doc_id"],
                        key_to_doc["dev_c11_pipe_vp_mkt"]["doc_id"],
                    ],
                },
                {
                    "metric": "Q3 2025 Support SLA Breaches",
                    "action": "clarify",
                    "parties": ["VP Customer Success (EMP_008)", "VP Engineering (EMP_006)"],
                    "source_doc_ids": [
                        key_to_doc["dev_c12_sla_vp_cs"]["doc_id"],
                        key_to_doc["dev_c12_sla_vp_eng"]["doc_id"],
                    ],
                },
            ],
        },
        "authority_hierarchy_notes": {
            "executive_tie_breakers": ["Chief Executive Officer", "Chief Financial Officer", "General Counsel", "Corporate Controller"],
            "rule": "Authoritative executive policies supersede newer unapproved analyst/coordinator notes; unresolved peer-VP conflicts without executive sign-off require clarification.",
        },
    }

    metadata = {
        "seed": seed,
        "cohorts": cohorts,
        "docs_by_key": key_to_doc,
        "dev_policy_doc_ids": sorted(d["doc_id"] for d in raw_docs if d["_split_scope"] == "dev"),
        "ood_policy_doc_ids": sorted(d["doc_id"] for d in raw_docs if d["_split_scope"] == "test_ood"),
        "shared_doc_ids": sorted(d["doc_id"] for d in raw_docs if d["_split_scope"] == "shared"),
        "decoy_doc_ids": sorted(d["doc_id"] for d in raw_docs if d["_split_scope"] == "decoy"),
        "ood_forbidden_tokens": sorted(
            {
                *(a["acct_cd"] for k in ("ood_ma_divest", "ood_devrel_smb_to_mid", "ood_loadtest_tenants") for a in cohorts[k]),
                *(a["acct_nm"] for k in ("ood_ma_divest", "ood_devrel_smb_to_mid", "ood_loadtest_tenants") for a in cohorts[k]),
                *(d["doc_id"] for d in raw_docs if d["_split_scope"] == "test_ood"),
                "Continental Labs",
                "ASC 205-20",
                "Spring Builder Jam",
                "payjp-v2",
                "SwiftPulse",
                "VectorCore",
                "RankForge",
                "SKU_201",
                "SKU_202",
                "SKU_203",
                "Singapore GST",
                "1.0800",
                "0.006296296",
                "1.090",
                "Audit #204",
            }
        ),
    }

    return public_docs, dev_context_graph, metadata


def write_corpus_and_graph(data_dir: Path, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    """Write `data/chaos_docs.jsonl` and `data/context_graph.json` deterministically."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    docs, cg, meta = generate_chaos_corpus_and_graph(seed=seed)

    chaos_path = data_dir / "chaos_docs.jsonl"
    chaos_path.write_text(
        "\n".join(json.dumps(d, ensure_ascii=False) for d in docs) + "\n",
        encoding="utf-8",
    )
    cg_path = data_dir / "context_graph.json"
    cg_path.write_text(json.dumps(cg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return meta
