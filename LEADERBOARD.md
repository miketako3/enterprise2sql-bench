# Enterprise2SQL-Bench Leaderboard (Spec v4.2 · Release v0.0.1)

Interactive Web Leaderboard: **[miketako3.github.io/enterprise2sql-bench](https://miketako3.github.io/enterprise2sql-bench/)**

_Auto-generated deterministically by `scripts/build_leaderboard.py` from verified evaluation reports (`B=10,000`, `seed=42`, Wilson 95% CI & Policy-Cluster Block Bootstrap 95% CI). To submit a model or agent, see [`CONTRIBUTING.md`](./CONTRIBUTING.md)._

## Public OOD-60 (Primary)
_12 unseen OOD policy clusters × 5 tasks/cluster (N = 60, zero-oracle sandbox)_

| Rank | System | Tier | Overall Acc (95% Wilson CI) | Cluster CI | Ax.2 (Hidden) | Ax.3 (Recency) | Clarify F1 | Med Err % | Calls | Verified |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| 1 | **Adaptive Context Graph (Gemini Flash)** | `flash` | **83.3%** [72.0, 90.7] | [63.3, 100.0] | 66.7% | 100.0% | 1.000 | 11.0% | 7.0 | Ref v4.2 |
| 2 | **ReAct Multi-Hop Agent (Gemini Flash)** | `flash` | **76.7%** [64.6, 85.6] | [53.3, 96.7] | 56.7% | 93.3% | 0.952 | 9.1% | 7.0 | Ref v4.2 |
| 3 | **ReAct Multi-Hop Agent (Gemini Flash-Lite)** | `flashlite` | **45.0%** [33.1, 57.5] | [21.7, 70.0] | 3.3% | 93.3% | 0.889 | 27.4% | 6.7 | Ref v4.2 |
| 4 | **Multi-Query Hybrid RAG (Gemini Flash)** | `flash` | **41.7%** [30.1, 54.3] | [16.7, 66.7] | 0.0% | 66.7% | 0.800 | 19.8% | 3.8 | Ref v4.2 |
| 5 | **Naive BM25 RAG + SQL (Gemini Flash)** | `flash` | **41.7%** [30.1, 54.3] | [16.7, 66.7] | 0.0% | 66.7% | 0.800 | 22.5% | 1.8 | Ref v4.2 |
| 6 | **Adaptive Context Graph (Gemini Flash-Lite)** | `flashlite` | **38.3%** [27.1, 51.0] | [16.7, 61.7] | 0.0% | 80.0% | 0.824 | 29.5% | 5.1 | Ref v4.2 |
| 7 | **Naive BM25 RAG + SQL (Gemini Flash-Lite)** | `flashlite` | **30.0%** [19.9, 42.5] | [10.0, 51.7] | 0.0% | 46.7% | 0.621 | 30.0% | 1.7 | Ref v4.2 |
| 8 | **Static Dev Context Graph (Gemini Flash)** | `flash` | **25.0%** [15.8, 37.2] | [0.0, 50.0] | 0.0% | 100.0% | 0.000 | 9.0% | 1.0 | Ref v4.2 |
| 9 | **Multi-Query Hybrid RAG (Gemini Flash-Lite)** | `flashlite` | **23.3%** [14.4, 35.4] | [5.0, 46.7] | 0.0% | 20.0% | 0.800 | 30.1% | 3.8 | Ref v4.2 |
| 10 | **Static Dev Context Graph (Gemini Flash-Lite)** | `flashlite` | **23.3%** [14.4, 35.4] | [3.3, 46.7] | 0.0% | 60.0% | 0.345 | 30.2% | 0.7 | Ref v4.2 |
| 11 | **Pure Schema NL2SQL (Gemini Flash-Lite)** | `flashlite` | **10.0%** [4.7, 20.1] | [0.0, 26.7] | 0.0% | 0.0% | 0.316 | 59.1% | 0.5 | Ref v4.2 |
| 12 | **Pure Schema NL2SQL (Gemini Flash)** | `flash` | **0.0%** [0.0, 6.0] | [0.0, 0.0] | 0.0% | 0.0% | 0.000 | 71.5% | 1.0 | Ref v4.2 |

## Matched OOD-24 (3-Tier Scaling)
_Identical stratified subset across all 12 unseen OOD clusters (2/cluster, N = 24)_

| Rank | System | Tier | Overall Acc (95% Wilson CI) | Cluster CI | Ax.2 (Hidden) | Ax.3 (Recency) | Clarify F1 | Med Err % | Calls | Verified |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| 1 | **Adaptive Context Graph (Gemini Pro)** | `pro` | **87.5%** [69.0, 95.7] | [66.7, 100.0] | 75.0% | 100.0% | 1.000 | 53.5% | 7.0 | Ref v4.2 |
| 2 | **Adaptive Context Graph (Gemini Flash)** | `flash` | **83.3%** [64.2, 93.3] | [62.5, 100.0] | 66.7% | 100.0% | 1.000 | 6.8% | 7.0 | Ref v4.2 |
| 3 | **ReAct Multi-Hop Agent (Gemini Pro)** | `pro` | **83.3%** [64.2, 93.3] | [58.3, 100.0] | 66.7% | 100.0% | 1.000 | 32.8% | 7.0 | Ref v4.2 |
| 4 | **ReAct Multi-Hop Agent (Gemini Flash)** | `flash` | **75.0%** [55.1, 88.0] | [50.0, 100.0] | 50.0% | 100.0% | 1.000 | 21.0% | 7.0 | Ref v4.2 |
| 5 | **ReAct Multi-Hop Agent (Gemini Flash-Lite)** | `flashlite` | **41.7%** [24.5, 61.2] | [16.7, 66.7] | 0.0% | 83.3% | 0.857 | 19.6% | 6.6 | Ref v4.2 |
| 6 | **Naive BM25 RAG + SQL (Gemini Flash)** | `flash` | **41.7%** [24.5, 61.2] | [16.7, 66.7] | 0.0% | 66.7% | 0.800 | 18.6% | 1.8 | Ref v4.2 |
| 7 | **Naive BM25 RAG + SQL (Gemini Pro)** | `pro` | **41.7%** [24.5, 61.2] | [16.7, 66.7] | 0.0% | 66.7% | 0.800 | 25.5% | 1.8 | Ref v4.2 |
| 8 | **Adaptive Context Graph (Gemini Flash-Lite)** | `flashlite` | **33.3%** [18.0, 53.3] | [12.5, 58.3] | 0.0% | 83.3% | 0.400 | 19.3% | 5.4 | Ref v4.2 |
| 9 | **Static Dev Context Graph (Gemini Flash)** | `flash` | **25.0%** [12.0, 44.9] | [0.0, 50.0] | 0.0% | 100.0% | 0.000 | 9.1% | 1.0 | Ref v4.2 |
| 10 | **Static Dev Context Graph (Gemini Pro)** | `pro` | **25.0%** [12.0, 44.9] | [0.0, 50.0] | 0.0% | 100.0% | 0.000 | 19.7% | 1.0 | Ref v4.2 |
| 11 | **Naive BM25 RAG + SQL (Gemini Flash-Lite)** | `flashlite` | **20.8%** [9.2, 40.5] | [4.2, 41.7] | 0.0% | 33.3% | 0.667 | 31.5% | 1.8 | Ref v4.2 |
| 12 | **Static Dev Context Graph (Gemini Flash-Lite)** | `flashlite` | **20.8%** [9.2, 40.5] | [0.0, 45.8] | 0.0% | 50.0% | 0.364 | 29.9% | 0.7 | Ref v4.2 |

## In-Distribution Dev-60
_12 Dev policy clusters × 5 tasks/cluster (N = 60, measures Dev memorization vs. OOD collapse)_

| Rank | System | Tier | Overall Acc (95% Wilson CI) | Cluster CI | Ax.2 (Hidden) | Ax.3 (Recency) | Clarify F1 | Med Err % | Calls | Verified |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| 1 | **Adaptive Context Graph (Gemini Flash)** | `flash` | **98.3%** [91.1, 99.7] | [95.0, 100.0] | 96.0% | 100.0% | 1.000 | 42.8% | 7.0 | Ref v4.2 |
| 2 | **Static Dev Context Graph (Gemini Flash)** | `flash` | **93.3%** [84.1, 97.4] | [81.7, 100.0] | 100.0% | 100.0% | 1.000 | 52.2% | 0.8 | Ref v4.2 |
| 3 | **ReAct Multi-Hop Agent (Gemini Flash)** | `flash` | **80.0%** [68.2, 88.2] | [56.7, 98.3] | 60.0% | 93.3% | 0.909 | 8.2% | 7.0 | Ref v4.2 |
| 4 | **Multi-Query Hybrid RAG (Gemini Flash)** | `flash` | **46.7%** [34.6, 59.1] | [21.7, 71.7] | 8.0% | 46.7% | 0.667 | 13.5% | 3.7 | Ref v4.2 |
| 5 | **Naive BM25 RAG + SQL (Gemini Flash)** | `flash` | **41.7%** [30.1, 54.3] | [16.7, 68.3] | 0.0% | 40.0% | 0.667 | 13.5% | 1.7 | Ref v4.2 |
| 6 | **Pure Schema NL2SQL (Gemini Flash)** | `flash` | **0.0%** [0.0, 6.0] | [0.0, 0.0] | 0.0% | 0.0% | 0.000 | 46.2% | 1.0 | Ref v4.2 |

## Held-Out Private Track
_Physically isolated held-out warehouse seed, unseen chaos policies & private keys (miketako3/enterprise2sql-bench-private)_

_No verified entries published on this track yet. Open a [Leaderboard Submission Issue](https://github.com/miketako3/enterprise2sql-bench/issues/new?template=leaderboard_submission.yml) to submit an open-source `BaseAgent` adapter for isolated maintainer scoring in `miketako3/enterprise2sql-bench-private`._
