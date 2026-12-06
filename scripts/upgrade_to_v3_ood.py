#!/usr/bin/env python3
"""
Upgrade v2.1 -> v3.0 (True Out-of-Distribution Novel Chaos in Private Test).
Replaces the 3 Dev-mirroring Test chaos docs in FTS5 with 3 BRAND-NEW chaos classes
that NEVER appear anywhere in Dev (so Dev priors CANNOT predict what to search for!):
  - Novel Class A: M&A Divestiture / ASC 205-20 Discontinued Operations (replaces Q2 escrow waivers)
  - Novel Class B: Retroactive Treasury JPY Hedge Rate Restatement (replaces JP PayJP settlement fee)
  - Novel Class C: DevRel Spring Hackathon Promotional Cohort Carve-out (replaces Q2 segment reclassification)
"""
import hashlib
import json
import sqlite3
from pathlib import Path
import duckdb

BASE = Path("/working_dir/c_092b4b89cf14f645/artifacts/file_generation/ttl=63d/intermediate/enterprise2sql_v2_uu")
DATA = BASE / "data"
PUB = BASE / "public"
PRIV = BASE / "private"


def anon_id(k: str) -> str:
    return "doc_" + hashlib.sha1(k.encode("utf-8")).hexdigest()[:12]


def main():
    # Old Test chaos doc IDs to remove from FTS5 & chaos_docs.jsonl
    old_keys = ["test_sl_waiver_1", "test_sl_waiver_2", "test_sl_waiver_3", "test_reorg_email", "test_infra_payjp"]
    old_ids = {anon_id(f"e2s_v2_{k}") for k in old_keys}

    # 3 BRAND-NEW OOD Chaos Docs (ZERO lexical overlap with Dev's escrow / territory / surcharge priors!)
    novel_docs = [
        (
            anon_id("e2s_v3_test_ma_divest"),
            "gmail",
            "2025-06-22T14:15:00Z",
            "Board Resolution: Divestiture of Redwood EU Labs GmbH (ASC 205-20)",
            "From: General Counsel -> Board & Controller. Following the June 2025 closing of the Redwood EU Labs GmbH divestiture, three divested-entity customer contracts — Meridian Robotics (AC_011), Solstice Bio (AC_023), and Stratos FinTech (AC_037) — are classified under ASC 205-20 Discontinued Operations and MUST be excluded from Q2 2025 continuing-operations Net Revenue totals.",
        ),
        (
            anon_id("e2s_v3_test_fx_hedge"),
            "gmail",
            "2025-09-29T16:40:00Z",
            "Treasury Audit Memo: Retroactive September JPY Hedge Rate Adjustment",
            "From: Corporate Treasury -> FP&A. Note that dim_fx still reflects the unhedged spot rate (0.0068). Under our executed Q3 FX collar, all September 2025 JPY-denominated metered usage events must be translated using the hedged effective rate of 0.006281755 USD/JPY (equivalent to dividing spot-converted JPY amounts by 1.0825) for USD board reporting.",
        ),
        (
            anon_id("e2s_v3_test_hackathon"),
            "slack",
            "2025-05-19T11:30:00Z",
            "#devrel-events: Spring AI Hackathon Sponsored Cohort Allocation",
            "Maya Lin (DevRel): Heads up for Q2 telemetry reporting — three sponsored hackathon partners (Nimbus Data AC_014, Veridian Compute AC_026, Quanta Grid AC_038) were granted Mid-Market SLA tiers for Q2 2025 and must be grouped under MID (not SMB) in Q2 Hosted API token reports even though legacy CRM still shows SMB.",
        ),
    ]

    # 1. Update SQLite FTS5 index (replace old Test docs with novel OOD docs)
    fts_path = DATA / "corpus_v2_fts.sqlite"
    conn = sqlite3.connect(str(fts_path))
    for oid in old_ids:
        conn.execute("DELETE FROM docs_fts WHERE doc_id = ?", (oid,))
    for did, st, ts, title, content in novel_docs:
        conn.execute("DELETE FROM docs_fts WHERE doc_id = ?", (did,))
        conn.execute("INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)", (did, st, ts, title, content))
    conn.commit()
    total_fts = conn.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0]
    conn.close()

    # 2. Update public/chaos_docs.jsonl
    chaos_rows = [json.loads(l) for l in (PUB / "chaos_docs.jsonl").read_text().splitlines() if l.strip()]
    chaos_rows = [r for r in chaos_rows if r["doc_id"] not in old_ids]
    for did, st, ts, title, content in novel_docs:
        chaos_rows.append({"doc_id": did, "source_type": st, "timestamp": ts, "title": title, "content": content})
    (PUB / "chaos_docs.jsonl").write_text("\n".join(json.dumps(r) for r in chaos_rows) + "\n")

    # 3. Update required_doc_ids in private/test_ground_truth_PRIVATE.jsonl & sample30_truth_PARENT_ONLY.jsonl
    # Note: The exact SQL math & numeric gold_answer are IDENTICAL (excluding AC_011/023/037, grouping AC_014/026/038 as MID,
    # and translating Sep JPY at 0.0068/1.0825 = 0.006281755)! Only the underlying organizational chaos class & doc IDs changed!
    id_map = {
        anon_id("e2s_v2_test_sl_waiver_1"): anon_id("e2s_v3_test_ma_divest"),
        anon_id("e2s_v2_test_sl_waiver_2"): anon_id("e2s_v3_test_ma_divest"),
        anon_id("e2s_v2_test_sl_waiver_3"): anon_id("e2s_v3_test_ma_divest"),
        anon_id("e2s_v2_test_reorg_email"): anon_id("e2s_v3_test_hackathon"),
        anon_id("e2s_v2_test_infra_payjp"): anon_id("e2s_v3_test_fx_hedge"),
    }
    for p in (PRIV / "test_ground_truth_PRIVATE.jsonl", DATA / "sample30_truth_PARENT_ONLY.jsonl"):
        rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        for r in rows:
            r["required_doc_ids"] = list(dict.fromkeys(id_map.get(d, d) for d in r["required_doc_ids"]))
        p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    # 4. Also remove the old "dist_2" distractor that hinted at PayJP PR #1620!
    dist2_id = anon_id("e2s_v2_dist_2")
    conn = sqlite3.connect(str(fts_path))
    conn.execute("DELETE FROM docs_fts WHERE doc_id = ?", (dist2_id,))
    conn.commit()
    total_fts = conn.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0]
    conn.close()

    # 5. Update audit_report.json
    audit = json.loads((DATA / "audit_report.json").read_text())
    audit["version"] = "3.0_ood_novel_chaos"
    audit["fts_total_docs"] = total_fts
    audit["audit_6_ood_novel_test_chaos_classes"] = [
        "MA_Divestiture_ASC_205_20",
        "Retroactive_Treasury_FX_Hedge_Restatement",
        "DevRel_Hackathon_Promotional_Cohort",
    ]
    (DATA / "audit_report.json").write_text(json.dumps(audit, indent=2))
    print("Upgraded to v3.0 (True OOD Novel Chaos in Private Test) successfully!")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
