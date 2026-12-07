(() => {
  "use strict";

  const state = {
    data: null,
    track: "public_ood60",
    tier: "all",
    family: "all",
    search: "",
    sortKey: "overall_acc_pct",
    sortDir: "desc",
    expandedId: null,
  };

  const TRACK_ORDER = ["public_ood60", "public_ood24", "public_dev60", "heldout_ood"];
  const FAMILY_LABELS = {
    all: "All",
    multi_turn: "Multi-Turn",
    single_shot_rag: "Single-Shot RAG",
    static_context: "Static Graph",
    schema_only: "Schema-Only",
    custom: "Custom",
  };
  const TIER_LABELS = {
    all: "All",
    pro: "Pro",
    flash: "Flash",
    flashlite: "Flash-Lite",
    frontier: "Frontier",
    mid: "Mid",
    small: "Small",
    open_weights: "Open-Weights",
  };

  function esc(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function fmtPct(v, digits = 1) {
    return v === null || v === undefined ? "—" : `${Number(v).toFixed(digits)}%`;
  }

  function fmtNum(v, digits = 1) {
    return v === null || v === undefined ? "—" : Number(v).toFixed(digits);
  }

  function tierClass(tier) {
    if (tier === "pro" || tier === "frontier") return "tier-pro";
    if (tier === "flash" || tier === "mid") return "tier-flash";
    if (tier === "flashlite" || tier === "small") return "tier-flashlite";
    return "tier-other";
  }

  function barLevel(pct) {
    if (pct >= 75) return "high";
    if (pct >= 40) return "mid";
    return "low";
  }

  function ax2Class(pct) {
    if (pct === null || pct === undefined || pct === 0) return "ax2-zero";
    if (pct >= 60) return "ax2-high";
    return "ax2-mid";
  }

  function heatColor(pct) {
    if (pct === null || pct === undefined) return { bg: "#ece7dc", fg: "#7c7e87" };
    if (pct === 0) return { bg: "#f3dcd6", fg: "#9a2d19" };
    if (pct < 40) return { bg: "#f2dfbc", fg: "#7a4a00" };
    if (pct < 60) return { bg: "#e5e6bd", fg: "#4a5308" };
    if (pct < 80) return { bg: "#b5d8c6", fg: "#0e4d38" };
    if (pct < 100) return { bg: "#5ca686", fg: "#ffffff" };
    return { bg: "#126e51", fg: "#ffffff" };
  }

  function sortValue(entry, key) {
    const m = entry.metrics || {};
    const ax = m.by_axiom || {};
    switch (key) {
      case "rank": return entry.rank ?? 999;
      case "system_name": return (entry.system_name || "").toLowerCase();
      case "model_tier": return (entry.model_tier || "").toLowerCase();
      case "overall_acc_pct": return entry.overall_acc_pct ?? -1;
      case "axiom_2": return ax.axiom_2 ?? -1;
      case "axiom_3": return ax.axiom_3 ?? -1;
      case "clarify_f1": return m.clarify_f1 ?? -1;
      case "median_rel_error_pct": return m.median_rel_error_pct ?? 9999;
      case "mean_tool_calls": return m.mean_tool_calls ?? 9999;
      default: return entry.overall_acc_pct ?? -1;
    }
  }

  function getFilteredEntries() {
    const trackObj = state.data.tracks[state.track];
    const q = state.search.trim().toLowerCase();
    const list = (trackObj.entries || []).filter((e) => {
      if (state.tier !== "all" && e.model_tier !== state.tier) return false;
      if (state.family !== "all" && e.architecture_family !== state.family) return false;
      if (q) {
        const hay = `${e.system_name} ${e.model_id} ${e.organization} ${e.architecture}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const dir = state.sortDir === "asc" ? 1 : -1;
    list.sort((a, b) => {
      const va = sortValue(a, state.sortKey);
      const vb = sortValue(b, state.sortKey);
      if (va < vb) return -1 * dir;
      if (va > vb) return 1 * dir;
      return (a.rank ?? 999) - (b.rank ?? 999);
    });
    return list;
  }

  function renderMeta() {
    const b = state.data.benchmark;
    document.getElementById("meta-spec").textContent = `SPEC ${b.spec_version}`;
    document.getElementById("meta-release").textContent = `RELEASE v${b.release_version}`;
    document.getElementById("kpi-evals").textContent = b.reference_evaluations.toLocaleString();
    const doiEl = document.getElementById("footer-doi");
    doiEl.textContent = `DOI: ${b.doi}`;
    if (doiEl.tagName === "A") doiEl.href = `https://doi.org/${b.doi}`;

    const topOod60 = state.data.tracks.public_ood60.entries[0];
    if (topOod60) {
      document.getElementById("kpi-ood60").textContent = `${topOod60.overall_acc_pct.toFixed(1)}%`;
      document.getElementById("kpi-ood60-sub").textContent =
        `${topOod60.architecture} · Ax.2 ${fmtPct(topOod60.metrics.by_axiom.axiom_2)}`;
    }
    const topOod24 = state.data.tracks.public_ood24.entries[0];
    if (topOod24) {
      document.getElementById("kpi-ood24").textContent = `${topOod24.overall_acc_pct.toFixed(1)}%`;
      document.getElementById("kpi-ood24-sub").textContent =
        `${topOod24.architecture} · Ax.2 ${fmtPct(topOod24.metrics.by_axiom.axiom_2)}`;
    }
  }

  function renderTabs() {
    const host = document.getElementById("track-tabs");
    host.innerHTML = "";
    TRACK_ORDER.forEach((key) => {
      const t = state.data.tracks[key];
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `track-tab${state.track === key ? " active" : ""}`;
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", String(state.track === key));
      btn.innerHTML = `${esc(t.title)} <span class="track-count">${t.entries.length}</span>`;
      btn.addEventListener("click", () => {
        state.track = key;
        state.tier = "all";
        state.family = "all";
        state.expandedId = null;
        renderAll();
      });
      host.appendChild(btn);
    });
    document.getElementById("track-subtitle").textContent = state.data.tracks[state.track].subtitle;
  }

  function renderFilters() {
    const entries = state.data.tracks[state.track].entries || [];
    const tiers = ["all", ...new Set(entries.map((e) => e.model_tier))];
    const families = ["all", ...new Set(entries.map((e) => e.architecture_family))];

    const tierHost = document.getElementById("tier-filters");
    tierHost.innerHTML = "";
    tiers.forEach((t) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `filter-pill${state.tier === t ? " active" : ""}`;
      btn.textContent = TIER_LABELS[t] || t;
      btn.addEventListener("click", () => {
        state.tier = t;
        renderTable();
        renderFilters();
      });
      tierHost.appendChild(btn);
    });

    const famHost = document.getElementById("family-filters");
    famHost.innerHTML = "";
    families.forEach((f) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `filter-pill${state.family === f ? " active" : ""}`;
      btn.textContent = FAMILY_LABELS[f] || f;
      btn.addEventListener("click", () => {
        state.family = f;
        renderTable();
        renderFilters();
      });
      famHost.appendChild(btn);
    });
  }

  function buildDetailRow(entry) {
    const m = entry.metrics;
    const ax = m.by_axiom || {};
    const axioms = [
      { label: "Ax.1 Schema", val: ax.axiom_1 },
      { label: "Ax.2 Hidden Policy", val: ax.axiom_2 },
      { label: "Ax.3 False Recency", val: ax.axiom_3 },
      { label: "Ax.4 Undecidable", val: ax.axiom_4 },
      { label: "Resolved Control", val: ax.resolved_conflict },
    ];
    const axHtml = axioms
      .map((a) => {
        const pct = a.val ?? 0;
        return `
          <div class="axiom-card">
            <div class="axiom-name">${esc(a.label)}</div>
            <div class="axiom-val">${fmtPct(a.val)}</div>
            <div class="acc-bar"><div class="acc-bar-fill ${barLevel(pct)}" style="width:${pct}%"></div></div>
          </div>`;
      })
      .join("");

    const deltaHtml =
      entry.delta_ood_pp !== null && entry.delta_ood_pp !== undefined
        ? `${entry.delta_ood_pp >= 0 ? "+" : ""}${entry.delta_ood_pp.toFixed(1)} pp (Dev − OOD)`
        : "—";

    const tr = document.createElement("tr");
    tr.className = "detail-row";
    tr.innerHTML = `
      <td colspan="11">
        <div class="detail-grid">
          <div class="axiom-bars">${axHtml}</div>
          <div class="diag-meta">
            <div class="diag-item"><span>EX_sql / Exec Rate</span><strong>${fmtPct(m.ex_sql_pct)} / ${fmtPct(m.sql_exec_rate_pct)}</strong></div>
            <div class="diag-item"><span>Clarify P / R</span><strong>${fmtNum(m.clarify_precision, 2)} / ${fmtNum(m.clarify_recall, 2)}</strong></div>
            <div class="diag-item"><span>P90 Rel Error</span><strong>${fmtPct(m.p90_rel_error_pct)}</strong></div>
            <div class="diag-item"><span>Search / DWH Calls</span><strong>${fmtNum(m.mean_search_calls, 2)} / ${fmtNum(m.mean_dwh_calls, 2)}</strong></div>
            <div class="diag-item"><span>Dev → OOD Gap</span><strong>${esc(deltaHtml)}</strong></div>
            <div class="diag-item"><span>Organization &amp; Code</span><strong>${
              entry.code_url
                ? `<a href="${esc(entry.code_url)}" target="_blank" rel="noopener">${esc(entry.organization)} ↗</a>`
                : esc(entry.organization)
            }</strong></div>
          </div>
        </div>
      </td>`;
    return tr;
  }

  function renderTable() {
    const tbody = document.getElementById("leaderboard-tbody");
    const entries = getFilteredEntries();
    tbody.innerHTML = "";

    if (!entries.length) {
      if (state.track === "heldout_ood") {
        tbody.innerHTML = `
          <tr>
            <td colspan="11" class="empty-cell">
              <strong>Held-Out Private Track is open for submissions.</strong><br/>
              All held-out warehouse data, unseen chaos documents, and answer keys are physically isolated in
              <code>miketako3/enterprise2sql-bench-private</code>.<br/>
              <a href="https://github.com/miketako3/enterprise2sql-bench/issues/new?template=leaderboard_submission.yml" target="_blank" rel="noopener">Submit an open-source BaseAgent adapter &rarr;</a>
            </td>
          </tr>`;
      } else {
        tbody.innerHTML = `<tr><td colspan="11" class="empty-cell">No submissions match the active filters.</td></tr>`;
      }
      return;
    }

    const badgeText = {
      reference_v42: "Ref v4.2",
      verified_pr: "Verified PR",
      verified_heldout: "Held-Out",
      self_reported: "Self-Rep.",
    };

    entries.forEach((e) => {
      const m = e.metrics;
      const ax = m.by_axiom || {};
      const isExpanded = state.expandedId === e.submission_id;
      const rankCls = e.rank <= 3 ? ` top-${e.rank}` : "";
      const cci = e.cluster_ci_95
        ? `[${e.cluster_ci_95[0].toFixed(1)}, ${e.cluster_ci_95[1].toFixed(1)}]`
        : "—";

      const tr = document.createElement("tr");
      tr.className = `ledger-row${isExpanded ? " expanded" : ""}`;
      tr.innerHTML = `
        <td class="col-rank"><span class="rank-badge${rankCls}">${e.rank}</span></td>
        <td class="col-system">
          <div class="sys-name">${esc(e.system_name)}</div>
          <div class="sys-sub">
            <span>${esc(FAMILY_LABELS[e.architecture_family] || e.architecture_family)}</span>
            <span>·</span>
            <span>${esc(e.organization)}</span>
            ${e.max_steps ? `<span>· max_steps=${esc(e.max_steps)}</span>` : ""}
          </div>
        </td>
        <td class="col-tier"><span class="tier-tag ${tierClass(e.model_tier)}">${esc(TIER_LABELS[e.model_tier] || e.model_tier)}</span></td>
        <td class="col-num">
          <div class="acc-cell">
            <div class="acc-top">
              <span class="acc-main">${e.overall_acc_pct.toFixed(1)}%</span>
              <span class="acc-ci">[${e.wilson_ci_95[0].toFixed(1)}, ${e.wilson_ci_95[1].toFixed(1)}]</span>
            </div>
            <div class="acc-bar"><div class="acc-bar-fill ${barLevel(e.overall_acc_pct)}" style="width:${e.overall_acc_pct}%"></div></div>
          </div>
        </td>
        <td class="col-num">${esc(cci)}</td>
        <td class="col-num"><span class="ax2-pill ${ax2Class(ax.axiom_2)}">${fmtPct(ax.axiom_2)}</span></td>
        <td class="col-num">${fmtPct(ax.axiom_3)}</td>
        <td class="col-num">${fmtNum(m.clarify_f1, 3)}</td>
        <td class="col-num">${fmtPct(m.median_rel_error_pct)}</td>
        <td class="col-num">${fmtNum(m.mean_tool_calls, 1)}</td>
        <td class="col-badge"><span class="verify-badge${e.verification === "verified_heldout" ? " heldout" : ""}">${esc(badgeText[e.verification] || e.verification)}</span></td>
      `;
      tr.addEventListener("click", () => {
        state.expandedId = isExpanded ? null : e.submission_id;
        renderTable();
      });
      tbody.appendChild(tr);

      if (isExpanded) {
        tbody.appendChild(buildDetailRow(e));
      }
    });
  }

  function renderHeatmap() {
    const host = document.getElementById("heatmap-container");
    const sub = document.getElementById("heatmap-subtitle");
    const useOod24 = state.track === "public_ood24";
    const sourceKey = useOod24 ? "public_ood24" : "public_ood60";
    const entries = state.data.tracks[sourceKey].entries || [];
    const clusters = state.data.ood_clusters || [];

    sub.textContent = useOod24
      ? "Matched Public OOD-24 (n = 2 tasks/cluster) across Flash-Lite, Flash, and Gemini Pro."
      : "Public OOD-60 (n = 5 tasks/cluster) across all 12 unseen policy clusters. Hover cells for exact counts.";

    const headCells = clusters
      .map(
        (c) =>
          `<th title="${esc(c.name)} (${esc(c.id)})">${esc(c.short)}<span class="hm-ax-tag">${esc(c.axiom)}</span></th>`
      )
      .join("");

    const rows = entries
      .map((e) => {
        const byCl = e.metrics.by_policy_cluster || {};
        const cells = clusters
          .map((c) => {
            const stat = byCl[c.id];
            const pct = stat ? stat.accuracy_pct : null;
            const col = heatColor(pct);
            const tip = stat
              ? `${e.system_name} · ${c.name}: ${stat.correct}/${stat.total} (${pct.toFixed(0)}%)`
              : `${e.system_name} · ${c.name}: N/A`;
            return `<td class="hm-cell" style="background:${col.bg};color:${col.fg}" title="${esc(tip)}">${
              pct === null ? "—" : `${Math.round(pct)}`
            }</td>`;
          })
          .join("");
        return `<tr><td class="hm-row-label">${esc(e.system_name)}</td>${cells}</tr>`;
      })
      .join("");

    host.innerHTML = `
      <table class="hm-table">
        <thead><tr><th class="hm-sys-col">System (${useOod24 ? "OOD-24" : "OOD-60"})</th>${headCells}</tr></thead>
        <tbody>${rows}</tbody>
      </table>`;
  }

  function renderSignificance() {
    const host = document.getElementById("sig-list");
    const items = state.data.significance_highlights || [];
    host.innerHTML = items
      .map((s) => {
        const sign = s.delta_pp >= 0 ? "+" : "";
        return `
          <div class="sig-item">
            <div>
              <div class="sig-scope">${esc(s.scope)} · n=${s.n_paired}</div>
              <div class="sig-comp">${esc(s.comparison)}</div>
            </div>
            <div class="sig-stats">
              <div class="sig-delta${s.significant_holm ? "" : " ns"}">${sign}${s.delta_pp.toFixed(1)} pp</div>
              <div class="sig-p">Holm p ${esc(s.p_holm_display)} · Cluster ${s.clusters_won}–${s.clusters_lost} (p=${s.p_cluster_sign})</div>
            </div>
          </div>`;
      })
      .join("");
  }

  function bindControls() {
    document.getElementById("search-input").addEventListener("input", (ev) => {
      state.search = ev.target.value;
      renderTable();
    });

    document.querySelectorAll("th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.sortKey === key) {
          state.sortDir = state.sortDir === "desc" ? "asc" : "desc";
        } else {
          state.sortKey = key;
          state.sortDir = key === "median_rel_error_pct" || key === "mean_tool_calls" ? "asc" : "desc";
        }
        document.querySelectorAll("th.sortable").forEach((el) => {
          el.classList.remove("is-sorted-desc", "is-sorted-asc");
        });
        th.classList.add(state.sortDir === "desc" ? "is-sorted-desc" : "is-sorted-asc");
        renderTable();
      });
    });

    document.querySelectorAll(".copy-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const target = document.getElementById(btn.dataset.copyTarget);
        if (!target) return;
        try {
          await navigator.clipboard.writeText(target.innerText.trim());
          const prev = btn.textContent;
          btn.textContent = "Copied!";
          setTimeout(() => { btn.textContent = prev; }, 1600);
        } catch {
          btn.textContent = "Select & Copy";
        }
      });
    });
  }

  function renderAll() {
    renderMeta();
    renderTabs();
    renderFilters();
    renderTable();
    renderHeatmap();
    renderSignificance();
  }

  async function init() {
    bindControls();
    try {
      const resp = await fetch("./data/leaderboard.json", { cache: "no-cache" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.data = await resp.json();
      renderAll();
    } catch (err) {
      document.getElementById("leaderboard-tbody").innerHTML = `
        <tr><td colspan="11" class="empty-cell">Failed to load <code>./data/leaderboard.json</code> (${esc(err.message)}).</td></tr>`;
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
