# Enterprise2SQL-Bench v4.0 — Public OOD-60 (Gemini Flash)

_95% Wilson CI & Cluster Block Bootstrap ($B=10,000$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 8.3% [3.6, 18.1] | [0.0, 25.0] | 10.0% | 0.000 (0.00 / 0.00) | 66.3% (45) | 106.2% |
| Naive BM25 RAG (Flash) | 50.0% [37.7, 62.3] | [25.0, 75.0] | 40.0% | 1.000 (1.00 / 1.00) | 23.9% (30) | 46.0% |
| Multi-Query Hybrid RAG (Flash) | 51.7% [39.3, 63.8] | [25.0, 76.7] | 42.0% | 1.000 (1.00 / 1.00) | 26.4% (29) | 46.0% |
| Static Dev Context Graph (Flash) | 25.0% [15.8, 37.2] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 9.0% (34) | 72.7% |
| ReAct Multi-Hop Agent (Flash) | 65.0% [52.4, 75.8] | [40.0, 88.3] | 58.0% | 1.000 (1.00 / 1.00) | 9.0% (21) | 44.6% |
| Adaptive Context Graph (Flash) | 73.3% [61.0, 82.9] | [56.7, 88.3] | 68.0% | 1.000 (1.00 / 1.00) | 8.4% (16) | 24.9% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 10.0% | 0.0% | 33.3% | 0.0% | 0.0% |
| Naive BM25 RAG (Flash) | 40.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| Multi-Query Hybrid RAG (Flash) | 42.0% | 3.3% | 100.0% | 100.0% | 100.0% |
| Static Dev Context Graph (Flash) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| ReAct Multi-Hop Agent (Flash) | 58.0% | 33.3% | 93.3% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash) | 68.0% | 53.3% | 86.7% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash) | Naive BM25 RAG (Flash) | 60 | +41.7 pp | <1e-6 | <1e-6 | 0.0625 | Yes |
| Pure Schema NL2SQL (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +43.3 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Pure Schema NL2SQL (Flash) | Static Dev Context Graph (Flash) | 60 | +16.7 pp | 0.001953 | 0.01172 | 0.5 | Yes |
| Pure Schema NL2SQL (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +56.7 pp | <1e-6 | <1e-6 | 0.03906 | Yes |
| Pure Schema NL2SQL (Flash) | Adaptive Context Graph (Flash) | 60 | +65.0 pp | <1e-6 | <1e-6 | 0.006348 | Yes |
| Naive BM25 RAG (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +1.7 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | Static Dev Context Graph (Flash) | 60 | -25.0 pp | 6.1e-05 | 0.000488 | 0.25 | Yes |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +15.0 pp | 0.01172 | 0.04688 | 0.625 | Yes |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +23.3 pp | 0.001312 | 0.009184 | 0.2891 | Yes |
| Multi-Query Hybrid RAG (Flash) | Static Dev Context Graph (Flash) | 60 | -26.7 pp | 3.1e-05 | 0.000279 | 0.125 | Yes |
| Multi-Query Hybrid RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +13.3 pp | 0.02148 | 0.06445 | 0.625 | No |
| Multi-Query Hybrid RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +21.7 pp | 0.00235 | 0.01175 | 0.2891 | Yes |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +40.0 pp | 1e-06 | 1e-05 | 0.125 | Yes |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 60 | +48.3 pp | <1e-6 | <1e-6 | 0.06543 | Yes |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 60 | +8.3 pp | 0.2668 | 0.5337 | 1 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.00 | 1.00 | 1.00 | — | 20.85 |
| Naive BM25 RAG (Flash) | 1.00 | 0.83 | 1.83 | — | 14.04 |
| Multi-Query Hybrid RAG (Flash) | 3.00 | 0.83 | 3.83 | — | 18.29 |
| Static Dev Context Graph (Flash) | 0.00 | 0.98 | 0.98 | — | 20.12 |
| ReAct Multi-Hop Agent (Flash) | 3.37 | 1.57 | 4.93 | — | 72.55 |
| Adaptive Context Graph (Flash) | 4.95 | 1.77 | 6.72 | — | 81.23 |


---

# Enterprise2SQL-Bench v4.0 — In-Distribution Dev-60 (Gemini Flash)

_95% Wilson CI & Cluster Block Bootstrap ($B=10,000$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 8.3% [3.6, 18.1] | [0.0, 25.0] | 10.0% | 0.000 (0.00 / 0.00) | 95.9% (45) | 135.8% |
| Naive BM25 RAG (Flash) | 58.3% [45.7, 69.9] | [33.3, 83.3] | 50.0% | 1.000 (1.00 / 1.00) | 19.8% (25) | 119.6% |
| Multi-Query Hybrid RAG (Flash) | 58.3% [45.7, 69.9] | [33.3, 83.3] | 50.0% | 1.000 (1.00 / 1.00) | 19.8% (25) | 119.6% |
| Static Dev Context Graph (Flash) | 98.3% [91.1, 99.7] | [95.0, 100.0] | 98.0% | 1.000 (1.00 / 1.00) | 19.3% (1) | 19.3% |
| ReAct Multi-Hop Agent (Flash) | 85.0% [73.9, 91.9] | [66.7, 98.3] | 82.0% | 1.000 (1.00 / 1.00) | 3.7% (9) | 17.8% |
| Adaptive Context Graph (Flash) | 90.0% [79.8, 95.3] | [78.3, 100.0] | 88.0% | 1.000 (1.00 / 1.00) | 2.6% (6) | 15.4% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 10.0% | 0.0% | 33.3% | 0.0% | 0.0% |
| Naive BM25 RAG (Flash) | 50.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| Multi-Query Hybrid RAG (Flash) | 50.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| Static Dev Context Graph (Flash) | 98.0% | 100.0% | 93.3% | 100.0% | 100.0% |
| ReAct Multi-Hop Agent (Flash) | 82.0% | 68.0% | 93.3% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash) | 88.0% | 80.0% | 93.3% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash) | Naive BM25 RAG (Flash) | 60 | +50.0 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Pure Schema NL2SQL (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +50.0 pp | <1e-6 | <1e-6 | 0.03125 | Yes |
| Pure Schema NL2SQL (Flash) | Static Dev Context Graph (Flash) | 60 | +90.0 pp | <1e-6 | <1e-6 | 0.006348 | Yes |
| Pure Schema NL2SQL (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +76.7 pp | <1e-6 | <1e-6 | 0.01172 | Yes |
| Pure Schema NL2SQL (Flash) | Adaptive Context Graph (Flash) | 60 | +81.7 pp | <1e-6 | <1e-6 | 0.006348 | Yes |
| Naive BM25 RAG (Flash) | Multi-Query Hybrid RAG (Flash) | 60 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | Static Dev Context Graph (Flash) | 60 | +40.0 pp | 1e-06 | 1e-05 | 0.2188 | Yes |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +26.7 pp | 0.000145 | 0.00087 | 0.375 | Yes |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +31.7 pp | 2.1e-05 | 0.000168 | 0.2188 | Yes |
| Multi-Query Hybrid RAG (Flash) | Static Dev Context Graph (Flash) | 60 | +40.0 pp | 1e-06 | 1e-05 | 0.2188 | Yes |
| Multi-Query Hybrid RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | +26.7 pp | 0.000145 | 0.00087 | 0.375 | Yes |
| Multi-Query Hybrid RAG (Flash) | Adaptive Context Graph (Flash) | 60 | +31.7 pp | 2.1e-05 | 0.000168 | 0.2188 | Yes |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 60 | -13.3 pp | 0.007813 | 0.03125 | 0.25 | Yes |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 60 | -8.3 pp | 0.0625 | 0.1875 | 0.5 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 60 | +5.0 pp | 0.5488 | 1 | 1 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash) | 0.00 | 1.00 | 1.00 | — | 30.91 |
| Naive BM25 RAG (Flash) | 1.00 | 0.83 | 1.83 | — | 13.46 |
| Multi-Query Hybrid RAG (Flash) | 3.00 | 0.83 | 3.83 | — | 33.74 |
| Static Dev Context Graph (Flash) | 0.00 | 0.83 | 0.83 | — | 11.73 |
| ReAct Multi-Hop Agent (Flash) | 3.53 | 1.43 | 4.97 | — | 39.55 |
| Adaptive Context Graph (Flash) | 4.47 | 1.98 | 6.45 | — | 46.76 |


---

# Enterprise2SQL-Bench v4.0 — Public OOD-60 (Gemini Flash-Lite)

_95% Wilson CI & Cluster Block Bootstrap ($B=10,000$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 15.0% [8.1, 26.1] | [0.0, 35.0] | 10.0% | 0.200 (0.13 / 0.40) | 55.2% (18) | 108.9% |
| Naive BM25 RAG (Flash-Lite) | 40.0% [28.6, 52.6] | [15.0, 66.7] | 28.0% | 0.952 (0.91 / 1.00) | 30.6% (33) | 99.9% |
| Multi-Query Hybrid RAG (Flash-Lite) | 40.0% [28.6, 52.6] | [15.0, 66.7] | 28.0% | 0.800 (0.67 / 1.00) | 30.2% (28) | 75.2% |
| Static Dev Context Graph (Flash-Lite) | 21.7% [13.1, 33.6] | [0.0, 46.7] | 26.0% | 0.000 (0.00 / 0.00) | 30.4% (27) | 100.0% |
| ReAct Multi-Hop Agent (Flash-Lite) | 38.3% [27.1, 51.0] | [15.0, 61.7] | 28.0% | 0.900 (0.90 / 0.90) | 27.0% (26) | 65.5% |
| Adaptive Context Graph (Flash-Lite) | 43.3% [31.6, 55.9] | [16.7, 70.0] | 40.0% | 0.706 (0.86 / 0.60) | 9.0% (26) | 100.0% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 10.0% | 0.0% | 33.3% | 40.0% | 0.0% |
| Naive BM25 RAG (Flash-Lite) | 28.0% | 0.0% | 93.3% | 100.0% | 0.0% |
| Multi-Query Hybrid RAG (Flash-Lite) | 28.0% | 0.0% | 93.3% | 100.0% | 0.0% |
| Static Dev Context Graph (Flash-Lite) | 26.0% | 0.0% | 86.7% | 0.0% | 0.0% |
| ReAct Multi-Hop Agent (Flash-Lite) | 28.0% | 0.0% | 73.3% | 90.0% | 60.0% |
| Adaptive Context Graph (Flash-Lite) | 40.0% | 0.0% | 100.0% | 60.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Pure Schema NL2SQL (Flash-Lite) | Naive BM25 RAG (Flash-Lite) | 60 | +25.0 pp | 6.1e-05 | 0.000915 | 0.125 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | Multi-Query Hybrid RAG (Flash-Lite) | 60 | +25.0 pp | 6.1e-05 | 0.000915 | 0.125 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | +6.7 pp | 0.3877 | 1 | 1 | No |
| Pure Schema NL2SQL (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +23.3 pp | 0.000519 | 0.005709 | 0.0625 | Yes |
| Pure Schema NL2SQL (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +28.3 pp | 7.6e-05 | 0.000988 | 0.0625 | Yes |
| Naive BM25 RAG (Flash-Lite) | Multi-Query Hybrid RAG (Flash-Lite) | 60 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | -18.3 pp | 0.003418 | 0.03076 | 0.25 | Yes |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | -1.7 pp | 1 | 1 | 0.625 | No |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +3.3 pp | 0.7539 | 1 | 1 | No |
| Multi-Query Hybrid RAG (Flash-Lite) | Static Dev Context Graph (Flash-Lite) | 60 | -18.3 pp | 0.000977 | 0.00977 | 0.25 | Yes |
| Multi-Query Hybrid RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | -1.7 pp | 1 | 1 | 0.625 | No |
| Multi-Query Hybrid RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +3.3 pp | 0.7539 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 60 | +16.7 pp | 0.02127 | 0.1702 | 0.625 | No |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +21.7 pp | 0.000244 | 0.002928 | 0.125 | Yes |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 60 | +5.0 pp | 0.5488 | 1 | 1 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL (Flash-Lite) | 0.00 | 0.50 | 0.50 | — | 4.75 |
| Naive BM25 RAG (Flash-Lite) | 1.00 | 0.82 | 1.82 | — | 5.69 |
| Multi-Query Hybrid RAG (Flash-Lite) | 3.00 | 0.75 | 3.75 | — | 8.11 |
| Static Dev Context Graph (Flash-Lite) | 0.00 | 0.87 | 0.87 | — | 6.13 |
| ReAct Multi-Hop Agent (Flash-Lite) | 2.70 | 1.70 | 4.40 | — | 18.40 |
| Adaptive Context Graph (Flash-Lite) | 3.57 | 1.53 | 5.10 | — | 19.10 |


---

# Enterprise2SQL-Bench v4.0 — 3-Tier Scaling Matched OOD-24 (Flash-Lite vs Flash vs Pro)

_95% Wilson CI & Cluster Block Bootstrap ($B=10,000$, seed=42); Exact McNemar with Holm-Bonferroni correction._

## 1. Main Accuracy, OOD Generalization & Error Severity

| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |
|---|---:|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 25.0% [12.0, 44.9] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 19.8% (10) | 35.1% |
| Static Dev Context Graph (Flash) | 25.0% [12.0, 44.9] | [0.0, 50.0] | 30.0% | 0.000 (0.00 / 0.00) | 8.0% (13) | 60.1% |
| Static Dev Context Graph (Pro) | 33.3% [18.0, 53.3] | [8.3, 58.3] | 40.0% | 0.000 (0.00 / 0.00) | 21.1% (12) | 47.7% |
| Naive BM25 RAG (Flash-Lite) | 37.5% [21.2, 57.3] | [12.5, 66.7] | 25.0% | 1.000 (1.00 / 1.00) | 30.5% (14) | 77.1% |
| Naive BM25 RAG (Flash) | 50.0% [31.4, 68.6] | [25.0, 75.0] | 40.0% | 1.000 (1.00 / 1.00) | 15.3% (12) | 35.0% |
| Naive BM25 RAG (Pro) | 50.0% [31.4, 68.6] | [25.0, 75.0] | 40.0% | 1.000 (1.00 / 1.00) | 15.3% (12) | 35.0% |
| ReAct Multi-Hop Agent (Flash-Lite) | 41.7% [24.5, 61.2] | [16.7, 66.7] | 30.0% | 0.889 (0.80 / 1.00) | 30.4% (11) | 76.2% |
| ReAct Multi-Hop Agent (Flash) | 62.5% [42.7, 78.8] | [33.3, 87.5] | 55.0% | 1.000 (1.00 / 1.00) | 9.0% (9) | 16.3% |
| ReAct Multi-Hop Agent (Pro) | 70.8% [50.8, 85.1] | [50.0, 91.7] | 65.0% | 1.000 (1.00 / 1.00) | 9.1% (7) | 32.0% |
| Adaptive Context Graph (Flash-Lite) | 41.7% [24.5, 61.2] | [16.7, 66.7] | 40.0% | 0.667 (1.00 / 0.50) | 9.0% (10) | 51.3% |
| Adaptive Context Graph (Flash) | 70.8% [50.8, 85.1] | [50.0, 91.7] | 65.0% | 1.000 (1.00 / 1.00) | 9.1% (7) | 23.1% |
| Adaptive Context Graph (Pro) | 83.3% [64.2, 93.3] | [70.8, 95.8] | 80.0% | 1.000 (1.00 / 1.00) | 9.4% (4) | 12.1% |

## 2. Stratified Accuracy by Axiom

| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |
|---|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| Static Dev Context Graph (Flash) | 30.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| Static Dev Context Graph (Pro) | 40.0% | 0.0% | 100.0% | 0.0% | 100.0% |
| Naive BM25 RAG (Flash-Lite) | 25.0% | 0.0% | 83.3% | 100.0% | 0.0% |
| Naive BM25 RAG (Flash) | 40.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| Naive BM25 RAG (Pro) | 40.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| ReAct Multi-Hop Agent (Flash-Lite) | 30.0% | 0.0% | 66.7% | 100.0% | 100.0% |
| ReAct Multi-Hop Agent (Flash) | 55.0% | 33.3% | 83.3% | 100.0% | 100.0% |
| ReAct Multi-Hop Agent (Pro) | 65.0% | 50.0% | 83.3% | 100.0% | 100.0% |
| Adaptive Context Graph (Flash-Lite) | 40.0% | 0.0% | 100.0% | 50.0% | 100.0% |
| Adaptive Context Graph (Flash) | 65.0% | 50.0% | 83.3% | 100.0% | 100.0% |
| Adaptive Context Graph (Pro) | 80.0% | 75.0% | 83.3% | 100.0% | 100.0% |

## 3. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)

| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |
|---|---|---:|---:|---:|---:|---:|:---:|
| Static Dev Context Graph (Flash-Lite) | Static Dev Context Graph (Flash) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Static Dev Context Graph (Pro) | 24 | +8.3 pp | 0.5 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Flash-Lite) | 24 | +12.5 pp | 0.375 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Flash) | 24 | +25.0 pp | 0.03125 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash-Lite) | Naive BM25 RAG (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +16.7 pp | 0.2891 | 1 | 1 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +37.5 pp | 0.01172 | 0.6563 | 0.2188 | No |
| Static Dev Context Graph (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +45.8 pp | 0.003418 | 0.2153 | 0.07031 | No |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | +16.7 pp | 0.125 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +45.8 pp | 0.003418 | 0.2153 | 0.07031 | No |
| Static Dev Context Graph (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +58.3 pp | 0.000519 | 0.03425 | 0.02148 | Yes |
| Static Dev Context Graph (Flash) | Static Dev Context Graph (Pro) | 24 | +8.3 pp | 0.5 | 1 | 1 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Flash-Lite) | 24 | +12.5 pp | 0.375 | 1 | 1 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Flash) | 24 | +25.0 pp | 0.03125 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash) | Naive BM25 RAG (Pro) | 24 | +25.0 pp | 0.03125 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +16.7 pp | 0.2891 | 1 | 1 | No |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Flash) | 24 | +37.5 pp | 0.01172 | 0.6563 | 0.2188 | No |
| Static Dev Context Graph (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +45.8 pp | 0.003418 | 0.2153 | 0.07031 | No |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | +16.7 pp | 0.125 | 1 | 0.25 | No |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Flash) | 24 | +45.8 pp | 0.003418 | 0.2153 | 0.07031 | No |
| Static Dev Context Graph (Flash) | Adaptive Context Graph (Pro) | 24 | +58.3 pp | 0.000519 | 0.03425 | 0.02148 | Yes |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Flash-Lite) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Flash) | 24 | +16.7 pp | 0.125 | 1 | 0.5 | No |
| Static Dev Context Graph (Pro) | Naive BM25 RAG (Pro) | 24 | +16.7 pp | 0.125 | 1 | 0.5 | No |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +8.3 pp | 0.6875 | 1 | 1 | No |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Flash) | 24 | +29.2 pp | 0.03906 | 1 | 0.375 | No |
| Static Dev Context Graph (Pro) | ReAct Multi-Hop Agent (Pro) | 24 | +37.5 pp | 0.01172 | 0.6563 | 0.125 | No |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | +8.3 pp | 0.5 | 1 | 0.5 | No |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Flash) | 24 | +37.5 pp | 0.01172 | 0.6563 | 0.125 | No |
| Static Dev Context Graph (Pro) | Adaptive Context Graph (Pro) | 24 | +50.0 pp | 0.001831 | 0.1172 | 0.03906 | No |
| Naive BM25 RAG (Flash-Lite) | Naive BM25 RAG (Flash) | 24 | +12.5 pp | 0.25 | 1 | 0.5 | No |
| Naive BM25 RAG (Flash-Lite) | Naive BM25 RAG (Pro) | 24 | +12.5 pp | 0.25 | 1 | 0.5 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +25.0 pp | 0.07031 | 1 | 0.375 | No |
| Naive BM25 RAG (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +33.3 pp | 0.02148 | 1 | 0.125 | No |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | +4.2 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +33.3 pp | 0.02148 | 1 | 0.125 | No |
| Naive BM25 RAG (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +45.8 pp | 0.003418 | 0.2153 | 0.03906 | No |
| Naive BM25 RAG (Flash) | Naive BM25 RAG (Pro) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | -8.3 pp | 0.5 | 1 | 0.5 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Flash) | 24 | +12.5 pp | 0.375 | 1 | 1 | No |
| Naive BM25 RAG (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +20.8 pp | 0.125 | 1 | 0.375 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | -8.3 pp | 0.5 | 1 | 0.5 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Flash) | 24 | +20.8 pp | 0.125 | 1 | 0.375 | No |
| Naive BM25 RAG (Flash) | Adaptive Context Graph (Pro) | 24 | +33.3 pp | 0.02148 | 1 | 0.125 | No |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Flash-Lite) | 24 | -8.3 pp | 0.5 | 1 | 0.5 | No |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Flash) | 24 | +12.5 pp | 0.375 | 1 | 1 | No |
| Naive BM25 RAG (Pro) | ReAct Multi-Hop Agent (Pro) | 24 | +20.8 pp | 0.125 | 1 | 0.375 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | -8.3 pp | 0.5 | 1 | 0.5 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Flash) | 24 | +20.8 pp | 0.125 | 1 | 0.375 | No |
| Naive BM25 RAG (Pro) | Adaptive Context Graph (Pro) | 24 | +33.3 pp | 0.02148 | 1 | 0.125 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | ReAct Multi-Hop Agent (Flash) | 24 | +20.8 pp | 0.125 | 1 | 0.375 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | ReAct Multi-Hop Agent (Pro) | 24 | +29.2 pp | 0.03906 | 1 | 0.125 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash-Lite) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +29.2 pp | 0.03906 | 1 | 0.125 | No |
| ReAct Multi-Hop Agent (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +41.7 pp | 0.006348 | 0.3682 | 0.03906 | No |
| ReAct Multi-Hop Agent (Flash) | ReAct Multi-Hop Agent (Pro) | 24 | +8.3 pp | 0.625 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash-Lite) | 24 | -20.8 pp | 0.125 | 1 | 0.375 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Flash) | 24 | +8.3 pp | 0.625 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Flash) | Adaptive Context Graph (Pro) | 24 | +20.8 pp | 0.125 | 1 | 0.375 | No |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Flash-Lite) | 24 | -29.2 pp | 0.03906 | 1 | 0.125 | No |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Flash) | 24 | +0.0 pp | 1 | 1 | 1 | No |
| ReAct Multi-Hop Agent (Pro) | Adaptive Context Graph (Pro) | 24 | +12.5 pp | 0.375 | 1 | 0.5 | No |
| Adaptive Context Graph (Flash-Lite) | Adaptive Context Graph (Flash) | 24 | +29.2 pp | 0.03906 | 1 | 0.125 | No |
| Adaptive Context Graph (Flash-Lite) | Adaptive Context Graph (Pro) | 24 | +41.7 pp | 0.006348 | 0.3682 | 0.03906 | No |
| Adaptive Context Graph (Flash) | Adaptive Context Graph (Pro) | 24 | +12.5 pp | 0.25 | 1 | 0.25 | No |

## 4. Efficiency Diagnostics

| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |
|---|---:|---:|---:|---:|---:|
| Static Dev Context Graph (Flash-Lite) | 0.00 | 0.88 | 0.88 | — | 6.49 |
| Static Dev Context Graph (Flash) | 0.00 | 0.96 | 0.96 | — | 20.22 |
| Static Dev Context Graph (Pro) | 0.00 | 1.00 | 1.00 | — | 142.85 |
| Naive BM25 RAG (Flash-Lite) | 1.00 | 0.83 | 1.83 | — | 5.71 |
| Naive BM25 RAG (Flash) | 1.00 | 0.83 | 1.83 | — | 13.07 |
| Naive BM25 RAG (Pro) | 1.00 | 0.83 | 1.83 | — | 84.55 |
| ReAct Multi-Hop Agent (Flash-Lite) | 2.71 | 1.88 | 4.58 | — | 19.40 |
| ReAct Multi-Hop Agent (Flash) | 3.33 | 1.62 | 4.96 | — | 72.67 |
| ReAct Multi-Hop Agent (Pro) | 3.38 | 1.62 | 5.00 | — | 220.57 |
| Adaptive Context Graph (Flash-Lite) | 3.33 | 1.54 | 4.88 | — | 18.33 |
| Adaptive Context Graph (Flash) | 4.92 | 1.75 | 6.67 | — | 86.52 |
| Adaptive Context Graph (Pro) | 5.00 | 2.00 | 7.00 | — | 163.57 |
