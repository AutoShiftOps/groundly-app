import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { FrameworkSidebarStatus } from "../src/components/report/FrameworkSidebarStatus.tsx";
import { check, finish } from "./lib/ssr-assert.mjs";

const fourOfFour = {
  verified: true,
  facts_total: 4,
  facts_supported: 4,
};

// The same shared status is used by the core-framework rail and More frameworks.
const sidebarHtml = renderToStaticMarkup(
  <div>
    <FrameworkSidebarStatus verification={fourOfFour} sourceCount={3} />
    <FrameworkSidebarStatus verification={fourOfFour} sourceCount={3} />
  </div>,
);
const visibleCounts = [...sidebarHtml.matchAll(/data-testid="framework-fact-support"[^>]*>([^<]*)<\/span>/g)].map((match) => match[1]);

check(
  "both sidebar groups show 4/4 facts supported, never a bare citation count",
  visibleCounts.length === 2 && visibleCounts.every((count) => count === "4/4"),
);
check(
  "both sidebar statuses expose the facts and three-source tooltip/accessibility label",
  (sidebarHtml.match(/4 of 4 facts supported · 3 sources/g) || []).length === 4 &&
    (sidebarHtml.match(/title="4 of 4 facts supported/g) || []).length === 2 &&
    (sidebarHtml.match(/aria-label="4 of 4 facts supported/g) || []).length === 2,
);

const zeroFactsHtml = renderToStaticMarkup(
  <FrameworkSidebarStatus
    verification={{ verified: false, facts_total: 0, facts_supported: 0 }}
    sourceCount={3}
  />,
);
check(
  "a zero fact total displays an em dash and the no-facts tooltip",
  /data-testid="framework-fact-support"[^>]*>—<\/span>/.test(zeroFactsHtml) &&
    zeroFactsHtml.includes('title="No facts to check"') &&
    zeroFactsHtml.includes('aria-label="No facts to check"'),
);

const missingFactsHtml = renderToStaticMarkup(
  <FrameworkSidebarStatus verification={{ verified: false }} sourceCount={3} />,
);
check(
  "a missing fact total also displays an em dash and the no-facts tooltip",
  /data-testid="framework-fact-support"[^>]*>—<\/span>/.test(missingFactsHtml) &&
    missingFactsHtml.includes('title="No facts to check"') &&
    missingFactsHtml.includes('aria-label="No facts to check"'),
);

finish("Framework sidebar facts-supported counts");
