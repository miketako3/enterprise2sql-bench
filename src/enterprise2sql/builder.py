"""DuckDB DWH & EnterpriseRAG-Bench Chaos Corpus Builder."""

import json
import random
import sqlite3
import subprocess
from datetime import date, timedelta
from pathlib import Path

import duckdb


ANCHOR_CUSTOMERS = [
    ("ACC-001", "Cascade Financial Group", "ENT", "US"),
    ("ACC-002", "Orion Medical Imaging AI", "ENT", "EU"),
    ("ACC-003", "NorthPoint Signalworks", "ENT", "US"),
    ("ACC-004", "Satellite Grove", "ENT", "US"),
    ("ACC-005", "NimbusApps", "MID", "US"),
    ("ACC-006", "Streamly AI", "ENT", "EU"),
    ("ACC-007", "Ironsail Logistics Collective", "ENT", "EU"),
    ("ACC-008", "LuminaCart Retail", "MID", "JP"),
    ("ACC-009", "Pelagia Maritime Intelligence", "ENT", "EU"),
    ("ACC-010", "Tethys Systems", "MID", "JP"),
]

INTERNAL_TEST_ACCOUNTS = [
    ("ACC-901", "Redwood QA Sandbox", "ENT", "US", 1),
    ("ACC-902", "Redwood Benchmark Bot", "ENT", "EU", 1),
    ("ACC-903", "Redwood Sales Demo", "MID", "US", 1),
    ("ACC-904", "Redwood Perf Canary", "ENT", "US", 1),
    ("ACC-905", "Redwood Internal Eval", "MID", "EU", 1),
]

PRODUCTS = [
    ("inf_h100_ded_v2", "Redwood Dedicated H100 v2", "Dedicated", 4.50),
    ("inf_b200_rsrv_v1", "Redwood Dedicated B200", "Dedicated", 7.20),
    ("inf_serverless_std", "Redwood API Serverless", "Hosted API", 0.60),
    ("inf_batch_async_v1", "Redwood Async Batch Engine", "Batch", 0.25),
    ("inf_ft_lora_v3", "Redwood Managed LoRA Tuning", "Training", 2.10),
    ("inf_priv_vpc_ent", "Redwood Private VPC Edition", "Private", 9.50),
    ("inf_embed_v2", "Redwood Embeddings API v2", "Hosted API", 0.12),
    ("inf_rerank_v1", "Redwood Reranker API v1", "Hosted API", 0.18),
]

CORE_EMPLOYEES = [
    ("EMP-001", "Laura Bennett", "Chief Financial Officer", "Finance", "laura.bennett@redwoodinference.com", "2022-02-01"),
    ("EMP-002", "Rishi Malhotra", "Director, FP&A", "Finance", "rishi.malhotra@redwoodinference.com", "2023-01-15"),
    ("EMP-003", "Emily Stone", "Senior Accountant", "Finance", "emily.stone@redwoodinference.com", "2023-06-01"),
    ("EMP-004", "Priya Natarajan", "VP Engineering, Platform", "Engineering", "priya.natarajan@redwoodinference.com", "2022-06-06"),
    ("EMP-005", "Sean Gallagher", "Director of Site Reliability Engineering", "Infrastructure & SRE", "sean.gallagher@redwoodinference.com", "2022-09-12"),
    ("EMP-006", "Jordan Blake", "Chief Revenue Officer", "Sales", "jordan.blake@redwoodinference.com", "2022-03-01"),
    ("EMP-007", "Lukas Meyer", "VP Sales, EMEA", "Sales", "lukas.meyer@redwoodinference.com", "2023-03-20"),
    ("EMP-008", "Lauren Bishop", "Director of Product, Dedicated", "Product", "lauren.bishop@redwoodinference.com", "2023-04-10"),
    ("EMP-009", "Nikhil Sharma", "Director of Product, Hosted API", "Product", "nikhil.sharma@redwoodinference.com", "2023-02-01"),
    ("EMP-010", "Jasmine Liu", "VP Customer Success", "Customer Success & Support", "jasmine.liu@redwoodinference.com", "2022-08-01"),
]

HF_ERB_PARQUET_URL = (
    "https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench/resolve/main/data/documents/test.parquet"
)


def _generate_accounts(erb_parquet: Path | None, total_external: int = 120) -> list[tuple]:
    rng = random.Random(42)
    extra_names = []
    if erb_parquet and erb_parquet.exists():
        con = duckdb.connect()
        rows = con.execute(f"""
            SELECT DISTINCT title FROM read_parquet('{erb_parquet}')
            WHERE source_type='hubspot' AND length(title) BETWEEN 5 AND 45 AND title NOT ILIKE '%redwood%'
            ORDER BY title LIMIT 300
        """).fetchall()
        con.close()
        extra_names = [r[0].strip() for r in rows]

    accounts = []
    seen = set()
    for acc_id, name, tier, region in ANCHOR_CUSTOMERS:
        accounts.append((acc_id, name, tier, region, 0, None))
        seen.add(name.lower())

    idx = len(accounts) + 1
    for name in extra_names:
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        tier = rng.choices(["ENT", "MID", "SMB"], weights=[0.25, 0.45, 0.30])[0]
        region = rng.choices(["US", "EU", "JP"], weights=[0.55, 0.30, 0.15])[0]
        deleted_at = "2025-06-15" if idx in (18, 42, 77) else None
        accounts.append((f"ACC-{idx:03d}", name, tier, region, 0, deleted_at))
        idx += 1
        if len(accounts) >= total_external:
            break

    while len(accounts) < total_external:
        tier = rng.choices(["ENT", "MID", "SMB"], weights=[0.25, 0.45, 0.30])[0]
        region = rng.choices(["US", "EU", "JP"], weights=[0.55, 0.30, 0.15])[0]
        deleted_at = "2025-06-15" if idx in (18, 42, 77) else None
        accounts.append((f"ACC-{idx:03d}", f"Enterprise Client {idx:03d} Corp", tier, region, 0, deleted_at))
        idx += 1

    for acc_id, name, tier, region, is_test in INTERNAL_TEST_ACCOUNTS:
        accounts.append((acc_id, name, tier, region, is_test, None))
    return accounts


def build_dwh(db_path: Path, accounts: list[tuple], scale_events_per_day: int = 4) -> dict:
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path))
    rng = random.Random(20250930)

    con.execute("""
        CREATE TABLE dim_accounts (account_id VARCHAR PRIMARY KEY, account_name VARCHAR, tier_code VARCHAR, region VARCHAR, is_internal_test INTEGER, deleted_at VARCHAR);
        CREATE TABLE dim_employees (employee_id VARCHAR PRIMARY KEY, full_name VARCHAR, role_title VARCHAR, department VARCHAR, email VARCHAR, start_date VARCHAR);
        CREATE TABLE dim_products (sku_code VARCHAR PRIMARY KEY, product_name VARCHAR, category VARCHAR, list_price_per_1m_tokens DOUBLE);
        CREATE TABLE dim_fx_rates (currency VARCHAR PRIMARY KEY, usd_rate DOUBLE);
        CREATE TABLE dim_date (date_key VARCHAR PRIMARY KEY, year INTEGER, quarter VARCHAR, month INTEGER);
        CREATE TABLE fact_invoices (invoice_id VARCHAR PRIMARY KEY, account_id VARCHAR, invoice_date VARCHAR, billing_quarter VARCHAR, status VARCHAR, gross_amount_usd DOUBLE, credit_offset_usd DOUBLE);
        CREATE TABLE fact_billing_events (event_id VARCHAR, account_id VARCHAR, sku_code VARCHAR, event_date VARCHAR, currency VARCHAR, raw_amount DOUBLE);
        CREATE TABLE fact_billing_events_v2 (event_id VARCHAR, account_id VARCHAR, sku_code VARCHAR, event_date VARCHAR, currency VARCHAR, raw_amount DOUBLE);
        CREATE TABLE fact_usage_tokens (usage_id BIGINT PRIMARY KEY, account_id VARCHAR, sku_code VARCHAR, usage_date VARCHAR, input_tokens BIGINT, output_tokens BIGINT);
        CREATE TABLE fact_subscriptions (sub_id VARCHAR PRIMARY KEY, account_id VARCHAR, sku_code VARCHAR, start_date VARCHAR, end_date VARCHAR, status VARCHAR, cancel_reason VARCHAR, mrr_usd DOUBLE);
        CREATE TABLE fact_manual_adjustments (adj_id VARCHAR PRIMARY KEY, account_id VARCHAR, billing_quarter VARCHAR, adj_date VARCHAR, adj_type VARCHAR, amount_usd DOUBLE, approved INTEGER, notes VARCHAR);
        CREATE TABLE fact_support_tickets (ticket_id VARCHAR PRIMARY KEY, account_id VARCHAR, created_date VARCHAR, severity VARCHAR, status VARCHAR, resolution_hours DOUBLE);
        CREATE TABLE fact_gpu_incidents (incident_id VARCHAR PRIMARY KEY, region VARCHAR, incident_date VARCHAR, duration_minutes INTEGER, root_cause VARCHAR);
        CREATE TABLE fact_deal_pipeline (deal_id VARCHAR PRIMARY KEY, account_id VARCHAR, owner_emp_id VARCHAR, stage VARCHAR, arr_usd DOUBLE, close_quarter VARCHAR);
        CREATE TABLE fact_marketing_attribution (touch_id VARCHAR PRIMARY KEY, account_id VARCHAR, channel VARCHAR, touch_date VARCHAR, spend_usd DOUBLE);
    """)

    con.executemany("INSERT INTO dim_accounts VALUES (?, ?, ?, ?, ?, ?)", accounts)
    con.executemany("INSERT INTO dim_employees VALUES (?, ?, ?, ?, ?, ?)", CORE_EMPLOYEES)
    con.executemany("INSERT INTO dim_products VALUES (?, ?, ?, ?)", PRODUCTS)
    con.executemany("INSERT INTO dim_fx_rates VALUES (?, ?)", [("USD", 1.0), ("EUR", 1.10), ("JPY", 0.0068)])

    d0 = date(2025, 1, 1)
    con.executemany(
        "INSERT INTO dim_date VALUES (?, ?, ?, ?)",
        [( (d0 + timedelta(days=i)).isoformat(), 2025, f"2025-Q{((d0 + timedelta(days=i)).month - 1)//3 + 1}", (d0 + timedelta(days=i)).month ) for i in range(365)],
    )

    inv_rows = []
    seq = 1
    for acc_id, _, tier, _, is_test, _ in accounts:
        base = 65000.0 if is_test else {"ENT": 48000.0, "MID": 16500.0, "SMB": 4200.0}[tier]
        for month in range(1, 10):
            gross = round(base * rng.uniform(0.85, 1.25), 2)
            credit = round(gross * rng.uniform(0.06, 0.14), 2) if month >= 7 else round(gross * 0.01, 2)
            status = "void" if (month == 8 and rng.random() < 0.05) else "paid"
            inv_rows.append((f"INV-{seq:05d}", acc_id, date(2025, month, 28).isoformat(), f"2025-Q{(month-1)//3+1}", status, gross, credit))
            seq += 1
    con.executemany("INSERT INTO fact_invoices VALUES (?, ?, ?, ?, ?, ?, ?)", inv_rows)

    legacy_rows, v2_rows = [], []
    ev_seq = 1
    cur_map = {"US": "USD", "EU": "EUR", "JP": "JPY"}
    for day_offset in range(61):
        d_obj = date(2025, 8, 1) + timedelta(days=day_offset)
        d = d_obj.isoformat()
        is_dup = date(2025, 8, 1) <= d_obj <= date(2025, 8, 10)
        for acc_id, _, tier, region, _, _ in accounts:
            for _ in range(scale_events_per_day):
                sku = rng.choice(PRODUCTS)[0]
                cur = cur_map[region]
                usd_val = rng.uniform(350, 2200) if tier == "ENT" else rng.uniform(70, 550)
                if cur == "EUR":
                    raw = round((usd_val / 1.10) * 100.0, 2)  # Silent euro-cents drift!
                elif cur == "JPY":
                    raw = round(usd_val / 0.0068, 2)
                else:
                    raw = round(usd_val, 2)
                row = (f"EV-V2-{ev_seq:07d}", acc_id, sku, d, cur, raw)
                v2_rows.append(row)
                if is_dup:
                    v2_rows.append(row)  # Duplicate backfill!
                if d_obj.month == 8 and rng.random() < 0.03:
                    legacy_rows.append((f"EV-LEAK-{ev_seq:07d}", acc_id, sku, d, cur, raw))
                ev_seq += 1
    con.executemany("INSERT INTO fact_billing_events VALUES (?, ?, ?, ?, ?, ?)", legacy_rows)
    con.executemany("INSERT INTO fact_billing_events_v2 VALUES (?, ?, ?, ?, ?, ?)", v2_rows)

    usage_rows = []
    u_seq = 1
    for day_offset in range(0, 92, 2 if scale_events_per_day == 1 else 1):
        d = (date(2025, 7, 1) + timedelta(days=day_offset)).isoformat()
        for acc_id, _, tier, _, is_test, _ in accounts:
            for sku in rng.sample([p[0] for p in PRODUCTS], 3 if scale_events_per_day == 1 else 5):
                mult = 4 if (tier == "ENT" or is_test) else 1
                usage_rows.append((u_seq, acc_id, sku, d, rng.randint(50_000, 350_000) * mult, rng.randint(20_000, 180_000) * mult))
                u_seq += 1
    con.executemany("INSERT INTO fact_usage_tokens VALUES (?, ?, ?, ?, ?, ?)", usage_rows)

    sub_rows = []
    for idx, (acc_id, _, tier, _, is_test, _) in enumerate(accounts, 1):
        sku = PRODUCTS[idx % len(PRODUCTS)][0]
        mrr = {"ENT": 35000.0, "MID": 12000.0, "SMB": 3000.0}[tier]
        if is_test:
            status, reason, end_d = "cancelled", "test_cleanup", "2025-08-15"
        elif idx % 11 == 0:
            status, reason, end_d = "cancelled", "plan_migration", f"2025-0{(idx % 3) + 7}-15"
        elif idx % 17 == 0:
            status, reason, end_d = "cancelled", "budget_cut", f"2025-0{(idx % 3) + 7}-20"
        else:
            status, reason, end_d = "active", None, None
        sub_rows.append((f"SUB-{idx:04d}", acc_id, sku, "2024-10-01", end_d, status, reason, mrr))
    con.executemany("INSERT INTO fact_subscriptions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sub_rows)

    con.executemany(
        "INSERT INTO fact_manual_adjustments VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("ADJ-001", "ACC-001", "2025-Q3", "2025-09-20", "sla_refund", 42500.0, 1, "Cascade Financial Group Q3 SLA wire refund"),
            ("ADJ-002", "ACC-002", "2025-Q3", "2025-09-26", "volume_rebate", 28000.0, 1, "Orion Medical Imaging AI Q3 GPU rebate"),
            ("ADJ-003", "ACC-003", "2025-Q3", "2025-09-29", "goodwill_credit", 19000.0, 0, "DRAFT pending CFO approval"),
            ("ADJ-004", "ACC-006", "2025-Q3", "2025-09-30", "sla_refund", 14500.0, 0, "DRAFT pending legal review"),
        ],
    )

    con.executemany(
        "INSERT INTO fact_deal_pipeline VALUES (?, ?, ?, ?, ?, ?)",
        [
            (f"DEAL-{i:04d}", accounts[i % 100][0], "EMP-006", rng.choice(["closed_won", "negotiation", "discovery"]), round(rng.uniform(40000, 450000), 2), "2025-Q3")
            for i in range(1, 201)
        ],
    )

    counts = {r[0]: con.execute(f"SELECT COUNT(*) FROM {r[0]}").fetchone()[0] for r in con.execute("SHOW TABLES").fetchall()}
    con.close()
    return counts


def build_benchmark(work_dir: Path, chaos_docs_path: Path, full: bool = False, erb_parquet: Path | None = None):
    work_dir.mkdir(parents=True, exist_ok=True)
    if full and erb_parquet is None:
        erb_parquet = work_dir / "erb_documents.parquet"
        if not erb_parquet.exists():
            print(f"Downloading EnterpriseRAG-Bench corpus (~1.4GB) -> {erb_parquet}")
            subprocess.check_call(["curl", "-sSL", "--retry", "3", HF_ERB_PARQUET_URL, "-o", str(erb_parquet)])

    accounts = _generate_accounts(erb_parquet if full else None, total_external=120)
    db_path = work_dir / "redwood_dwh.duckdb"
    counts = build_dwh(db_path, accounts, scale_events_per_day=4 if full else 1)
    print(f"Built DuckDB DWH ({db_path}): {len(counts)} tables, {sum(counts.values()):,} total rows")

    chaos_docs = [json.loads(line) for line in open(chaos_docs_path, encoding="utf-8") if line.strip()]
    fts_path = work_dir / "corpus_fts.sqlite"
    if fts_path.exists():
        fts_path.unlink()
    scon = sqlite3.connect(str(fts_path))
    scon.execute("""
        CREATE VIRTUAL TABLE docs_fts USING fts5(
            doc_id UNINDEXED, source_type UNINDEXED, timestamp UNINDEXED,
            title, content, tokenize='porter unicode61'
        )
    """)

    if full and erb_parquet and erb_parquet.exists():
        con = duckdb.connect()
        real_docs = con.execute(f"""
            WITH hard_neg AS (
                SELECT doc_id, source_type, title, content,
                       COALESCE(regexp_extract(content, '(202[4-6]-[0-1][0-9]-[0-3][0-9])', 1), '2025-03-15') AS timestamp
                FROM read_parquet('{erb_parquet}')
                WHERE content ILIKE '%invoice%' OR content ILIKE '%net revenue%' OR content ILIKE '%billing%'
                   OR content ILIKE '%sla credit%' OR content ILIKE '%rebate%' OR content ILIKE '%churn%'
                USING SAMPLE 10000 ROWS (reservoir, 42)
            ),
            rand_docs AS (
                SELECT doc_id, source_type, title, content,
                       COALESCE(regexp_extract(content, '(202[4-6]-[0-1][0-9]-[0-3][0-9])', 1), '2025-03-15') AS timestamp
                FROM read_parquet('{erb_parquet}')
                USING SAMPLE 10000 ROWS (reservoir, 99)
            )
            SELECT DISTINCT ON (doc_id) doc_id, source_type,
                   CASE WHEN length(timestamp)>=10 THEN timestamp ELSE '2025-03-15' END,
                   COALESCE(title,''), COALESCE(content,'')
            FROM (SELECT * FROM hard_neg UNION ALL SELECT * FROM rand_docs)
        """).fetchall()
        con.close()
        scon.executemany("INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)", real_docs)

    scon.executemany(
        "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)",
        [(d["doc_id"], d["source_type"], d["timestamp"], d["title"], d["content"]) for d in chaos_docs],
    )
    scon.commit()
    total_docs = scon.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0]
    scon.close()
    print(f"Built FTS5 Chaos Index ({fts_path}): {total_docs:,} documents")
