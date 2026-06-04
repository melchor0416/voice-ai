export function PageHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="page-header">
      <div className="page-header-text">
        <h1 className="page-title">{title}</h1>
        {description && <p className="page-desc">{description}</p>}
      </div>
      {action && <div className="page-header-action">{action}</div>}
    </div>
  );
}

function formatPollLabel(ms: number): string {
  if (ms >= 1000) {
    const sec = ms / 1000;
    const whole = Number.isInteger(sec) ? String(sec).padStart(2, "0") : String(sec);
    return `${whole}s`;
  }
  return `${ms}ms`;
}

export function PollBadge({ ms }: { ms: number }) {
  const label = formatPollLabel(ms);
  return (
    <span className="poll-badge text-xs md:text-sm" title="Auto-refresh interval">
      <span className="live-dot h-2 w-2" />
      Live · {label}
    </span>
  );
}
