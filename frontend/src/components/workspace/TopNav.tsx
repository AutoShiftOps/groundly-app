import { useEffect, useRef, useState } from "react";
import { Menu, Plus, X } from "lucide-react";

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

function NavigationLinks({
  activeTab,
  onSelectTab,
  onSelect,
}: {
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  onSelect?: () => void;
}) {
  return (
    <>
      {NAV_LINKS.map((item) => {
        const active = activeTab === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => {
              onSelectTab(item.id);
              onSelect?.();
            }}
            aria-current={active ? "page" : undefined}
            className={`border-b-2 py-2 text-left text-sm font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#60a5fa] ${
              active
                ? "border-[#4a8fff] text-white"
                : "border-transparent text-slate-400 hover:text-slate-100"
            }`}
          >
            {item.label}
          </button>
        );
      })}
    </>
  );
}

export function TopNav({ activeTab, onSelectTab, onNewAnalysis }: TopNavProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const headerRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!mobileMenuOpen) return;

    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileMenuOpen(false);
    };
    const closeOnOutsidePointer = (event: PointerEvent) => {
      if (event.target instanceof Node && !headerRef.current?.contains(event.target)) {
        setMobileMenuOpen(false);
      }
    };

    document.addEventListener("keydown", closeOnEscape);
    document.addEventListener("pointerdown", closeOnOutsidePointer);
    return () => {
      document.removeEventListener("keydown", closeOnEscape);
      document.removeEventListener("pointerdown", closeOnOutsidePointer);
    };
  }, [mobileMenuOpen]);

  const startNewAnalysis = () => {
    setMobileMenuOpen(false);
    onNewAnalysis();
  };

  return (
    <header
      ref={headerRef}
      className="no-print sticky top-0 z-30 border-b border-[#4a8fff]/15 bg-[#040814]/95"
    >
      <div className="mx-auto flex w-full max-w-[1440px] items-center justify-between gap-3 px-4 py-2.5 sm:px-6 lg:px-8 md:grid md:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] md:justify-normal md:gap-6">
        <button
          type="button"
          onClick={() => {
            setMobileMenuOpen(false);
            onSelectTab("analyze");
          }}
          aria-label="Tekharyn home"
          title="Tekharyn"
          className="inline-flex min-w-0 shrink items-center whitespace-nowrap focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#60a5fa] md:justify-self-start"
        >
          <img src="/brand/tekharyn-logo-dark.svg" alt="" className="h-10 w-auto max-w-[150px] md:h-11 md:max-w-[170px]" />
        </button>

        <nav
          aria-label="Primary workspace navigation"
          className="hidden items-center gap-5 md:flex md:justify-self-center md:gap-5 lg:gap-7"
        >
          <NavigationLinks activeTab={activeTab} onSelectTab={onSelectTab} />
        </nav>

        <div className="ml-auto hidden shrink-0 md:ml-0 md:block md:justify-self-end">
          <button
            type="button"
            onClick={onNewAnalysis}
            className="btn-primary-glow inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold text-white transition-all whitespace-nowrap shrink-0"
          >
            <Plus className="h-3.5 w-3.5" />
            New Analysis
          </button>
        </div>

        <div className="ml-auto flex shrink-0 items-center gap-2 md:hidden">
          <button
            type="button"
            onClick={startNewAnalysis}
            aria-label="New Analysis"
            title="New Analysis"
            className="btn-primary-glow inline-flex h-10 w-10 items-center justify-center rounded-lg text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#60a5fa]"
          >
            <Plus aria-hidden="true" className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setMobileMenuOpen((open) => !open)}
            aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-primary-navigation"
            className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-slate-700 bg-slate-900/80 text-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#60a5fa]"
          >
            {mobileMenuOpen ? <X aria-hidden="true" className="h-5 w-5" /> : <Menu aria-hidden="true" className="h-5 w-5" />}
          </button>
        </div>
      </div>

      <nav
        id="mobile-primary-navigation"
        aria-label="Mobile workspace navigation"
        hidden={!mobileMenuOpen}
        className="border-t border-[#4a8fff]/15 bg-[#040814] px-4 py-2 shadow-xl md:hidden sm:px-6"
      >
        <div className="mx-auto flex w-full max-w-[1440px] flex-col">
          <NavigationLinks
            activeTab={activeTab}
            onSelectTab={onSelectTab}
            onSelect={() => setMobileMenuOpen(false)}
          />
        </div>
      </nav>
    </header>
  );
}
