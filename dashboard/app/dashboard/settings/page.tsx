"use client";

import { PageHeader } from "@/components/PageHeader";
import { useClinic } from "@/lib/hooks";

export default function SettingsPage() {
  const { data } = useClinic();
  const clinic = data?.clinic;

  return (
    <div className="max-w-2xl">
      <PageHeader
        title="Clinic settings"
        description="Business hours, Twilio number, receptionist config, and onboarding checklist."
      />
      {!clinic ? (
        <div className="empty-state">
          <p>No clinic in database</p>
          <p className="text-xs">Run make db-reset to seed demo clinic data</p>
        </div>
      ) : (
        <div className="card space-y-4 text-sm">
          <SettingRow label="Name" value={String(clinic.name)} />
          <SettingRow label="Twilio number" value={String(clinic.twilio_number)} mono />
          <SettingRow label="Hours" value={String(clinic.hours ?? "—")} />
          <SettingRow label="Address" value={String(clinic.address ?? "—")} />
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wide text-text3">
              Receptionist config
            </div>
            <pre className="transcript mt-2">{JSON.stringify(clinic.agent_config, null, 2)}</pre>
          </div>
        </div>
      )}
    </div>
  );
}

function SettingRow({
  label,
  value,
  mono,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="border-b border-white/[0.06] pb-3 last:border-0 last:pb-0">
      <div className="text-[10px] font-semibold uppercase tracking-wide text-text3">{label}</div>
      <div className={`mt-1 ${mono ? "font-mono text-xs" : ""}`}>{value}</div>
    </div>
  );
}
