import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { TopNav } from "../src/components/workspace/TopNav.tsx";
import { check, finish } from "./lib/ssr-assert.mjs";

const html = renderToStaticMarkup(
  <TopNav activeTab="projects" onSelectTab={() => {}} onNewAnalysis={() => {}} />,
);
const mobilePanel = html.match(/<nav id="mobile-primary-navigation"[\s\S]*?<\/nav>/)?.[0] ?? "";

check(
  "mobile menu toggle is labeled, controls the panel, and starts collapsed",
  /aria-label="Open menu"/.test(html) &&
    /aria-expanded="false"/.test(html) &&
    /aria-controls="mobile-primary-navigation"/.test(html),
);
check("hamburger control is hidden at md and above", /md:hidden/.test(html));
check("mobile menu panel starts hidden until opened", /id="mobile-primary-navigation"[^>]*hidden=""/.test(html));
check("mobile menu panel contains all five workspace links", ["Analyze", "Projects", "Insights", "Market", "Reports"].every((label) => mobilePanel.includes(`>${label}</button>`)));
check("active mobile link exposes its current-page state", /aria-current="page"[^>]*>Projects<\/button>/.test(mobilePanel));
check("desktop navigation remains hidden below md and shown from md", /hidden[^>]*md:flex/.test(html));

finish("Mobile navigation SSR");
