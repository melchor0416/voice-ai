import { PageHeader } from "@/components/PageHeader";

const AGENTS = [
  { name: "Receptionist", status: "live", dir: "inbound", desc: "Inbound scheduling & FAQs" },
  { name: "Insurance verification", status: "M2", dir: "outbound", desc: "Payer IVR navigation" },
  { name: "Claim follow-up", status: "M3", dir: "outbound", desc: "AR workflows" },
  { name: "Recall", status: "M3", dir: "outbound", desc: "Patient re-engagement" },
  { name: "Revenue", status: "M3", dir: "outbound", desc: "Collections assist" },
];

export default function AgentsPage() {
  return (
    <div className="max-w-3xl">
      <PageHeader
        title="Agents"
        description="Per-clinic agents — prompt editor, escalation numbers, and toggles ship with settings."
      />
      <div className="grid gap-3 sm:grid-cols-2">
        {AGENTS.map((a) => (
          <div key={a.name} className="card flex items-start justify-between gap-3">
            <div>
              <div className="font-medium text-text">{a.name}</div>
              <div className="mt-0.5 text-[10px] uppercase tracking-wide text-text3">{a.dir}</div>
              <p className="mt-2 text-[11px] text-text2">{a.desc}</p>
            </div>
            <span className={a.status === "live" ? "badge badge-green" : "badge badge-amber"}>
              {a.status}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
