# Enterprise2SQL-Bench v4.1 — Public OOD-60 (Gemini Flash)

_95% Wilson CI & Cluster Block Bootstrap ($B=10,000$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 1.7% [0.3, 8.9] | [0.0, 5.0] | 2.0% | 0.000 (0.00 / 0.00) | 70.4% (49) | 181.7% |
| Naive BM25 RAG (Flash) | 50.0% [37.7, 62.3] | [25.0, 75.0] | 40.0% | 1.000 (1.00 / 1.00) | 20.8% (30) | 56.0% |
| Multi-Query Hybrid RAG (Flash) | 50.0% [37.7, 62.3] | [25.0, 75.0] | 40.0% | 1.000 (1.00 / 1.00) | 20.7% (30) | 52.2% |
| Static Dev Context Graph (Flash) | 25.0% [15.8, 37.2] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 9.0% (35) | 164.3% |
| ReAct Multi-Hop Agent (Flash) | 71.7% [59.2, 81.5] | [46.7, 93.3] | 66.0% | 1.000 (1.00 / 1.00) | 9.0% (17) | 41.6% |
| Adaptive Context Graph (Flash) | 80.0% [68.2, 88.2] | [58.3, 100.0] | 76.0% | 1.000 (1.00 / 1.00) | 41.1% (12) | 53.2% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 2.0% | 0.0% | 6.7% | 0.0% | 0.0% |
| Naive BM25 RAG (Flash) | 40.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| Multi-Query Hybrid RAG (Flash) | 40.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| Static Dev Context Graph (Flash) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| ReAct Multi-Hop Agent (Flash) | 66.0% | 43.3% | 100.0% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash) | 76.0% | 60.0% | 100.0% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash) | Naive BM25 RAG (Flash) | 60 | +48.3 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Pure Schema NL2SQL (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +48.3 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Pure Schema NL2SQL (Flash) | Static Dev Context Graph (Flash) | 60 | +23.3 pp | 0.000122 | 0.00061 | 0.25 | Yes |
| Pure Schema NL2SQL (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +70.0 pp | <1e-6 | <1e-6 | 0.003906 | Yes |
| Pure Schema NL2SQL (Flash) | Adaptive Context Graph (Flash) | 60 | +78.3 pp | <1e-6 | <1e-6 | 0.000977 | Yes |
| Naive BM25 RAG (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | Static Dev Context Graph (Flash) | 60 | -25.0 pp | 6.1e-05 | 0.000427 | 0.25 | Yes |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +21.7 pp | 0.000244 | 0.000976 | 0.25 | Yes |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +30.0 pp | 8e-06 | 7.2e-05 | 0.0625 | Yes |
| Multi-Query Hybrid RAG (Flash) | Static Dev Context Graph (Flash) | 60 | -25.0 pp | 6.1e-05 | 0.000427 | 0.25 | Yes |
| Multi-Query Hybrid RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +21.7 pp | 0.000244 | 0.000976 | 0.25 | Yes |
| Multi-Query Hybrid RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +30.0 pp | 8e-06 | 7.2e-05 | 0.0625 | Yes |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +46.7 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 60 | +55.0 pp | <1e-6 | <1e-6 | 0.007813 | Yes |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 60 | +8.3 pp | 0.0625 | 0.125 | 0.25 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.00 | 1.00 | 1.00 | — | 23.35 |
| Naive BM25 RAG (Flash) | 1.00 | 0.83 | 1.83 | — | 16.65 |
| Multi-Query Hybrid RAG (Flash) | 3.00 | 0.83 | 3.83 | — | 22.25 |
| Static Dev Context Graph (Flash) | 0.00 | 1.00 | 1.00 | — | 16.92 |
| ReAct Multi-Hop Agent (Flash) | 3.88 | 3.12 | 7.00 | — | 80.94 |
| Adaptive Context Graph (Flash) | 3.38 | 3.62 | 7.00 | — | 85.47 |


---

# Enterprise2SQL-Bench v4.1 — In-Distribution Dev-60 (Gemini Flash)

_95% Wilson CI & Cluster Block Bootstrap ($B=10,000$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.0% [0.0, 6.0] | [0.0, 0.0] | 0.0% | 0.000 (0.00 / 0.00) | 48.7% (50) | 101.5% |
| Naive BM25 RAG (Flash) | 56.7% [44.1, 68.4] | [30.0, 81.7] | 48.0% | 0.909 (0.83 / 1.00) | 13.5% (24) | 70.8% |
| Multi-Query Hybrid RAG (Flash) | 56.7% [44.1, 68.4] | [30.0, 81.7] | 48.0% | 0.952 (0.91 / 1.00) | 13.5% (25) | 74.4% |
| Static Dev Context Graph (Flash) | 93.3% [84.1, 97.4] | [81.7, 100.0] | 92.0% | 1.000 (1.00 / 1.00) | 47.3% (4) | 65.0% |
| ReAct Multi-Hop Agent (Flash) | 83.3% [72.0, 90.7] | [58.3, 100.0] | 80.0% | 1.000 (1.00 / 1.00) | 8.2% (10) | 11.6% |
| Adaptive Context Graph (Flash) | 100.0% [94.0, 100.0] | [100.0, 100.0] | 100.0% | 1.000 (1.00 / 1.00) | — | — |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Naive BM25 RAG (Flash) | 48.0% | 0.0% | 100.0% | 100.0% | 80.0% |
| Multi-Query Hybrid RAG (Flash) | 48.0% | 0.0% | 100.0% | 100.0% | 80.0% |
| Static Dev Context Graph (Flash) | 92.0% | 100.0% | 100.0% | 100.0% | 80.0% |
| ReAct Multi-Hop Agent (Flash) | 80.0% | 60.0% | 100.0% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash) | Naive BM25 RAG (Flash) | 60 | +56.7 pp | <1e-6 | <1e-6 | 0.01562 | Yes |
| Pure Schema NL2SQL (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +56.7 pp | <1e-6 | <1e-6 | 0.01562 | Yes |
| Pure Schema NL2SQL (Flash) | Static Dev Context Graph (Flash) | 60 | +93.3 pp | <1e-6 | <1e-6 | 0.000488 | Yes |
| Pure Schema NL2SQL (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +83.3 pp | <1e-6 | <1e-6 | 0.001953 | Yes |
| Pure Schema NL2SQL (Flash) | Adaptive Context Graph (Flash) | 60 | +100.0 pp | <1e-6 | <1e-6 | 0.000488 | Yes |
| Naive BM25 RAG (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | Static Dev Context Graph (Flash) | 60 | +36.7 pp | 2.7e-05 | 0.000216 | 0.2188 | Yes |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +26.7 pp | 3.1e-05 | 0.000216 | 0.125 | Yes |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +43.3 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Multi-Query Hybrid RAG (Flash) | Static Dev Context Graph (Flash) | 60 | +36.7 pp | 2.7e-05 | 0.000216 | 0.2188 | Yes |
| Multi-Query Hybrid RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +26.7 pp | 3.1e-05 | 0.000216 | 0.125 | Yes |
| Multi-Query Hybrid RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +43.3 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | -10.0 pp | 0.1796 | 0.375 | 1 | No |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 60 | +6.7 pp | 0.125 | 0.375 | 0.5 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 60 | +16.7 pp | 0.001953 | 0.007812 | 0.5 | Yes |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.00 | 1.00 | 1.00 | — | 18.12 |
| Naive BM25 RAG (Flash) | 1.00 | 0.80 | 1.80 | — | 15.50 |
| Multi-Query Hybrid RAG (Flash) | 3.00 | 0.82 | 3.82 | — | 20.09 |
| Static Dev Context Graph (Flash) | 0.00 | 0.83 | 0.83 | — | 13.14 |
| ReAct Multi-Hop Agent (Flash) | 3.70 | 3.30 | 7.00 | — | 84.84 |
| Adaptive Context Graph (Flash) | 3.12 | 3.80 | 6.92 | — | 79.58 |


---

# Enterprise2SQL-Bench v4.1 — Public OOD-60 (Gemini Flash-Lite)

_95% Wilson CI & Cluster Block Bootstrap ($B=10,000$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 6.7% [2.6, 15.9] | [0.0, 18.3] | 0.0% | 0.195 (0.13 / 0.40) | 58.0% (23) | 100.2% |
| Naive BM25 RAG (Flash-Lite) | 26.7% [17.1, 39.0] | [8.3, 48.3] | 14.0% | 0.643 (0.50 / 0.90) | 30.1% (32) | 100.0% |
| Multi-Query Hybrid RAG (Flash-Lite) | 26.7% [17.1, 39.0] | [10.0, 45.0] | 16.0% | 0.615 (0.50 / 0.80) | 32.2% (32) | 100.0% |
| Static Dev Context Graph (Flash-Lite) | 26.7% [17.1, 39.0] | [8.3, 48.3] | 24.0% | 0.348 (0.31 / 0.40) | 30.3% (29) | 166.3% |
| ReAct Multi-Hop Agent (Flash-Lite) | 40.0% [28.6, 52.6] | [16.7, 65.0] | 36.0% | 0.667 (0.75 / 0.60) | 29.8% (26) | 100.0% |
| Adaptive Context Graph (Flash-Lite) | 45.0% [33.1, 57.5] | [20.0, 70.0] | 38.0% | 0.842 (0.89 / 0.80) | 20.5% (28) | 86.3% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 0.0% | 0.0% | 0.0% | 40.0% | 0.0% |
| Naive BM25 RAG (Flash-Lite) | 14.0% | 0.0% | 33.3% | 90.0% | 40.0% |
| Multi-Query Hybrid RAG (Flash-Lite) | 16.0% | 0.0% | 40.0% | 80.0% | 40.0% |
| Static Dev Context Graph (Flash-Lite) | 24.0% | 0.0% | 80.0% | 40.0% | 0.0% |
| ReAct Multi-Hop Agent (Flash-Lite) | 36.0% | 0.0% | 86.7% | 60.0% | 100.0% |
| Adaptive Context Graph (Flash-Lite) | 38.0% | 0.0% | 93.3% | 80.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash-Lite) | Naive BM25 RAG (Flash-Lite) | 60 | +20.0 pp | 0.001831 | 0.0238 | 0.0625 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | Multi-Query Hybrid RAG (Flash-Lite) | 60 | +20.0 pp | 0.001831 | 0.0238 | 0.03125 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | +20.0 pp | 0.004181 | 0.04599 | 0.25 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +33.3 pp | 2e-06 | 3e-05 | 0.0625 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +38.3 pp | 2e-06 | 3e-05 | 0.03125 | Yes |
| Naive BM25 RAG (Flash-Lite) | Multi-Query Hybrid RAG (Flash-Lite) | 60 | +0.0 pp | 1 | 1 | 0.625 | No |
| Naive BM25 RAG (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +13.3 pp | 0.07681 | 0.4609 | 0.6875 | No |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +18.3 pp | 0.01273 | 0.1145 | 0.375 | No |
| Multi-Query Hybrid RAG (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | +0.0 pp | 1 | 1 | 1 | No |
| Multi-Query Hybrid RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +13.3 pp | 0.07681 | 0.4609 | 1 | No |
| Multi-Query Hybrid RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +18.3 pp | 0.01273 | 0.1145 | 0.125 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +13.3 pp | 0.03857 | 0.27 | 0.25 | No |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +18.3 pp | 0.007385 | 0.07385 | 0.125 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +5.0 pp | 0.4531 | 1 | 0.625 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 0.00 | 0.48 | 0.48 | — | 14.78 |
| Naive BM25 RAG (Flash-Lite) | 1.00 | 0.70 | 1.70 | — | 15.25 |
| Multi-Query Hybrid RAG (Flash-Lite) | 3.00 | 0.77 | 3.77 | — | 32.16 |
| Static Dev Context Graph (Flash-Lite) | 0.00 | 0.78 | 0.78 | — | 18.50 |
| ReAct Multi-Hop Agent (Flash-Lite) | 3.67 | 3.02 | 6.68 | — | 60.84 |
| Adaptive Context Graph (Flash-Lite) | 3.18 | 2.45 | 5.63 | — | 61.36 |


---

# Enterprise2SQL-Bench v4.1 — 3-Tier Scaling Matched OOD-24 (Flash-Lite vs Flash vs Pro)

_95% Wilson CI & Cluster Block Bootstrap ($B=10,000$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 25.0% [12.0, 44.9] | [4.2, 50.0] | 20.0% | 0.400 (0.33 / 0.50) | 31.6% (12) | 902.5% |
| Static Dev Context Graph (Flash) | 25.0% [12.0, 44.9] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 9.1% (14) | 133.1% |
| Static Dev Context Graph (Pro) | 25.0% [12.0, 44.9] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 31.2% (14) | 133.1% |
| Naive BM25 RAG (Flash-Lite) | 25.0% [12.0, 44.9] | [4.2, 50.0] | 10.0% | 0.571 (0.40 / 1.00) | 31.5% (11) | 70.4% |
| Naive BM25 RAG (Flash) | 50.0% [31.4, 68.6] | [25.0, 75.0] | 40.0% | 1.000 (1.00 / 1.00) | 20.5% (12) | 68.8% |
| Naive BM25 RAG (Pro) | 50.0% [31.4, 68.6] | [25.0, 75.0] | 40.0% | 1.000 (1.00 / 1.00) | 20.5% (12) | 68.8% |
| ReAct Multi-Hop Agent (Flash-Lite) | 37.5% [21.2, 57.3] | [16.7, 62.5] | 35.0% | 0.571 (0.67 / 0.50) | 53.8% (12) | 100.0% |
| ReAct Multi-Hop Agent (Flash) | 70.8% [50.8, 85.1] | [45.8, 91.7] | 65.0% | 1.000 (1.00 / 1.00) | 6.8% (7) | 18.6% |
| ReAct Multi-Hop Agent (Pro) | 75.0% [55.1, 88.0] | [54.2, 91.7] | 70.0% | 1.000 (1.00 / 1.00) | 9.1% (6) | 57.4% |
| Adaptive Context Graph (Flash-Lite) | 45.8% [27.9, 64.9] | [16.7, 75.0] | 40.0% | 0.857 (1.00 / 0.75) | 17.7% (11) | 100.0% |
| Adaptive Context Graph (Flash) | 79.2% [59.5, 90.8] | [54.2, 100.0] | 75.0% | 1.000 (1.00 / 1.00) | 9.1% (5) | 54.1% |
| Adaptive Context Graph (Pro) | 75.0% [55.1, 88.0] | [54.2, 95.8] | 70.0% | 1.000 (1.00 / 1.00) | 43.2% (6) | 58.5% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 20.0% | 0.0% | 66.7% | 50.0% | 0.0% |
| Static Dev Context Graph (Flash) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| Static Dev Context Graph (Pro) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| Naive BM25 RAG (Flash-Lite) | 10.0% | 0.0% | 16.7% | 100.0% | 50.0% |
| Naive BM25 RAG (Flash) | 40.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| Naive BM25 RAG (Pro) | 40.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| ReAct Multi-Hop Agent (Flash-Lite) | 35.0% | 0.0% | 83.3% | 50.0% | 100.0% |
| ReAct Multi-Hop Agent (Flash) | 65.0% | 41.7% | 100.0% | 100.0% | 100.0% |
| ReAct Multi-Hop Agent (Pro) | 70.0% | 50.0% | 100.0% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash-Lite) | 40.0% | 0.0% | 100.0% | 75.0% | 100.0% |
| Adaptive Context Graph (Flash) | 75.0% | 58.3% | 100.0% | 100.0% | 100.0% |
| Adaptive Context Graph (Pro) | 70.0% | 50.0% | 100.0% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Static Dev Context Graph (Flash-Lite) | Static Dev Context Graph (Flash) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Static Dev Context Graph (Pro) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Flash-Lite) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Flash) | 24 | +25.0 pp | 0.03125 | 1 | 0.125 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.125 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +12.5 pp | 0.4531 | 1 | 0.625 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +45.8 pp | 0.000977 | 0.05276 | 0.01562 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +50.0 pp | 0.000488 | 0.03026 | 0.003906 | Yes |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | +20.8 pp | 0.125 | 1 | 0.375 | No |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +54.2 pp | 0.000244 | 0.0161 | 0.007813 | Yes |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +50.0 pp | 0.000488 | 0.03026 | 0.007813 | Yes |
| Static Dev Context Graph (Flash) | Static Dev Context Graph (Pro) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Flash-Lite) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Flash) | 24 | +25.0 pp | 0.03125 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +12.5 pp | 0.375 | 1 | 0.625 | No |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 24 | +45.8 pp | 0.000977 | 0.05276 | 0.03125 | No |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +50.0 pp | 0.000488 | 0.03026 | 0.007813 | Yes |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | +20.8 pp | 0.0625 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 24 | +54.2 pp | 0.000244 | 0.0161 | 0.01562 | Yes |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Pro) | 24 | +50.0 pp | 0.000488 | 0.03026 | 0.01562 | Yes |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Flash-Lite) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Flash) | 24 | +25.0 pp | 0.03125 | 1 | 0.25 | No |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.25 | No |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +12.5 pp | 0.375 | 1 | 0.625 | No |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Flash) | 24 | +45.8 pp | 0.000977 | 0.05276 | 0.03125 | No |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Pro) | 24 | +50.0 pp | 0.000488 | 0.03026 | 0.007813 | Yes |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | +20.8 pp | 0.0625 | 1 | 0.25 | No |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Flash) | 24 | +54.2 pp | 0.000244 | 0.0161 | 0.01562 | Yes |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Pro) | 24 | +50.0 pp | 0.000488 | 0.03026 | 0.01562 | Yes |
| Naive BM25 RAG (Flash-Lite) | Naive BM25 RAG (Flash) | 24 | +25.0 pp | 0.03125 | 1 | 0.125 | No |
| Naive BM25 RAG (Flash-Lite) | Naive BM25 RAG (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.125 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +12.5 pp | 0.4531 | 1 | 0.6875 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +45.8 pp | 0.000977 | 0.05276 | 0.01562 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +50.0 pp | 0.000488 | 0.03026 | 0.003906 | Yes |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | +20.8 pp | 0.125 | 1 | 0.375 | No |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +54.2 pp | 0.000244 | 0.0161 | 0.007813 | Yes |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +50.0 pp | 0.000488 | 0.03026 | 0.007813 | Yes |
| Naive BM25 RAG (Flash) | Naive BM25 RAG (Pro) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | -12.5 pp | 0.25 | 1 | 0.25 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 24 | +20.8 pp | 0.0625 | 1 | 0.25 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.0625 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | -4.2 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 24 | +29.2 pp | 0.01562 | 0.7031 | 0.125 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.125 | No |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | -12.5 pp | 0.25 | 1 | 0.25 | No |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Flash) | 24 | +20.8 pp | 0.0625 | 1 | 0.25 | No |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.0625 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | -4.2 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Flash) | 24 | +29.2 pp | 0.01562 | 0.7031 | 0.125 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.125 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +33.3 pp | 0.007813 | 0.3672 | 0.03125 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +37.5 pp | 0.003906 | 0.1914 | 0.007813 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | +8.3 pp | 0.5 | 1 | 0.5 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +41.7 pp | 0.001953 | 0.09765 | 0.01562 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +37.5 pp | 0.003906 | 0.1914 | 0.01562 | No |
| ReAct Multi-Hop Agent (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | -25.0 pp | 0.03125 | 1 | 0.125 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 24 | +8.3 pp | 0.5 | 1 | 0.5 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Pro) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | -29.2 pp | 0.01562 | 0.7031 | 0.03125 | No |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Flash) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Pro) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Adaptive Context Graph (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +33.3 pp | 0.007813 | 0.3672 | 0.0625 | No |
| Adaptive Context Graph (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +29.2 pp | 0.01562 | 0.7031 | 0.0625 | No |
| Adaptive Context Graph (Flash) | Adaptive Context Graph (Pro) | 24 | -4.2 pp | 1 | 1 | 1 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 0.00 | 0.75 | 0.75 | — | 18.18 |
| Static Dev Context Graph (Flash) | 0.00 | 1.00 | 1.00 | — | 16.48 |
| Static Dev Context Graph (Pro) | 0.00 | 1.00 | 1.00 | — | 109.32 |
| Naive BM25 RAG (Flash-Lite) | 1.00 | 0.58 | 1.58 | — | 14.80 |
| Naive BM25 RAG (Flash) | 1.00 | 0.83 | 1.83 | — | 16.36 |
| Naive BM25 RAG (Pro) | 1.00 | 0.83 | 1.83 | — | 175.09 |
| ReAct Multi-Hop Agent (Flash-Lite) | 3.58 | 3.21 | 6.79 | — | 65.81 |
| ReAct Multi-Hop Agent (Flash) | 3.88 | 3.12 | 7.00 | — | 81.81 |
| ReAct Multi-Hop Agent (Pro) | 4.38 | 2.62 | 7.00 | — | 228.33 |
| Adaptive Context Graph (Flash-Lite) | 3.33 | 2.04 | 5.38 | — | 58.68 |
| Adaptive Context Graph (Flash) | 3.46 | 3.54 | 7.00 | — | 85.15 |
| Adaptive Context Graph (Pro) | 4.04 | 2.96 | 7.00 | — | 200.19 |
