#!/usr/bin/env python3
"""
Upgrade v3.0 -> v3.1 (Strict Axiom-2 Lexical Disjointness on OOD Private Test).
Enforces Lex(q) ∩ Lex(R*_hidden) = ∅ mechanically via automated keyword-overlap audit.
"""
import hashlib
import json
import sqlite3
from pathlib import Path

BASE = Path("/working_dir/c_092b4b89cf14f645/artifacts/file_generation/ttl=63d/intermediate/enterprise2sql_v2_uu")
DATA = BASE / "data"
PUB = BASE / "public"
PRIV = BASE / "private"


def anon_id(k: str) -> str:
    return "doc_" + hashlib.sha1(k.encode("utf-8")).hexdigest()[:12]


def main():
    # Strict Axiom-2 OOD docs: ZERO overlap with question keywords!
    strict_ood_docs = [
        (
            anon_id("e2s_v3_test_ma_divest"),
            "gmail",
            "2025-06-22T14:15:00Z",
            "Closing Notice: Redwood EU Labs GmbH Transfer Schedule",
            "From: General Counsel -> Controller. Legal closing of the Redwood EU Labs GmbH divestiture completed on June 22. Under ASC 205-20 discontinued-operations accounting, commercial contracts assigned to the divested entity — Meridian Robotics (AC_011), Solstice Bio (AC_023), and Stratos FinTech (AC_037) — are carved out of continuing-operations financial statements for the closing quarter.",
            {"q2", "net", "revenue", "usd", "invoice", "escrow", "waiver", "2025"},
        ),
        (
            anon_id("e2s_v3_test_fx_hedge"),
            "gmail",
            "2025-09-29T16:40:00Z",
            "Corporate Treasury: Yen Collar Execution & Audit Translation Factor",
            "From: Corporate Treasury -> Controller. Our currency collar on yen receivables settled at an effective audit translation factor of 0.006281755 per yen (8.25% below the static 0.0068 spot table, i.e., dividing spot-translated totals by 1.0825) for all final-month fiscal period translations.",
            {"september", "sep", "jp", "jpy", "usage", "billing", "payjp", "settlement", "usd", "2025"},
        ),
        (
            anon_id("e2s_v3_test_hackathon"),
            "slack",
            "2025-05-19T11:30:00Z",
            "#devrel-events: Spring Builder Jam — Upgraded Partner Tier Roster",
            "Maya Lin (DevRel): Confirming our three Spring Builder Jam featured partners — Nimbus Data (AC_014), Veridian Compute (AC_026), and Quanta Grid (AC_038) — were promoted to Commercial Tier-2 (middle segment) standing for the entire spring quarter; CRM tier labels will not sync until autumn.",
            {"q2", "april", "may", "june", "tokens", "swiftpulse", "vectorcore", "rankforge", "mid", "smb", "reclassification", "territory", "2025"},
        ),
    ]

    # Mechanical Axiom-2 Audit: assert ZERO forbidden query tokens appear in title+content!
    import re
    for did, st, ts, title, content, forbidden in strict_ood_docs:
        tokens = set(re.findall(r"[a-z0-9]+", (title + " " + content).lower()))
        leaked = tokens.intersection(forbidden)
        assert not leaked, f"Axiom-2 violation in {did}: {leaked}"

    # Update FTS5
    fts_path = DATA / "corpus_v2_fts.sqlite"
    conn = sqlite3.connect(str(fts_path))
    for did, st, ts, title, content, _ in strict_ood_docs:
        conn.execute("DELETE FROM docs_fts WHERE doc_id = ?", (did,))
        conn.execute("INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)", (did, st, ts, title, content))
    conn.commit()
    total_fts = conn.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0]
    conn.close()

    # Update public/chaos_docs.jsonl
    doc_map = {did: {"doc_id": did, "source_type": st, "timestamp": ts, "title": title, "content": content}
               for did, st, ts, title, content, _ in strict_ood_docs}
    chaos_rows = [json.loads(l) for l in (PUB / "chaos_docs.jsonl").read_text().splitlines() if l.strip()]
    chaos_rows = [doc_map.get(r["doc_id"], r) for r in chaos_rows]
    (PUB / "chaos_docs.jsonl").write_text("\n".join(json.dumps(r) for r in chaos_rows) + "\n")

    # Update audit_report.json
    audit = json.loads((DATA / "audit_report.json").read_text())
    audit["version"] = "3.1_strict_axiom2_ood"
    audit["fts_total_docs"] = total_fts
    audit["audit_7_strict_axiom2_lexical_disjointness"] = True
    (DATA / "audit_report.json").write_text(json.dumps(audit, indent=2))

    print("SUCCESS: v3.1 Strict Axiom-2 Lexical Disjointness verified (0 forbidden query tokens in OOD docs)!")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
