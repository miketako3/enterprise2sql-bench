# Enterprise2SQL-Bench v4.2 — Public OOD-60 (Gemini Flash)

_95% Wilson CI & Cluster Block Bootstrap ($`B=10,000`$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.0% [0.0, 6.0] | [0.0, 0.0] | 0.0% | 0.000 (0.00 / 0.00) | 71.5% (50) | 177.8% |
| Naive BM25 RAG (Flash) | 41.7% [30.1, 54.3] | [16.7, 66.7] | 30.0% | 0.800 (0.67 / 1.00) | 22.5% (30) | 34.2% |
| Multi-Query Hybrid RAG (Flash) | 41.7% [30.1, 54.3] | [16.7, 66.7] | 30.0% | 0.800 (0.67 / 1.00) | 19.8% (30) | 34.2% |
| Static Dev Context Graph (Flash) | 25.0% [15.8, 37.2] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 9.0% (35) | 164.3% |
| ReAct Multi-Hop Agent (Flash) | 76.7% [64.6, 85.6] | [53.3, 96.7] | 72.0% | 0.952 (0.91 / 1.00) | 9.1% (13) | 53.6% |
| Adaptive Context Graph (Flash) | 83.3% [72.0, 90.7] | [63.3, 100.0] | 80.0% | 1.000 (1.00 / 1.00) | 11.0% (10) | 50.6% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Naive BM25 RAG (Flash) | 30.0% | 0.0% | 66.7% | 100.0% | 100.0% |
| Multi-Query Hybrid RAG (Flash) | 30.0% | 0.0% | 66.7% | 100.0% | 100.0% |
| Static Dev Context Graph (Flash) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| ReAct Multi-Hop Agent (Flash) | 72.0% | 56.7% | 93.3% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash) | 80.0% | 66.7% | 100.0% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash) | Naive BM25 RAG (Flash) | 60 | +41.7 pp | <1e-6 | <1e-6 | 0.0625 | Yes |
| Pure Schema NL2SQL (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +41.7 pp | <1e-6 | <1e-6 | 0.0625 | Yes |
| Pure Schema NL2SQL (Flash) | Static Dev Context Graph (Flash) | 60 | +25.0 pp | 6.1e-05 | 0.000305 | 0.25 | Yes |
| Pure Schema NL2SQL (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +76.7 pp | <1e-6 | <1e-6 | 0.000977 | Yes |
| Pure Schema NL2SQL (Flash) | Adaptive Context Graph (Flash) | 60 | +83.3 pp | <1e-6 | <1e-6 | 0.000977 | Yes |
| Naive BM25 RAG (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | Static Dev Context Graph (Flash) | 60 | -16.7 pp | 0.04139 | 0.1656 | 0.625 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +35.0 pp | <1e-6 | 7e-06 | 0.03125 | Yes |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +41.7 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Multi-Query Hybrid RAG (Flash) | Static Dev Context Graph (Flash) | 60 | -16.7 pp | 0.04139 | 0.1656 | 0.625 | No |
| Multi-Query Hybrid RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +35.0 pp | <1e-6 | 7e-06 | 0.03125 | Yes |
| Multi-Query Hybrid RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +41.7 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +51.7 pp | <1e-6 | <1e-6 | 0.03906 | Yes |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 60 | +58.3 pp | <1e-6 | <1e-6 | 0.007813 | Yes |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 60 | +6.7 pp | 0.2188 | 0.4375 | 0.625 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.00 | 1.00 | 1.00 | — | 24.63 |
| Naive BM25 RAG (Flash) | 1.00 | 0.75 | 1.75 | — | 20.23 |
| Multi-Query Hybrid RAG (Flash) | 3.00 | 0.75 | 3.75 | — | 28.48 |
| Static Dev Context Graph (Flash) | 0.00 | 1.00 | 1.00 | — | 23.45 |
| ReAct Multi-Hop Agent (Flash) | 3.83 | 3.17 | 7.00 | — | 66.36 |
| Adaptive Context Graph (Flash) | 3.38 | 3.62 | 7.00 | — | 69.74 |


---

# Enterprise2SQL-Bench v4.2 — In-Distribution Dev-60 (Gemini Flash)

_95% Wilson CI & Cluster Block Bootstrap ($`B=10,000`$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.0% [0.0, 6.0] | [0.0, 0.0] | 0.0% | 0.000 (0.00 / 0.00) | 46.2% (50) | 101.5% |
| Naive BM25 RAG (Flash) | 41.7% [30.1, 54.3] | [16.7, 68.3] | 30.0% | 0.667 (0.50 / 1.00) | 13.5% (25) | 38.0% |
| Multi-Query Hybrid RAG (Flash) | 46.7% [34.6, 59.1] | [21.7, 71.7] | 36.0% | 0.667 (0.50 / 1.00) | 13.5% (22) | 44.6% |
| Static Dev Context Graph (Flash) | 93.3% [84.1, 97.4] | [81.7, 100.0] | 92.0% | 1.000 (1.00 / 1.00) | 52.2% (4) | 67.3% |
| ReAct Multi-Hop Agent (Flash) | 80.0% [68.2, 88.2] | [56.7, 98.3] | 76.0% | 0.909 (0.83 / 1.00) | 8.2% (10) | 11.6% |
| Adaptive Context Graph (Flash) | 98.3% [91.1, 99.7] | [95.0, 100.0] | 98.0% | 1.000 (1.00 / 1.00) | 42.8% (1) | 42.8% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Naive BM25 RAG (Flash) | 30.0% | 0.0% | 40.0% | 100.0% | 80.0% |
| Multi-Query Hybrid RAG (Flash) | 36.0% | 8.0% | 46.7% | 100.0% | 80.0% |
| Static Dev Context Graph (Flash) | 92.0% | 100.0% | 100.0% | 100.0% | 80.0% |
| ReAct Multi-Hop Agent (Flash) | 76.0% | 60.0% | 93.3% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash) | 98.0% | 96.0% | 100.0% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash) | Naive BM25 RAG (Flash) | 60 | +41.7 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Pure Schema NL2SQL (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +46.7 pp | <1e-6 | <1e-6 | 0.01562 | Yes |
| Pure Schema NL2SQL (Flash) | Static Dev Context Graph (Flash) | 60 | +93.3 pp | <1e-6 | <1e-6 | 0.000488 | Yes |
| Pure Schema NL2SQL (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +80.0 pp | <1e-6 | <1e-6 | 0.001953 | Yes |
| Pure Schema NL2SQL (Flash) | Adaptive Context Graph (Flash) | 60 | +98.3 pp | <1e-6 | <1e-6 | 0.000488 | Yes |
| Naive BM25 RAG (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +5.0 pp | 0.25 | 0.5 | 0.5 | No |
| Naive BM25 RAG (Flash) | Static Dev Context Graph (Flash) | 60 | +51.7 pp | <1e-6 | <1e-6 | 0.07031 | Yes |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +38.3 pp | 2e-06 | 9e-06 | 0.125 | Yes |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +56.7 pp | <1e-6 | <1e-6 | 0.007813 | Yes |
| Multi-Query Hybrid RAG (Flash) | Static Dev Context Graph (Flash) | 60 | +46.7 pp | <1e-6 | 5e-06 | 0.07031 | Yes |
| Multi-Query Hybrid RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +33.3 pp | 1.1e-05 | 5.5e-05 | 0.125 | Yes |
| Multi-Query Hybrid RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +51.7 pp | <1e-6 | <1e-6 | 0.007813 | Yes |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | -13.3 pp | 0.07681 | 0.2304 | 1 | No |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 60 | +5.0 pp | 0.375 | 0.5 | 1 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 60 | +18.3 pp | 0.003418 | 0.01367 | 0.375 | Yes |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.00 | 1.00 | 1.00 | — | 22.03 |
| Naive BM25 RAG (Flash) | 1.00 | 0.67 | 1.67 | — | 21.96 |
| Multi-Query Hybrid RAG (Flash) | 3.00 | 0.67 | 3.67 | — | 28.30 |
| Static Dev Context Graph (Flash) | 0.00 | 0.83 | 0.83 | — | 17.13 |
| ReAct Multi-Hop Agent (Flash) | 3.68 | 3.32 | 7.00 | — | 66.39 |
| Adaptive Context Graph (Flash) | 3.05 | 3.92 | 6.97 | — | 61.55 |


---

# Enterprise2SQL-Bench v4.2 — Public OOD-60 (Gemini Flash-Lite)

_95% Wilson CI & Cluster Block Bootstrap ($`B=10,000`$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 10.0% [4.7, 20.1] | [0.0, 26.7] | 0.0% | 0.316 (0.21 / 0.60) | 59.1% (27) | 152.9% |
| Naive BM25 RAG (Flash-Lite) | 30.0% [19.9, 42.5] | [10.0, 51.7] | 18.0% | 0.621 (0.47 / 0.90) | 30.0% (31) | 116.8% |
| Multi-Query Hybrid RAG (Flash-Lite) | 23.3% [14.4, 35.4] | [5.0, 46.7] | 8.0% | 0.800 (0.67 / 1.00) | 30.1% (40) | 76.8% |
| Static Dev Context Graph (Flash-Lite) | 23.3% [14.4, 35.4] | [3.3, 46.7] | 18.0% | 0.345 (0.26 / 0.50) | 30.2% (27) | 140.3% |
| ReAct Multi-Hop Agent (Flash-Lite) | 45.0% [33.1, 57.5] | [21.7, 70.0] | 38.0% | 0.889 (1.00 / 0.80) | 27.4% (29) | 100.0% |
| Adaptive Context Graph (Flash-Lite) | 38.3% [27.1, 51.0] | [16.7, 61.7] | 32.0% | 0.824 (1.00 / 0.70) | 29.5% (31) | 100.0% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 0.0% | 0.0% | 0.0% | 60.0% | 0.0% |
| Naive BM25 RAG (Flash-Lite) | 18.0% | 0.0% | 46.7% | 90.0% | 40.0% |
| Multi-Query Hybrid RAG (Flash-Lite) | 8.0% | 0.0% | 20.0% | 100.0% | 20.0% |
| Static Dev Context Graph (Flash-Lite) | 18.0% | 0.0% | 60.0% | 50.0% | 0.0% |
| ReAct Multi-Hop Agent (Flash-Lite) | 38.0% | 3.3% | 93.3% | 80.0% | 80.0% |
| Adaptive Context Graph (Flash-Lite) | 32.0% | 0.0% | 80.0% | 70.0% | 80.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash-Lite) | Naive BM25 RAG (Flash-Lite) | 60 | +20.0 pp | 0.001831 | 0.02197 | 0.125 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | Multi-Query Hybrid RAG (Flash-Lite) | 60 | +13.3 pp | 0.007813 | 0.07812 | 0.0625 | No |
| Pure Schema NL2SQL (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | +13.3 pp | 0.03857 | 0.3164 | 1 | No |
| Pure Schema NL2SQL (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +35.0 pp | 6e-06 | 8.6e-05 | 0.03125 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +28.3 pp | 0.000221 | 0.003098 | 0.2188 | Yes |
| Naive BM25 RAG (Flash-Lite) | Multi-Query Hybrid RAG (Flash-Lite) | 60 | -6.7 pp | 0.2891 | 1 | 0.625 | No |
| Naive BM25 RAG (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | -6.7 pp | 0.3438 | 1 | 1 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +15.0 pp | 0.03516 | 0.3164 | 0.2188 | No |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +8.3 pp | 0.2266 | 1 | 0.6875 | No |
| Multi-Query Hybrid RAG (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | +0.0 pp | 1 | 1 | 1 | No |
| Multi-Query Hybrid RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +21.7 pp | 0.00235 | 0.02585 | 0.4531 | Yes |
| Multi-Query Hybrid RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +15.0 pp | 0.03516 | 0.3164 | 0.6875 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +21.7 pp | 0.000977 | 0.01269 | 0.0625 | Yes |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +15.0 pp | 0.03516 | 0.3164 | 0.6875 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | -6.7 pp | 0.2891 | 1 | 0.125 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 0.00 | 0.53 | 0.53 | — | 10.00 |
| Naive BM25 RAG (Flash-Lite) | 1.00 | 0.68 | 1.68 | — | 10.91 |
| Multi-Query Hybrid RAG (Flash-Lite) | 3.00 | 0.75 | 3.75 | — | 14.45 |
| Static Dev Context Graph (Flash-Lite) | 0.00 | 0.68 | 0.68 | — | 11.30 |
| ReAct Multi-Hop Agent (Flash-Lite) | 3.92 | 2.73 | 6.65 | — | 40.40 |
| Adaptive Context Graph (Flash-Lite) | 3.00 | 2.12 | 5.12 | — | 35.74 |


---

# Enterprise2SQL-Bench v4.2 — 3-Tier Scaling Matched OOD-24 (Flash-Lite vs Flash vs Pro)

_95% Wilson CI & Cluster Block Bootstrap ($`B=10,000`$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 20.8% [9.2, 40.5] | [0.0, 45.8] | 15.0% | 0.364 (0.29 / 0.50) | 29.9% (12) | 123.4% |
| Static Dev Context Graph (Flash) | 25.0% [12.0, 44.9] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 9.1% (14) | 133.1% |
| Static Dev Context Graph (Pro) | 25.0% [12.0, 44.9] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 19.7% (14) | 129.6% |
| Naive BM25 RAG (Flash-Lite) | 20.8% [9.2, 40.5] | [4.2, 41.7] | 10.0% | 0.667 (0.60 / 0.75) | 31.5% (16) | 97.7% |
| Naive BM25 RAG (Flash) | 41.7% [24.5, 61.2] | [16.7, 66.7] | 30.0% | 0.800 (0.67 / 1.00) | 18.6% (12) | 31.9% |
| Naive BM25 RAG (Pro) | 41.7% [24.5, 61.2] | [16.7, 66.7] | 30.0% | 0.800 (0.67 / 1.00) | 25.5% (12) | 39.6% |
| ReAct Multi-Hop Agent (Flash-Lite) | 41.7% [24.5, 61.2] | [16.7, 66.7] | 35.0% | 0.857 (1.00 / 0.75) | 19.6% (12) | 61.6% |
| ReAct Multi-Hop Agent (Flash) | 75.0% [55.1, 88.0] | [50.0, 100.0] | 70.0% | 1.000 (1.00 / 1.00) | 21.0% (6) | 55.9% |
| ReAct Multi-Hop Agent (Pro) | 83.3% [64.2, 93.3] | [58.3, 100.0] | 80.0% | 1.000 (1.00 / 1.00) | 32.8% (4) | 57.1% |
| Adaptive Context Graph (Flash-Lite) | 33.3% [18.0, 53.3] | [12.5, 58.3] | 35.0% | 0.400 (1.00 / 0.25) | 19.3% (12) | 98.2% |
| Adaptive Context Graph (Flash) | 83.3% [64.2, 93.3] | [62.5, 100.0] | 80.0% | 1.000 (1.00 / 1.00) | 6.8% (4) | 40.2% |
| Adaptive Context Graph (Pro) | 87.5% [69.0, 95.7] | [66.7, 100.0] | 85.0% | 1.000 (1.00 / 1.00) | 53.5% (3) | 56.0% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 15.0% | 0.0% | 50.0% | 50.0% | 0.0% |
| Static Dev Context Graph (Flash) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| Static Dev Context Graph (Pro) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| Naive BM25 RAG (Flash-Lite) | 10.0% | 0.0% | 33.3% | 75.0% | 0.0% |
| Naive BM25 RAG (Flash) | 30.0% | 0.0% | 66.7% | 100.0% | 100.0% |
| Naive BM25 RAG (Pro) | 30.0% | 0.0% | 66.7% | 100.0% | 100.0% |
| ReAct Multi-Hop Agent (Flash-Lite) | 35.0% | 0.0% | 83.3% | 75.0% | 100.0% |
| ReAct Multi-Hop Agent (Flash) | 70.0% | 50.0% | 100.0% | 100.0% | 100.0% |
| ReAct Multi-Hop Agent (Pro) | 80.0% | 66.7% | 100.0% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash-Lite) | 35.0% | 0.0% | 83.3% | 25.0% | 100.0% |
| Adaptive Context Graph (Flash) | 80.0% | 66.7% | 100.0% | 100.0% | 100.0% |
| Adaptive Context Graph (Pro) | 85.0% | 75.0% | 100.0% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Static Dev Context Graph (Flash-Lite) | Static Dev Context Graph (Flash) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Static Dev Context Graph (Pro) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Flash-Lite) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Flash) | 24 | +20.8 pp | 0.0625 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Pro) | 24 | +20.8 pp | 0.0625 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +20.8 pp | 0.0625 | 1 | 0.125 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +54.2 pp | 0.000244 | 0.01318 | 0.01562 | Yes |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +62.5 pp | 6.1e-05 | 0.003906 | 0.007813 | Yes |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | +12.5 pp | 0.4531 | 1 | 0.375 | No |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +62.5 pp | 6.1e-05 | 0.003906 | 0.003906 | Yes |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +66.7 pp | 3.1e-05 | 0.002014 | 0.003906 | Yes |
| Static Dev Context Graph (Flash) | Static Dev Context Graph (Pro) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Flash-Lite) | 24 | -4.2 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Flash) | 24 | +16.7 pp | 0.2891 | 1 | 0.625 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Pro) | 24 | +16.7 pp | 0.2891 | 1 | 0.625 | No |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +16.7 pp | 0.2188 | 1 | 0.625 | No |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 24 | +50.0 pp | 0.000488 | 0.0249 | 0.03125 | Yes |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +58.3 pp | 0.000122 | 0.00708 | 0.01562 | Yes |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | +8.3 pp | 0.625 | 1 | 1 | No |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 24 | +58.3 pp | 0.000122 | 0.00708 | 0.007813 | Yes |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Pro) | 24 | +62.5 pp | 6.1e-05 | 0.003906 | 0.007813 | Yes |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Flash-Lite) | 24 | -4.2 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Flash) | 24 | +16.7 pp | 0.2891 | 1 | 0.625 | No |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Pro) | 24 | +16.7 pp | 0.2891 | 1 | 0.625 | No |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +16.7 pp | 0.2188 | 1 | 0.625 | No |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Flash) | 24 | +50.0 pp | 0.000488 | 0.0249 | 0.03125 | Yes |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Pro) | 24 | +58.3 pp | 0.000122 | 0.00708 | 0.01562 | Yes |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | +8.3 pp | 0.625 | 1 | 1 | No |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Flash) | 24 | +58.3 pp | 0.000122 | 0.00708 | 0.007813 | Yes |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Pro) | 24 | +62.5 pp | 6.1e-05 | 0.003906 | 0.007813 | Yes |
| Naive BM25 RAG (Flash-Lite) | Naive BM25 RAG (Flash) | 24 | +20.8 pp | 0.0625 | 1 | 0.125 | No |
| Naive BM25 RAG (Flash-Lite) | Naive BM25 RAG (Pro) | 24 | +20.8 pp | 0.0625 | 1 | 0.125 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +20.8 pp | 0.125 | 1 | 0.2188 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +54.2 pp | 0.000244 | 0.01318 | 0.007813 | Yes |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +62.5 pp | 6.1e-05 | 0.003906 | 0.003906 | Yes |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | +12.5 pp | 0.4531 | 1 | 0.6875 | No |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +62.5 pp | 6.1e-05 | 0.003906 | 0.001953 | Yes |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +66.7 pp | 3.1e-05 | 0.002014 | 0.001953 | Yes |
| Naive BM25 RAG (Flash) | Naive BM25 RAG (Pro) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 24 | +33.3 pp | 0.007813 | 0.2891 | 0.125 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +41.7 pp | 0.001953 | 0.08594 | 0.0625 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | -8.3 pp | 0.625 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 24 | +41.7 pp | 0.001953 | 0.08594 | 0.03125 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Pro) | 24 | +45.8 pp | 0.000977 | 0.0459 | 0.03125 | Yes |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Flash) | 24 | +33.3 pp | 0.007813 | 0.2891 | 0.125 | No |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Pro) | 24 | +41.7 pp | 0.001953 | 0.08594 | 0.0625 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | -8.3 pp | 0.625 | 1 | 1 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Flash) | 24 | +41.7 pp | 0.001953 | 0.08594 | 0.03125 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Pro) | 24 | +45.8 pp | 0.000977 | 0.0459 | 0.03125 | Yes |
| ReAct Multi-Hop Agent (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +33.3 pp | 0.007813 | 0.2891 | 0.0625 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +41.7 pp | 0.001953 | 0.08594 | 0.03125 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | -8.3 pp | 0.625 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +41.7 pp | 0.001953 | 0.08594 | 0.01562 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +45.8 pp | 0.000977 | 0.0459 | 0.01562 | Yes |
| ReAct Multi-Hop Agent (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +8.3 pp | 0.5 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | -41.7 pp | 0.001953 | 0.08594 | 0.03125 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 24 | +8.3 pp | 0.5 | 1 | 0.5 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Pro) | 24 | +12.5 pp | 0.25 | 1 | 0.5 | No |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | -50.0 pp | 0.000488 | 0.0249 | 0.01562 | Yes |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Flash) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Pro) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| Adaptive Context Graph (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +50.0 pp | 0.000488 | 0.0249 | 0.007813 | Yes |
| Adaptive Context Graph (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +54.2 pp | 0.000244 | 0.01318 | 0.007813 | Yes |
| Adaptive Context Graph (Flash) | Adaptive Context Graph (Pro) | 24 | +4.2 pp | 1 | 1 | 1 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 0.00 | 0.71 | 0.71 | — | 11.72 |
| Static Dev Context Graph (Flash) | 0.00 | 1.00 | 1.00 | — | 22.13 |
| Static Dev Context Graph (Pro) | 0.00 | 1.00 | 1.00 | — | 112.57 |
| Naive BM25 RAG (Flash-Lite) | 1.00 | 0.79 | 1.79 | — | 10.94 |
| Naive BM25 RAG (Flash) | 1.00 | 0.75 | 1.75 | — | 19.00 |
| Naive BM25 RAG (Pro) | 1.00 | 0.75 | 1.75 | — | 150.27 |
| ReAct Multi-Hop Agent (Flash-Lite) | 3.71 | 2.88 | 6.58 | — | 41.47 |
| ReAct Multi-Hop Agent (Flash) | 3.79 | 3.21 | 7.00 | — | 67.69 |
| ReAct Multi-Hop Agent (Pro) | 4.42 | 2.58 | 7.00 | — | 186.94 |
| Adaptive Context Graph (Flash-Lite) | 2.83 | 2.54 | 5.38 | — | 38.96 |
| Adaptive Context Graph (Flash) | 3.38 | 3.62 | 7.00 | — | 70.84 |
| Adaptive Context Graph (Pro) | 4.12 | 2.88 | 7.00 | — | 169.55 |
