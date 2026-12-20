import assert from "node:assert/strict";
import test from "node:test";
import { buildAnalysisPayload } from "./analysisPayload";

const frameworks = ["pestel", "swot"];

test("business requests include the business name and supplied competitive-review context", () => {
  const payload = buildAnalysisPayload({
    mode: "business",
    idea: "  Family-owned caterer serving offices and weddings.  ",
    businessName: "  Food Mamba Catering ",
    industry: " Food & Beverage ",
    geography: "Mississauga, Ontario, Canada",
    selectedPlaceId: "place-123",
    dataSourceUrl: " https://services6.arcgis.com/example/query ",
    competitors: " Mamba Events ",
    analysisQuestion: " What can help us stand out? ",
    frameworks,
  });

  assert.deepEqual(payload, {
    idea: "Family-owned caterer serving offices and weddings.",
    mode: "business",
    businessName: "Food Mamba Catering",
    industry: "Food & Beverage",
    place_id: "place-123",
    dataSourceUrl: "https://services6.arcgis.com/example/query",
    competitors: "Mamba Events",
    analysis_question: "What can help us stand out?",
    frameworks,
    tier: "free",
  });
});

test("name-only business requests keep the business name as the analysis subject", () => {
  const payload = buildAnalysisPayload({
    mode: "business",
    idea: "",
    businessName: "Northside Bakery",
    industry: "",
    geography: "",
    selectedPlaceId: null,
    dataSourceUrl: "https://services6.arcgis.com/should-not-send",
    competitors: "  ",
    analysisQuestion: "",
    frameworks,
  });
  assert.equal(payload.idea, "Northside Bakery");
  assert.equal(payload.businessName, "Northside Bakery");
  assert.equal("competitors" in payload, false);
  assert.equal("analysis_question" in payload, false);
  assert.equal("dataSourceUrl" in payload, false);
});

test("idea mode excludes hidden business fields and Mississauga directory URL", () => {
  const payload = buildAnalysisPayload({
    mode: "idea",
    idea: "A peer-to-peer synthesizer rental marketplace",
    businessName: "Stale business name",
    industry: "Music technology",
    geography: "Mississauga, Ontario, Canada",
    selectedPlaceId: "place-123",
    dataSourceUrl: "https://services6.arcgis.com/stale/query",
    competitors: "Stale competitor",
    analysisQuestion: "Stale question",
    frameworks,
  });
  assert.deepEqual(payload, {
    idea: "A peer-to-peer synthesizer rental marketplace",
    mode: "idea",
    industry: "Music technology",
    place_id: "place-123",
    frameworks,
    tier: "free",
  });
});
