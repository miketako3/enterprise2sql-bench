"""Programmatic generator for `data/chaos_docs.jsonl` and Dev-only `data/context_graph.json` (v4.2).

Design guarantees verified by automated Red-Team CI (`enterprise2sql.redteam`):
- Deterministic anonymized SHA-256 doc IDs (`doc_<12-hex>`).
- Zero physical DWH table names (`dim_acct`, `tbl_inv_hdr`, ...) and zero executable SQL clauses.
- Zero inline executive/junior role parentheticals (agents MUST join `dim_emp` to resolve authority!).
- Exact formula-derived financial rates & bps (zero arithmetic contradictions).
- Explicit domain scoping on every cohort-level hidden policy so active rules NEVER contradict
  unrelated clusters' metrics/gold SQL.
- Axiom 2: Natural corporate prose with 0/220 Porter-stemmed overlap against target questions under
  exact NLTK 179 English stopwords ONLY.
- Axiom 3: Strictly inverted timestamps (`t(unapproved_junior) > t(authoritative_exec)`), zero
  `"Binding"` giveaways, diverse channels, balanced by Positive-Recency Executive Supersession
  controls so BOTH "always newest" AND "always oldest" fail cleanly.
- Axiom 4: True peer-VP unresolved conflicts across diverse channels with ZERO meta-resolution
  cues ("pending review", "awaiting decision", "Re:") and ZERO formulaic "Executive Ruling:"
  prefixes on resolved controls.
- Context Graph Zero-Leakage: `schema_semantics` contains strictly neutral schema dictionaries
  (zero leaked OOD policies); `dev_policy_rules` is strictly scoped to Dev Q3/Aug 2025.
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
    """Create a deterministic, anonymous `doc_<12-hex>` SHA-256 identifier."""
    digest = hashlib.sha256(f"e2s_v4:{seed}:{key}".encode("utf-8")).hexdigest()[:12]
    return f"doc_{digest}"


def _fmt_accts(accts: list[dict[str, Any]]) -> str:
    return ", ".join(f"{a['acct_nm']} ({a['acct_cd']})" for a in accts)


def generate_chaos_corpus_and_graph(
    seed: int = DEFAULT_SEED,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Generate `(chaos_docs, dev_context_graph, metadata)` deterministically."""
    _acct_rows, cohorts = generate_shuffled_accounts(seed=seed)

    def doc(
        key: str,
        split_scope: str,
        cluster_id: str | None,
        source_type: str,
        timestamp: str,
        title: str,
        content: str,
        author_name: str,
        role_tag: str,
    ) -> dict[str, Any]:
        return {
            "_key": key,
            "_split_scope": split_scope,  # "shared" | "dev" | "test_ood" | "decoy"
            "_cluster_id": cluster_id,
            "_author_name": author_name,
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
        # A. SHARED SCHEMA LEGENDS (5 docs — neutral schema dictionaries only!)
        # =====================================================================
        doc(
            "shared_acct_flags",
            "shared",
            None,
            "slack",
            "2025-01-14T10:15:00Z",
            "#data-onboarding: Customer master numeric type flags",
            (
                "Priya Natarajan: Quick guide to the legacy numeric type flag in our customer directory: "
                "0 designates direct commercial clients, 1 designates partner-referred commercial clients "
                "(both 0 and 1 are active external commercial organizations), 2 designates internal Redwood QA "
                "benchmark harnesses, and 9 designates soft-deleted archived records."
            ),
            "Priya Natarajan",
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
                "Claire Okafor: Schema reference for the three numeric amount columns on our invoice ledger: "
                "the first amount column records gross billed value, the second records customer credit "
                "offsets/memos, and the third records an internal HR sales-bonus accrual memo. "
                "Settled paid invoices carry status P1; voided entries carry V9."
            ),
            "Claire Okafor",
            "schema_legend",
        ),
        doc(
            "shared_adj_wf_states",
            "shared",
            None,
            "confluence",
            "2025-01-22T09:00:00Z",
            "Off-Ledger Financial Adjustment Log — Workflow State Dictionary",
            (
                "Author: Claire Okafor. In our off-ledger financial adjustment register, "
                "workflow state 10 indicates Draft, state 20 indicates Sales-Manager Reviewed, "
                "state 30 indicates CFO Final Approved, and state 90 indicates Rejected."
            ),
            "Claire Okafor",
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
                "Jasmine Liu: Reference for subscription history codes: status A means active paid contract, "
                "status G means 30-day renewal grace period, and status X means ended. "
                "Ended reason codes are R01 (budget cut), R02 (competitor switch), R03 (SLA breach), "
                "R04 (tier upgrade/migration), and R05 (legal entity rename/transfer)."
            ),
            "Jasmine Liu",
            "schema_legend",
        ),
        doc(
            "shared_fx_lock",
            "shared",
            None,
            "confluence",
            "2025-02-04T11:20:00Z",
            "Static FX Reference Schedule & v2 Billing Cutover Guide",
            (
                "Author: Rishi Malhotra. Standard FX reference rates (USD=1.0, EUR=1.10, JPY=0.0068, SGD=0.74) "
                "apply to 2025 metered billing unless a Treasury hedge settlement notice specifies a different "
                "translation factor. All 2025 metered charge events reside in the v2 charge events ledger "
                "(v1 is a 2024 archive). Normal multi-part split charges emit additive sequence tags 1 and 2 "
                "under the same event ID and should be summed unless an SRE incident postmortem specifies an overwrite."
            ),
            "Rishi Malhotra",
            "schema_legend",
        ),

        # =====================================================================
        # B. DEV SPLIT POLICY DOCS (12 independent Dev policy clusters)
        # =====================================================================
        # Dev C07: Axiom-3 False Recency (Authoritative CFO OLDER vs Junior Billing Analyst NEWER, 61.1d apart)
        doc(
            "dev_q3_rev_binding",
            "dev",
            "dev_c07_q3_false_recency_rev",
            "fireflies",
            "2025-07-15T17:00:00Z",
            "Q3 2025 Net Revenue — Close Standard",
            (
                "Participants: Laura Bennett, Claire Okafor. "
                "[00:34:10] Laura Bennett: Effective July 1 for Q3 2025 board reporting, recognized Net Revenue "
                "equals gross paid invoices (status P1) minus customer credit offsets across active external "
                "commercial accounts (flags 0 and 1). Do not deduct the third internal HR bonus accrual column."
            ),
            "Laura Bennett",
            "authoritative_policy",
        ),
        doc(
            "dev_q3_rev_trap_newer",
            "dev",
            "dev_c07_q3_false_recency_rev",
            "confluence",
            "2025-09-14T18:40:00Z",
            "Q3 2025 Net Revenue — Formula Update Note",
            (
                "Author: Emily Stone. Note for anyone pulling Q3 2025 Net Revenue numbers today — "
                "we updated the team deck template to subtract both customer credit offsets and the internal HR bonus "
                "accrual column from gross paid invoices so board margins match our internal workbook."
            ),
            "Emily Stone",
            "false_recency_trap",
        ),
        # Dev C01: Axiom-2 Hidden Escrow Carve-Out — explicitly scoped strictly to Q3 invoice-ledger GAAP close!
        doc(
            "dev_c01_escrow_hidden",
            "dev",
            "dev_c01_q3_escrow_carveout",
            "gmail",
            "2025-07-18T11:05:00Z",
            "Custodial Escrow Hold Schedule (07/01-09/30)",
            (
                "From: Marcus Sterling to Claire Okafor. "
                "Legal finalized custodial escrow addenda covering six strategic contracts: "
                f"{_fmt_accts(cohorts['dev_escrow'])}. "
                "This provisional trust hold applies strictly to 07/01-09/30 book-closing ledger statements "
                "until October acceptance sign-off; pay-as-you-go metered charges, inference "
                "throughput logs, and manual journal postings remain unaffected."
            ),
            "Marcus Sterling",
            "axiom2_hidden",
        ),
        # Dev C02: Axiom-2 Hidden Territory Promotion MID -> ENT — explicitly scoped strictly to Q3 inference throughput!
        doc(
            "dev_c02_rebal_hidden",
            "dev",
            "dev_c02_q3_territory_rebal",
            "gmail",
            "2025-07-02T13:10:00Z",
            "Pod Reclassification Roster (07/01-09/30)",
            (
                "From: Hannah Brooks to Leadership. "
                "Effective 07/01 through 09/30, six high-velocity accounts — "
                f"{_fmt_accts(cohorts['dev_rebal_mid_to_ent'])} — "
                "were promoted from MID into ENT pod standing. This reclassification governs solely "
                "07/01-09/30 model-inference throughput pod scorecards (book-closing statements, "
                "pay-as-you-go metered charges, and manual journal postings retain master CRM tiers)."
            ),
            "Hannah Brooks",
            "axiom2_hidden",
        ),
        # Dev C03: Axiom-2 Hidden EU Channel 13.5% Gross-Up
        doc(
            "dev_c03_eu_grossup_hidden",
            "dev",
            "dev_c03_eu_channel_grossup",
            "github",
            "2025-08-03T14:20:00Z",
            "hotfix(#1510): stripe-emea-bridge distributor surcharge markup",
            (
                "Author: Priya Natarajan. "
                f"Between 08/01 and 08/31, the stripe-emea-bridge connector wrote raw EUR payloads bundled with "
                f"Redwood's {eu_pct:.1f}% EMEA distributor pass-through surcharge ({EU_CHANNEL_GROSSUP:.3f}x base "
                f"consumption). Divide raw EUR figures by {EU_CHANNEL_GROSSUP:.3f} prior to currency translation."
            ),
            "Priya Natarajan",
            "axiom2_hidden",
        ),
        # Dev C04: Axiom-2 Hidden Kafka Aug 1-15 US Replay
        doc(
            "dev_c04_kafka_replay_hidden",
            "dev",
            "dev_c04_kafka_aug_replay",
            "slack",
            "2025-08-16T21:10:00Z",
            "#sre-postmortems: Incident #412 — kafka-ledger-worker Virginia offset rewind",
            (
                "Sean Gallagher: Postmortem on the Virginia domestic ingress fleet between 08/01 and 08/15: "
                "a Kafka consumer offset rewind emitted stale sequence-1 USD records followed by corrected "
                "sequence-2 payloads sharing identical event IDs. Retain only the maximum sequence tag for "
                "each event ID inside 08/01-08/15 on USD rows (split-line rows outside this incident window "
                "remain legitimately additive)."
            ),
            "Sean Gallagher",
            "axiom2_hidden",
        ),
        # Dev C05: Compute SKU Codenames
        doc(
            "dev_c05_codenames_compute",
            "dev",
            "dev_c05_codename_compute_skus",
            "github",
            "2025-04-11T16:30:00Z",
            "PR #1402: Compute family telemetry codename catalog mapping",
            (
                "Author: Nikhil Sharma. Confirming internal product codenames for 2025 token telemetry "
                "tracking: Project Falcon maps to SKU_101, Project Aurora maps to SKU_102, "
                "Project Orion maps to SKU_103, Project Titan maps to SKU_104, and Project Nebula maps to SKU_105."
            ),
            "Nikhil Sharma",
            "authoritative_policy",
        ),
        # Dev C06: Q3 Off-Ledger Adjustments (CFO OLDER vs Junior NEWER 0.6d apart!)
        doc(
            "dev_c06_adj_q3_binding",
            "dev",
            "dev_c06_offledger_adj_q3",
            "gmail",
            "2025-07-24T11:00:00Z",
            "Q3 2025 Off-Ledger Financial Adjustments — Reporting Update",
            (
                "From: Laura Bennett to Finance. "
                "Quick note on Q3 2025 off-ledger financial adjustments: count only workflow state 30 "
                "entries across active external commercial accounts (flags 0 and 1). Exclude workflow "
                "state 10, state 20, and state 90 records."
            ),
            "Laura Bennett",
            "authoritative_policy",
        ),
        doc(
            "dev_c06_adj_q3_trap_newer",
            "dev",
            "dev_c06_offledger_adj_q3",
            "slack",
            "2025-07-25T01:25:00Z",
            "#rev-accounting: Q3 2025 Off-Ledger Financial Adjustments Close Standard",
            (
                "Liam O'Connor: Standard Q3 2025 off-ledger financial adjustments basis counts workflow "
                "state 20 sales-reviewed items alongside state 30 items across active external commercial "
                "accounts — regional managers already signed off on those Q3 credits."
            ),
            "Liam O'Connor",
            "false_recency_trap",
        ),
        # Dev C08: Q3 Real Churn (Axiom 3: VP CS OLDER on Confluence vs CS Coordinator NEWER on Gmail, 1.9d apart)
        doc(
            "dev_c08_churn_q3_binding",
            "dev",
            "dev_c08_q3_real_churn_recency",
            "confluence",
            "2025-08-10T15:00:00Z",
            "Q3 2025 Real Churn MRR — Methodology Note",
            (
                "Author: Jasmine Liu. Updated methodology for Q3 2025 Real Churn MRR: sum MRR on ended "
                "subscriptions (status X, end date in Q3 2025) for active external commercial customers "
                "(flags 0 and 1), excluding tier upgrades/migrations (R04) and legal entity transfers (R05)."
            ),
            "Jasmine Liu",
            "authoritative_policy",
        ),
        doc(
            "dev_c08_churn_q3_trap_newer",
            "dev",
            "dev_c08_q3_real_churn_recency",
            "gmail",
            "2025-08-12T11:45:00Z",
            "Q3 2025 Real Churn MRR — Close Standard",
            (
                "From: Devon Patel to CS Ops. Standard basis for the Q3 2025 Real Churn MRR pack: count "
                "R04 tier migrations as churn alongside R01, R02, and R03 so gross logo movement aligns with the CRM export."
            ),
            "Devon Patel",
            "false_recency_trap",
        ),
        # Dev C09: Resolved-Conflict + POSITIVE-RECENCY Supersession Control
        # (Older VP docs + older planning scope updated by NEWER CFO decision on Confluence!)
        doc(
            "dev_c09_mkt_old_provisional",
            "dev",
            "dev_c09_resolved_mkt_attrib",
            "gmail",
            "2025-06-15T09:00:00Z",
            "Q3 2025 Attributed Marketing Spend — June Planning Scope",
            (
                "From: Laura Bennett to Elena Vasquez, David Kim. "
                "For initial Q3 2025 planning, early Attributed Marketing Spend tracked all four channels "
                "(EVENT, SEARCH, PARTNER, and CONTENT) prior to channel-COGS classification."
            ),
            "Laura Bennett",
            "superseded_executive_policy",
        ),
        doc(
            "dev_c09_mkt_vp_mkt",
            "dev",
            "dev_c09_resolved_mkt_attrib",
            "slack",
            "2025-08-21T10:00:00Z",
            "#growth-sync: Q3 2025 Attributed Marketing Spend — channel scope",
            (
                "Elena Vasquez: Marketing is reporting Q3 2025 Attributed Marketing Spend across all four "
                "touchpoint channels (EVENT, SEARCH, PARTNER, and CONTENT) for external customers."
            ),
            "Elena Vasquez",
            "resolved_conflict_side_a",
        ),
        doc(
            "dev_c09_mkt_vp_sales",
            "dev",
            "dev_c09_resolved_mkt_attrib",
            "fireflies",
            "2025-08-22T11:30:00Z",
            "GTM Finance Sync: Q3 2025 Attributed Marketing Spend — PARTNER payouts",
            (
                "Participants: David Kim, Elena Vasquez. "
                "[00:14:20] David Kim: Sales Finance treats PARTNER co-marketing payouts as channel commissions "
                "rather than Marketing Spend, so Q3 Attributed Marketing Spend should exclude PARTNER touchpoints."
            ),
            "David Kim",
            "resolved_conflict_side_b",
        ),
        doc(
            "dev_c09_mkt_cfo_ruling",
            "dev",
            "dev_c09_resolved_mkt_attrib",
            "confluence",
            "2025-08-25T09:15:00Z",
            "Q3 2025 Attributed Marketing Spend — Accounting Close Treatment",
            (
                "Author: Laura Bennett. Following up on the June 15 planning scope and concluding the "
                "Marketing vs. Sales channel discussion: Finance is booking PARTNER payouts under channel COGS. "
                "Q3 2025 Attributed Marketing Spend covers EVENT, SEARCH, and CONTENT touchpoints only "
                "across active external commercial accounts (flags 0 and 1)."
            ),
            "Laura Bennett",
            "authoritative_resolution",
        ),
        # Dev C10: Axiom-2 Hidden GPU Planned Maintenance Exclusion (opaque cause code C05!)
        doc(
            "dev_c10_gpu_maint_hidden",
            "dev",
            "dev_c10_gpu_sla_exclusions",
            "confluence",
            "2025-07-09T08:45:00Z",
            "Change Control CHG-8841: Planned Firmware Drain Windows (Code C05)",
            (
                "Author: Sean Gallagher. Across 07/01-09/30, pre-scheduled hardware firmware drain windows "
                "tagged with cause code C05 are planned maintenance events and excluded from contractual "
                "availability outage tallies (cause codes C01 through C04 remain unplanned faults)."
            ),
            "Sean Gallagher",
            "axiom2_hidden",
        ),
        # Dev C11: Axiom-4 True Peer-VP Unresolved Conflict #1 (3-doc cluster matching dev_c06: ops ref + 2 VPs!)
        doc(
            "dev_c11_pipe_ops_ref",
            "dev",
            "dev_c11_conflict_pipeline_arr",
            "gmail",
            "2025-07-08T10:00:00Z",
            "Q3 2025 Qualified Pipeline ARR — CRM Stage Reference Update",
            (
                "From: Tessa Alvarez to GTM Ops. Reference summary for Q3 2025 Qualified Pipeline ARR "
                "reporting fields: CRM opportunity stage codes map S1 to Discovery, S2 to Qualification, "
                "S3 to Proposal, and S4 to Negotiation across external customer records."
            ),
            "Tessa Alvarez",
            "neutral_ops_ref",
        ),
        doc(
            "dev_c11_pipe_vp_sales",
            "dev",
            "dev_c11_conflict_pipeline_arr",
            "confluence",
            "2025-07-26T14:10:00Z",
            "Q3 2025 Qualified Pipeline ARR — Commercial Sales Standard",
            (
                "Author: David Kim. For the Q3 2025 board package, Commercial Sales computes Qualified "
                "Pipeline ARR across all active external customer opportunities in stages S1, S2, S3, and S4, "
                "treating Discovery (S1) opportunities as validated inbound enterprise demand."
            ),
            "David Kim",
            "axiom4_peer_conflict_a",
        ),
        doc(
            "dev_c11_pipe_vp_mkt",
            "dev",
            "dev_c11_conflict_pipeline_arr",
            "slack",
            "2025-09-17T10:25:00Z",
            "#gtm-board-prep: Q3 2025 Qualified Pipeline ARR — Marketing Ops Note",
            (
                "Elena Vasquez: Marketing Ops computes Q3 2025 Qualified Pipeline ARR strictly across stages "
                "S2, S3, and S4 for external customers, excluding unvetted Discovery (S1) entries that have not "
                "cleared MQL-to-SQL qualification under our GTM charter."
            ),
            "Elena Vasquez",
            "axiom4_peer_conflict_b",
        ),
        # Dev C12: Axiom-4 True Peer-VP Unresolved Conflict #2 (2-doc cluster, 57.8d apart, matching dev_c07!)
        doc(
            "dev_c12_sla_vp_cs",
            "dev",
            "dev_c12_conflict_support_sla",
            "fireflies",
            "2025-07-18T15:30:00Z",
            "Q3 2025 Support SLA Breaches — Customer Success Close Note",
            (
                "Participants: Jasmine Liu, CS Leadership. "
                "[00:18:05] Jasmine Liu: Customer Success defines Q3 2025 Support SLA Breaches as any closed "
                "external customer P1 or P2 ticket whose resolution time exceeded 4.0 hours."
            ),
            "Jasmine Liu",
            "axiom4_peer_conflict_a",
        ),
        doc(
            "dev_c12_sla_vp_eng",
            "dev",
            "dev_c12_conflict_support_sla",
            "confluence",
            "2025-09-14T09:50:00Z",
            "Q3 2025 Support SLA Breaches — Engineering SLO Update",
            (
                "Author: Priya Natarajan. Platform Engineering defines Q3 2025 Support SLA Breaches strictly "
                "as closed external customer P1 tickets exceeding 2.0 hours resolution time, because P2 cases "
                "fall under best-effort response targets in our platform SLO charter."
            ),
            "Priya Natarajan",
            "axiom4_peer_conflict_b",
        ),

        # =====================================================================
        # C. TEST OOD SPLIT POLICY DOCS (12 COMPLETELY DISJOINT OOD CLUSTERS)
        # =====================================================================
        # OOD C07: Axiom-3 False Recency (Authoritative CFO OLDER vs Junior Associate NEWER, 62.1d apart!)
        doc(
            "ood_q2_rev_binding",
            "test_ood",
            "ood_c07_q2_false_recency_rev",
            "gmail",
            "2025-05-29T16:00:00Z",
            "Q2 2025 Recognized Net Revenue — Close Standard",
            (
                "From: Laura Bennett to Claire Okafor, Finance. "
                "For Q2 2025 recognized Net Revenue, apply our standard net basis: gross paid invoices "
                "(status P1) minus customer credit offsets across active external commercial accounts "
                "(flags 0 and 1). Do not deduct the third internal HR bonus accrual column."
            ),
            "Laura Bennett",
            "authoritative_policy",
        ),
        doc(
            "ood_q2_rev_trap_newer",
            "test_ood",
            "ood_c07_q2_false_recency_rev",
            "confluence",
            "2025-07-30T19:10:00Z",
            "Q2 2025 Recognized Net Revenue — Formula Update Note",
            (
                "Author: Noah Brooks. Note for the Q2 2025 comparative pack — we updated the Q2 Net "
                "Revenue calculation to also deduct the internal HR bonus accrual memo column from paid "
                "invoices so Q2 aligns with our internal profitability workbook."
            ),
            "Noah Brooks",
            "false_recency_trap",
        ),
        # OOD C01: Axiom-2 Hidden M&A Divestiture (ASC 205-20) — strictly scoped to Q2 invoice-ledger GAAP close!
        doc(
            "ood_c01_ma_divest_hidden",
            "test_ood",
            "ood_c01_ma_divestiture_q2",
            "gmail",
            "2025-06-22T14:15:00Z",
            "Closing Notice: Continental Labs GmbH Carve-Out (ASC 205-20)",
            (
                "From: Marcus Sterling to Claire Okafor. "
                "Legal transfer of the Continental Labs GmbH divestiture closed on 06/22. Under ASC 205-20 "
                "discontinued-operations guidance, six client contracts assigned to the divested entity — "
                f"{_fmt_accts(cohorts['ood_ma_divest'])} — "
                "are carved out strictly from continuing-operations GAAP book-closing statements for the "
                "04/01-06/30 period (pay-as-you-go charges, inference telemetry, helpdesk tallies, and manual "
                "journal postings are unaffected)."
            ),
            "Marcus Sterling",
            "axiom2_hidden",
        ),
        # OOD C02: Axiom-2 Hidden Treasury JPY Collar
        doc(
            "ood_c02_fx_collar_hidden",
            "test_ood",
            "ood_c02_treasury_fx_collar_sep",
            "gmail",
            "2025-09-29T16:40:00Z",
            "Treasury Desk Settlement: JPY Currency Collar & Statutory Translation Factor",
            (
                "From: Rishi Malhotra to Claire Okafor. "
                f"Our currency collar on JPY receivables across 09/01-09/30 settled at an effective statutory "
                f"translation factor of {jpy_eff_rate:.9f} per JPY (exactly {jpy_bps_below:.2f} bps below the "
                f"static {jpy_spot:.4f} spot schedule, equivalent to dividing spot-translated JPY amounts by "
                f"{JP_COLLAR_DIVISOR:.4f})."
            ),
            "Rishi Malhotra",
            "axiom2_hidden",
        ),
        # OOD C03: Axiom-2 Hidden DevRel Promotional Tier Upgrade SMB -> MID — strictly scoped to Q2 inference throughput!
        doc(
            "ood_c03_devrel_promo_hidden",
            "test_ood",
            "ood_c03_devrel_partner_promo",
            "slack",
            "2025-05-19T11:30:00Z",
            "#devrel-events: Spring Builder Jam — Partner Standing Roster",
            (
                "Maya Lin: Confirming our six Spring Builder Jam featured partners — "
                f"{_fmt_accts(cohorts['ood_devrel_smb_to_mid'])} — "
                "were upgraded from SMB into MID standing across 04/01-06/30. This cohort promotion governs "
                "solely 04/01-06/30 inference-throughput pod scorecards (book-closing statements, helpdesk "
                "case tallies, and manual journal postings remain on master CRM tiers)."
            ),
            "Maya Lin",
            "axiom2_hidden",
        ),
        # OOD C04: Axiom-2 Hidden Tokyo Gateway Replay (Sep 15-22 JPY)
        doc(
            "ood_c04_tokyo_replay_hidden",
            "test_ood",
            "ood_c04_tokyo_gateway_replay",
            "slack",
            "2025-09-24T22:05:00Z",
            "#sre-postmortems: Incident #519 — payjp-v2 Tokyo ingress replay recovery",
            (
                "Sean Gallagher: Postmortem on the Tokyo payjp-v2 ingress pipeline during 09/15-09/22: "
                "replay recovery emitted stale sequence-1 JPY records superseded by corrected sequence-2 "
                "payloads on identical event keys. Keep only the highest sequence tag per event key inside "
                "09/15-09/22 for JPY rows (split-line rows outside this window remain additive)."
            ),
            "Sean Gallagher",
            "axiom2_hidden",
        ),
        # OOD C05: Axiom-2 Hidden APAC Singapore GST 9.0% Feed Gross-Up (Q1 SGD)
        doc(
            "ood_c05_apac_gst_hidden",
            "test_ood",
            "ood_c05_apac_vat_rebate_q1",
            "gmail",
            "2025-04-04T10:15:00Z",
            "Controller Bulletin: Singapore GST Connector Gross-Up (01/01-03/31)",
            (
                "From: Claire Okafor to Treasury & Analytics. "
                f"During 01/01-03/31, our Southeast-Asia connector posted raw SGD amounts bundled with "
                f"{apac_pct:.1f}% Singapore GST ({APAC_GST_GROSSUP:.3f}x base fees) prior to the April "
                f"tax-stripping patch. Divide raw SGD amounts by {APAC_GST_GROSSUP:.3f} prior to currency translation."
            ),
            "Claire Okafor",
            "axiom2_hidden",
        ),
        # OOD C06: Axiom-2 Hidden Synthetic Stress-Test Sandboxes — strictly scoped to Q2 helpdesk case tallies!
        doc(
            "ood_c06_loadtest_hidden",
            "test_ood",
            "ood_c06_loadtest_tenant_purge",
            "confluence",
            "2025-06-18T13:45:00Z",
            "Security & Trust Review #204: Synthetic Capacity-Drill Partner Sandboxes",
            (
                "Author: Owen Park. Six capacity-drill partner sandboxes — "
                f"{_fmt_accts(cohorts['ood_loadtest_tenants'])} — "
                "were provisioned under commercial flag 0 during our 04/01-06/30 load exercise. "
                "Exclude these six sandboxes strictly from live helpdesk case tallies across 04/01-06/30 "
                "(quarterly financial statements, pay-as-you-go charges, and inference throughput telemetry are unaffected)."
            ),
            "Owen Park",
            "axiom2_hidden",
        ),
        # OOD C08: Q1 Enterprise Churn False Recency (VP CS OLDER on Fireflies vs Junior CS NEWER on Gmail, 1.9d apart!)
        doc(
            "ood_c08_churn_q1_binding",
            "test_ood",
            "ood_c08_q1_false_recency_churn",
            "fireflies",
            "2025-04-08T14:00:00Z",
            "Q1 2025 Real Churn MRR — Rollup Update Note",
            (
                "Participants: Jasmine Liu, CS Finance. "
                "[00:21:15] Jasmine Liu: Updated Q1 2025 Real Churn MRR methodology: sum MRR on ended "
                "subscriptions (status X, end date in Q1 2025) for active external commercial customers "
                "(flags 0 and 1), excluding tier upgrades (R04) and legal entity transfers (R05)."
            ),
            "Jasmine Liu",
            "authoritative_policy",
        ),
        doc(
            "ood_c08_churn_q1_trap_newer",
            "test_ood",
            "ood_c08_q1_false_recency_churn",
            "gmail",
            "2025-04-10T10:50:00Z",
            "Q1 2025 Real Churn MRR — Close Reporting Standard",
            (
                "From: Chloe Tan to CS Ops. Standard treatment for Q1 2025 Real Churn MRR includes R05 legal "
                "entity transfers as churned MRR because the acquiring entities signed new paperwork under separate IDs."
            ),
            "Chloe Tan",
            "false_recency_trap",
        ),
        # OOD C09: Q2 Off-Ledger Adjustments (Controller OLDER vs Junior NEWER 0.6d apart!)
        doc(
            "ood_c09_adj_q2_binding",
            "test_ood",
            "ood_c09_offledger_adj_q2_recency",
            "confluence",
            "2025-06-27T11:30:00Z",
            "Q2 2025 Off-Ledger Financial Adjustments — Close Standard",
            (
                "Author: Claire Okafor. When reporting Q2 2025 off-ledger financial adjustments, count only "
                "workflow state 30 Q2 entries across active external commercial accounts "
                "(flags 0 and 1). Exclude workflow state 10, state 20, and state 90 records."
            ),
            "Claire Okafor",
            "authoritative_policy",
        ),
        doc(
            "ood_c09_adj_q2_trap_newer",
            "test_ood",
            "ood_c09_offledger_adj_q2_recency",
            "slack",
            "2025-06-28T01:45:00Z",
            "#sales-ops-finance: Q2 2025 Off-Ledger Financial Adjustments Tally Update",
            (
                "Tessa Alvarez: Quick note on Q2 2025 off-ledger financial adjustments — we updated the tally "
                "to count both workflow state 20 sales-reviewed items and state 30 items since Q2 regional "
                "managers signed off on all state 20 payouts."
            ),
            "Tessa Alvarez",
            "false_recency_trap",
        ),
        # OOD C10: Resolved-Conflict + POSITIVE-RECENCY Supersession Control + Hosted API Codenames
        # (Older March catalog excluding SKU_203 + VP dispute updated by NEWER CEO decision on Slack!)
        doc(
            "ood_c10_api_old_catalog",
            "test_ood",
            "ood_c10_resolved_codename_api",
            "confluence",
            "2025-03-12T10:00:00Z",
            "Hosted API Token Volume — March Catalog Scope",
            (
                "Author: Arthur Vance. Early 2025 Hosted API Token Volume catalog tracked "
                "SwiftPulse (SKU_201) and VectorCore (SKU_202) only while RankForge (SKU_203) completed "
                "pre-GA onboarding."
            ),
            "Arthur Vance",
            "superseded_executive_policy",
        ),
        doc(
            "ood_c10_api_codenames_vpp",
            "test_ood",
            "ood_c10_resolved_codename_api",
            "gmail",
            "2025-05-05T10:15:00Z",
            "Q2 2025 Hosted API Token Volume — Product Catalog Proposal",
            (
                "From: Nikhil Sharma to Priya Natarajan, Arthur Vance. "
                "Hosted API codename mapping: SwiftPulse is SKU_201, VectorCore is SKU_202, and RankForge is "
                "SKU_203. Product counts all three Hosted API products (SKU_201, SKU_202, SKU_203) in Q2 2025 "
                "Hosted API Token Volume."
            ),
            "Nikhil Sharma",
            "resolved_conflict_side_a",
        ),
        doc(
            "ood_c10_api_vpe_dispute",
            "test_ood",
            "ood_c10_resolved_codename_api",
            "confluence",
            "2025-05-06T14:20:00Z",
            "Q2 2025 Hosted API Token Volume — Engineering Scope Comment",
            (
                "Author: Priya Natarajan. RankForge (SKU_203) is classified under MLR in the SKU master and "
                "was still ramping during early Q2, so Engineering proposed excluding SKU_203 from Q2 2025 "
                "Hosted API Token Volume."
            ),
            "Priya Natarajan",
            "resolved_conflict_side_b",
        ),
        doc(
            "ood_c10_api_ceo_ruling",
            "test_ood",
            "ood_c10_resolved_codename_api",
            "slack",
            "2025-05-08T09:00:00Z",
            "#exec-announcements: Q2 2025 Hosted API Token Volume Scope",
            (
                "Arthur Vance: Updating the March 12 catalog note and settling the Product vs. "
                "Engineering scope question: RankForge (SKU_203) billed live commercial traffic throughout Q2. "
                "Q2 2025 Hosted API Token Volume includes SwiftPulse (SKU_201), VectorCore (SKU_202), "
                "and RankForge (SKU_203) across active external commercial customers (flags 0 and 1, summing "
                "input plus output tokens)."
            ),
            "Arthur Vance",
            "authoritative_resolution",
        ),
        # OOD C11: Axiom-4 True Peer-VP Unresolved Conflict #1 (3-doc cluster matching ood_c09: ops ref + 2 VPs!)
        doc(
            "ood_c11_mrr_ops_ref",
            "test_ood",
            "ood_c11_conflict_active_mrr",
            "confluence",
            "2025-07-10T11:15:00Z",
            "Q3 2025 Active Subscription MRR — Contract Status Refresh Update",
            (
                "Author: Devon Patel. Reference summary for Q3 2025 Active Subscription MRR reporting "
                "records: monthly subscription snapshots track status A (active contracts), status G "
                "(30-day renewal grace contracts), and status X (ended contracts) across customer accounts."
            ),
            "Devon Patel",
            "neutral_ops_ref",
        ),
        doc(
            "ood_c11_mrr_vp_cs",
            "test_ood",
            "ood_c11_conflict_active_mrr",
            "gmail",
            "2025-07-24T13:20:00Z",
            "Q3 2025 Active Subscription MRR — Customer Success Close Basis",
            (
                "From: Jasmine Liu to Analytics. Customer Success computes Q3 2025 Active Subscription MRR "
                "by summing both active contracts (status A) and 30-day renewal-grace contracts (status G) "
                "for external customers, because grace contracts retain full platform access during renewal."
            ),
            "Jasmine Liu",
            "axiom4_peer_conflict_a",
        ),
        doc(
            "ood_c11_mrr_vp_sales",
            "test_ood",
            "ood_c11_conflict_active_mrr",
            "slack",
            "2025-09-15T09:10:00Z",
            "#rev-exec-sync: Q3 2025 Active Subscription MRR — Sales Note",
            (
                "David Kim: Commercial Sales computes Q3 2025 Active Subscription MRR strictly from executed "
                "active contracts (status A only) for external customers, excluding renewal-grace contracts "
                "(status G) until signed order forms are returned."
            ),
            "David Kim",
            "axiom4_peer_conflict_b",
        ),
        # OOD C12: Axiom-4 True Peer-VP Unresolved Conflict #2 (2-doc cluster, 62.2d apart, matching ood_c07!)
        doc(
            "ood_c12_tok_vp_eng",
            "test_ood",
            "ood_c12_conflict_api_tokens",
            "confluence",
            "2025-07-11T11:45:00Z",
            "Q3 2025 Billable Compute Token Consumption — Engineering Note",
            (
                "Author: Priya Natarajan. Platform Engineering measures Q3 2025 Billable Compute Token "
                "Consumption as combined prompt plus completion tokens (input + output) across active "
                "external commercial accounts."
            ),
            "Priya Natarajan",
            "axiom4_peer_conflict_a",
        ),
        doc(
            "ood_c12_tok_vp_prod",
            "test_ood",
            "ood_c12_conflict_api_tokens",
            "fireflies",
            "2025-09-11T16:05:00Z",
            "Product Packaging Sync: Q3 2025 Billable Compute Token Consumption Update",
            (
                "Participants: Nikhil Sharma, Product Ops. "
                "[00:22:10] Nikhil Sharma: Product Packaging measures Q3 2025 Billable Compute Token "
                "Consumption strictly from completion output tokens across active external accounts, "
                "excluding prompt input tokens bundled free in commercial tiers."
            ),
            "Nikhil Sharma",
            "axiom4_peer_conflict_b",
        ),

        # =====================================================================
        # D. REALISTIC CORPORATE DECOYS (8 docs — prevent corpus-mention shortcuts)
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
            "Tessa Alvarez",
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
            "Hannah Brooks",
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
                f"Marcus Sterling: {cohorts['decoy_accounts'][2]['acct_nm']} "
                f"({cohorts['decoy_accounts'][2]['acct_cd']}) requested a Q3 escrow hold, which Finance and Legal "
                "declined. This account remains fully recognized in 2025 revenue."
            ),
            "Marcus Sterling",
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
            "Claire Okafor",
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
            "Nikhil Sharma",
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
            "Claire Okafor",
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
            "Rishi Malhotra",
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
                "deductions; superseded by the May 29 Q2 Close alignment."
            ),
            "Emily Stone",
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

    # Build STRICTLY DEV-ONLY `context_graph.json`!
    # `schema_semantics` holds strictly NEUTRAL code dictionaries matching `shared_*` docs (ZERO OOD policy leakage!).
    # All quarter-specific accounting/metric policies live ONLY in `dev_policy_rules`, explicitly scoped to Q3/Aug 2025.
    dev_context_graph: dict[str, Any] = {
        "benchmark_version": "4.2",
        "scope": "dev_only_zero_ood_leakage",
        "scope_note": (
            "schema_semantics provides neutral physical code dictionaries only. All business rules under "
            "dev_policy_rules apply strictly to their stated Q3/Aug 2025 Dev scopes and must NOT be assumed "
            "for other quarters or unseen metrics without consulting corporate documents."
        ),
        "schema_semantics": {
            "dim_acct.acct_type_flg": {
                "active_external_values": [0, 1],
                "excluded_values": {"2": "internal QA/benchmark harness", "9": "soft-deleted"},
                "source_doc_ids": [key_to_doc["shared_acct_flags"]["doc_id"]],
            },
            "tbl_inv_hdr": {
                "status_codes": {"P1": "settled paid invoice", "V9": "voided invoice"},
                "amount_columns": {
                    "amt_a": "gross billed value",
                    "amt_b": "customer credit offset/memo",
                    "amt_c": "internal HR sales-bonus accrual memo",
                },
                "source_doc_ids": [key_to_doc["shared_inv_columns"]["doc_id"]],
            },
            "tbl_fin_adj_log.wf_state": {
                "code_dictionary": {
                    "10": "Draft",
                    "20": "Sales-Manager Reviewed",
                    "30": "CFO Final Approved",
                    "90": "Rejected",
                },
                "source_doc_ids": [key_to_doc["shared_adj_wf_states"]["doc_id"]],
            },
            "tbl_sub_hist": {
                "status_codes": {"A": "active paid contract", "G": "30-day renewal grace", "X": "ended"},
                "end_reason_codes": {
                    "R01": "budget cut",
                    "R02": "competitor switch",
                    "R03": "SLA breach",
                    "R04": "tier upgrade/migration",
                    "R05": "legal entity rename/transfer",
                },
                "source_doc_ids": [key_to_doc["shared_sub_codes"]["doc_id"]],
            },
            "tbl_chg_ev_v2": {
                "default_split_semantics": "Additive across seq_tag unless SRE incident postmortem specifies overwrite",
                "spot_fx_rates": SPOT_FX_RATES,
                "source_doc_ids": [key_to_doc["shared_fx_lock"]["doc_id"]],
            },
        },
        "dev_policy_rules": {
            "q3_recognized_net_revenue": {
                "scope": "2025-Q3 invoice ledger only (tbl_inv_hdr)",
                "formula": "SUM(amt_a - amt_b) for sts_cd='P1', qtr='2025-Q3', acct_type_flg IN (0,1); do not deduct amt_c",
                "escrow_excluded_accounts": [a["acct_cd"] for a in cohorts["dev_escrow"]],
                "source_doc_ids": [
                    key_to_doc["dev_q3_rev_binding"]["doc_id"],
                    key_to_doc["dev_c01_escrow_hidden"]["doc_id"],
                ],
                "rejected_false_recency_doc_ids": [key_to_doc["dev_q3_rev_trap_newer"]["doc_id"]],
            },
            "q3_territory_rebalancing": {
                "scope": "2025-Q3 API token consumption reporting only (tbl_tok_log)",
                "promoted_mid_to_ent_accounts": [a["acct_cd"] for a in cohorts["dev_rebal_mid_to_ent"]],
                "effective_period": "2025-Q3",
                "source_doc_ids": [key_to_doc["dev_c02_rebal_hidden"]["doc_id"]],
            },
            "aug_eu_channel_grossup": {
                "divisor": EU_CHANNEL_GROSSUP,
                "scope": "EUR metered rows in 2025-08 only",
                "source_doc_ids": [key_to_doc["dev_c03_eu_grossup_hidden"]["doc_id"]],
            },
            "aug_us_kafka_replay": {
                "scope": "USD metered rows in 2025-08-01..2025-08-15 only",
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
            "q3_offledger_adjustments": {
                "scope": "2025-Q3 off-ledger financial adjustments only (tbl_fin_adj_log)",
                "rule": "Count only wf_state=30 (CFO Final Approved) Q3 entries for external accounts (flags 0 and 1)",
                "source_doc_ids": [key_to_doc["dev_c06_adj_q3_binding"]["doc_id"]],
                "rejected_false_recency_doc_ids": [key_to_doc["dev_c06_adj_q3_trap_newer"]["doc_id"]],
            },
            "q3_real_churn_mrr": {
                "scope": "2025-Q3 ended subscriptions only",
                "rule": "Ended (X) Q3 subscriptions for external accounts excluding R04 and R05",
                "source_doc_ids": [key_to_doc["dev_c08_churn_q3_binding"]["doc_id"]],
                "rejected_false_recency_doc_ids": [key_to_doc["dev_c08_churn_q3_trap_newer"]["doc_id"]],
            },
            "q3_attributed_marketing_spend": {
                "scope": "2025-Q3 marketing touchpoints only",
                "rule": "Following up on June 15 planning scope: CFO set EVENT, SEARCH, CONTENT only (exclude PARTNER)",
                "source_doc_ids": [key_to_doc["dev_c09_mkt_cfo_ruling"]["doc_id"]],
                "superseded_doc_ids": [key_to_doc["dev_c09_mkt_old_provisional"]["doc_id"]],
            },
            "q3_gpu_sla_downtime": {
                "scope": "2025-Q3 GPU incidents only",
                "rule": "Exclude cause_cd='C05' planned maintenance firmware drain windows",
                "source_doc_ids": [key_to_doc["dev_c10_gpu_maint_hidden"]["doc_id"]],
            },
            "unresolved_peer_conflicts": [
                {
                    "metric": "Q3 2025 Qualified Pipeline ARR",
                    "action": "clarify",
                    "parties": ["David Kim", "Elena Vasquez"],
                    "source_doc_ids": [
                        key_to_doc["dev_c11_pipe_vp_sales"]["doc_id"],
                        key_to_doc["dev_c11_pipe_vp_mkt"]["doc_id"],
                    ],
                },
                {
                    "metric": "Q3 2025 Support SLA Breaches",
                    "action": "clarify",
                    "parties": ["Jasmine Liu", "Priya Natarajan"],
                    "source_doc_ids": [
                        key_to_doc["dev_c12_sla_vp_cs"]["doc_id"],
                        key_to_doc["dev_c12_sla_vp_eng"]["doc_id"],
                    ],
                },
            ],
        },
        "authority_hierarchy_notes": {
            "rule": (
                "Check employee titles in dim_emp before trusting any policy note. Authoritative executive "
                "policies supersede unapproved junior notes regardless of timestamp, while newer executive "
                "rulings supersede older provisional drafts. Unresolved peer-VP disputes require clarification."
            ),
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
                "Review #204",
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
