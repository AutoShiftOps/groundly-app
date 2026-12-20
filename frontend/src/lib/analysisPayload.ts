export type AnalysisMode = "idea" | "business";

export interface AnalysisPayloadInput {
  mode: AnalysisMode;
  idea: string;
  businessName: string;
  industry: string;
  geography: string;
  selectedPlaceId: string | null;
  dataSourceUrl: string;
  competitors: string;
  analysisQuestion: string;
  frameworks: readonly string[];
}

export interface AnalysisPayload {
  idea: string;
  mode: AnalysisMode;
  businessName?: string;
  industry?: string;
  place_id?: string;
  dataSourceUrl?: string;
  competitors?: string;
  analysis_question?: string;
  frameworks: string[];
  tier: "free";
}

export function buildAnalysisPayload(input: AnalysisPayloadInput): AnalysisPayload {
  const businessMode = input.mode === "business";
  const idea = input.idea.trim();
  const businessName = input.businessName.trim();
  const geography = input.geography.trim();
  const isMississauga = /mississauga,\s*ontario,\s*canada/i.test(geography);

  return {
    // Keep the fields distinct: the API composes the named-business query.
    // For the legacy name-only request shape, pass the business name as idea too.
    idea: idea || (businessMode ? businessName : ""),
    mode: input.mode,
    ...(businessMode && businessName ? { businessName } : {}),
    ...(input.industry.trim() ? { industry: input.industry.trim() } : {}),
    ...(geography && input.selectedPlaceId ? { place_id: input.selectedPlaceId } : {}),
    ...(businessMode && isMississauga && input.selectedPlaceId && input.dataSourceUrl.trim()
      ? { dataSourceUrl: input.dataSourceUrl.trim() }
      : {}),
    ...(businessMode && input.competitors.trim()
      ? { competitors: input.competitors.trim() }
      : {}),
    ...(businessMode && input.analysisQuestion.trim()
      ? { analysis_question: input.analysisQuestion.trim() }
      : {}),
    frameworks: [...input.frameworks],
    tier: "free",
  };
}
