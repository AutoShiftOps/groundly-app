import { Plus } from "lucide-react";

export type WorkspaceTab = "analyze" | "projects" | "insights" | "market" | "reports";

interface TopNavProps {
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  onNewAnalysis: () => void;
}

const NAV_LINKS: { id: WorkspaceTab; label: string }[] = [
  { id: "analyze", label: "Analyze" },
  { id: "projects", label: "Projects" },
  { id: "insights", label: "Insights" },
  { id: "market", label: "Market" },
  { id: "reports", label: "Reports" },
];

export function TopNav({ activeTab, onSelectTab, onNewAnalysis }: TopNavProps) {
  return (
    <header className="no-print sticky top-0 z-30 border-b border-[#4a8fff]/15 bg-[#040814]/95">
      <div className="mx-auto grid max-w-[1440px] grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-3 px-4 py-3.5 sm:px-6 md:grid-cols-[auto_minmax(0,1fr)_auto] md:gap-x-8 lg:px-8">
        {/* Zone 1: Tekharyn brand lockup */}
        <button
          type="button"
          onClick={() => onSelectTab("analyze")}
          aria-label="Tekharyn home"
          className="inline-flex items-center whitespace-nowrap shrink-0"
        >
          <img src="/brand/tekharyn-logo-dark.svg" alt="" className="h-7 w-auto" />
        </button>

        {/* Zone 2: Clean single-line text navigation links */}
        <nav
          aria-label="Primary workspace navigation"
          className="col-span-2 grid w-full grid-cols-5 items-center gap-x-1 sm:gap-x-2 md:col-span-1 md:flex md:w-auto md:justify-self-center md:gap-x-5 lg:gap-x-7"
        >
          {NAV_LINKS.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                className={`w-full border-b-2 py-1 text-center text-[11px] font-medium transition-colors whitespace-nowrap sm:text-xs md:w-auto md:text-sm ${
                  active
                    ? "border-[#4a8fff] text-white"
                    : "border-transparent text-slate-400 hover:text-slate-100"
                }`}
              >
                {item.label}
              </button>
            );
          })}
        </nav>

        {/* Zone 3: Single primary action */}
        <div className="shrink-0 justify-self-end">
          <button
            type="button"
            onClick={onNewAnalysis}
            className="btn-primary-glow inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold text-white transition-all whitespace-nowrap shrink-0"
          >
            <Plus className="h-3.5 w-3.5" />
            New Analysis
          </button>
        </div>
      </div>
    </header>
  );
}
