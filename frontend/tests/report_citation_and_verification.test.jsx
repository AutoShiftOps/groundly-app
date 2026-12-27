// Covers the real ReportView.tsx framework sidebar: its per-framework
// facts-supported count comes from report.verification[fw], while source
// count is available in the accessible tooltip -- never a bare citation
// count or the old verified/review words.
// (PR32's own fabrication fix: the nav used to hardcode "10" next to
// Overview regardless of how many frameworks actually ran) and never a
// badge that drifts from the real verification flag.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ReportView from "../src/components/report/ReportView.tsx";
import { check, finish } from "./lib/ssr-assert.mjs";

function citations(n, startIndex = 1) {
  return Array.from({ length: n }, (_, i) => ({
    index: startIndex + i,
    source_url: `https://example.com/${startIndex + i}`,
    source_title: `Source ${startIndex + i}`,
    similarity: 0.7,
  }));
}

const report = {
  stage: "finalizing",
  frameworks_requested: ["pestel", "swot", "tam"],
  frameworks_allowed: ["pestel", "swot", "tam"],
  results: {
    pestel: { text: "PESTEL analysis [1][2][3].", citations: citations(3, 1) },
    swot: { text: "SWOT analysis [1][2][3].", citations: citations(3, 10) },
    tam: { text: "TAM analysis.", citations: [] },
  },
  verification: {
    pestel: { verified: true, facts_total: 4, facts_supported: 4, unsupported_claims: [] },
    swot: { verified: true, facts_total: 4, facts_supported: 4, unsupported_claims: [] },
    tam: { verified: false, facts_total: 0, facts_supported: 0, unsupported_claims: ["No grounded sources retrieved for this section"] },
  },
  business_metrics: {
    market_size: null, competitive_pressure: null, customer_segment: null,
    business_model_fit: null, risk_flags: null,
  },
};

const project = {
  id: "p1", title: "Test Venture", idea: "a test idea for citation counting",
  createdAt: Date.now(), versionLabel: "v1.0", report,
};

const html = renderToStaticMarkup(
  <ReportView project={project} projects={[project]} onStartNewAnalysis={() => {}} />,
);

// --- Overview nav button's own count is the real total framework count, never hardcoded ---
check("Overview nav shows the real total framework count (3), not a hardcoded 10", (() => {
  const overviewIdx = html.indexOf(">Overview<");
  const nearby = html.slice(overviewIdx, overviewIdx + 300);
  return /tabular-nums">\s*3\s*</.test(nearby.replace(/\s+/g, " "));
})());

// --- Header "N sources" reflects the real deduplicated citation count (3 + 3 + 0 = 6) ---
check("Header shows the real total citation count (6 sources)", html.includes("6 sources"));
check("Header never shows the wrong/stale total", (() => {
  const headerStart = html.indexOf("v1.0");
  const header = html.slice(headerStart, headerStart + 500);
  return header.includes("6 sources") && !header.includes("5 sources") && !header.includes("7 sources");
})());

// --- Sidebar rows show supported facts, with citation count in accessible details ---
check("PESTEL nav row shows 4/4 supported facts, not its three citations", (() => {
  const idx = html.indexOf(">PESTEL<");
  const row = html.slice(idx, idx + 900);
  return row.includes(">4/4</span>") &&
    row.includes('title="4 of 4 facts supported · 3 sources"') &&
    !row.includes(">3</span>");
})());
check("SWOT in More frameworks shows 4/4 supported facts, not its three citations", (() => {
  const idx = html.indexOf(">SWOT<");
  const row = html.slice(idx, idx + 900);
  return row.includes(">4/4</span>") &&
    row.includes('title="4 of 4 facts supported · 3 sources"') &&
    !row.includes(">3</span>");
})());
check("TAM sidebar shows an em dash and no-facts guidance, not a citation count", (() => {
  const idx = html.indexOf(">TAM SAM SOM<");
  const row = html.slice(idx, idx + 900);
  return row.includes(">—</span>") &&
    row.includes('title="No facts to check"') &&
    row.includes('aria-label="No facts to check"');
})());

// --- Core presentation order is independent of the stored/requested order; the rest is disclosed ---
check("Core frameworks are presented TAM, STP, BMC, Porter, PESTEL in order", (() => {
  const nav = html.slice(html.indexOf('aria-label="Report frameworks"'), html.indexOf('</nav>'));
  const labels = ["TAM SAM SOM", "STP", "Business Model", "Porter", "PESTEL"].map((label) => nav.indexOf(label));
  return labels.every((idx) => idx >= 0) && labels.every((idx, i) => i === 0 || labels[i - 1] < idx);
})());
check("Additional frameworks remain available in a collapsed More frameworks disclosure", html.includes("More frameworks") && html.includes("SWOT"));
check("Opt-in feedback prompts are announced without including report content", html.includes("Optional: share report feedback") && !html.includes("Decision needed:"));
check("Missing market sizing is described as unknown rather than zero", html.includes("missing data is unknown, not zero"));
check("Global scope caveat is visible even when geography is absent", html.includes("Global (global default)") && html.includes("source coverage varies"));

// --- Accessible status copy follows the facts-supported verification data ---
check("PESTEL (4/4 supported) shows an accessible facts-supported label", (() => {
  const idx = html.indexOf(">PESTEL<");
  return html.slice(idx, idx + 600).includes('aria-label="4 of 4 facts supported · 3 sources"');
})());
check("SWOT (4/4 supported) is accessible in More frameworks", html.includes("SWOT") && html.includes('aria-label="4 of 4 facts supported · 3 sources"'));
check("Overview framework cards retain their existing source-count and Verified labels", html.includes("3 sources · ") && html.includes("Verified"));
check("TAM with no facts has no-facts accessibility text", (() => {
  const idx = html.indexOf(">TAM SAM SOM<");
  const chunk = html.slice(idx, idx + 600);
  return chunk.includes('aria-label="No facts to check"');
})());

finish("ReportView sidebar facts counts reflect verification data and preserve Overview source labels");
