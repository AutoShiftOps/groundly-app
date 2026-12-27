import { AlertTriangle, CheckCircle2 } from "lucide-react";
import type { FrameworkVerification } from "../../types/groundly";

interface FrameworkSidebarStatusProps {
  verification?: FrameworkVerification;
  sourceCount: number;
  className?: string;
}

export function FrameworkSidebarStatus({
  verification,
  sourceCount,
  className = "",
}: FrameworkSidebarStatusProps) {
  const factsTotal = verification?.facts_total;
  const hasFacts =
    typeof factsTotal === "number" && Number.isFinite(factsTotal) && factsTotal > 0;
  const factsSupported = verification?.facts_supported ?? 0;
  const sourceLabel = sourceCount === 1 ? "source" : "sources";
  const label = hasFacts
    ? `${factsSupported} of ${factsTotal} facts supported · ${sourceCount} ${sourceLabel}`
    : "No facts to check";
  const StatusIcon = verification?.verified ? CheckCircle2 : AlertTriangle;
  const iconClass = verification?.verified
    ? "text-[#22f59d]"
    : "text-[#ffc142]";

  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 ${className}`}
      title={label}
      aria-label={label}
      role="img"
    >
      <StatusIcon
        className={`h-3.5 w-3.5 ${iconClass}`}
        aria-hidden="true"
      />
      <span data-testid="framework-fact-support" className="font-mono tabular-nums">
        {hasFacts ? `${factsSupported}/${factsTotal}` : "—"}
      </span>
    </span>
  );
}
