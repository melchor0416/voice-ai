import { IvrConfidencePreview } from "@/components/Metrics";
import { PageHeader } from "@/components/PageHeader";

export default function IvrPage() {
  return (
    <div className="max-w-3xl">
      <PageHeader
        title="IVR path manager"
        description="Payer confidence grid, DTMF path viewer, and manual overrides — M2 milestone."
      />
      <div className="note note-amber mb-4">
        Requires outbound engine and <code className="font-mono text-[10px]">payer_ivr_paths</code> table.
        Green ★ &gt;0.9 · Amber &gt;0.7 · Red &lt;0.3 triggers review.
      </div>
      <IvrConfidencePreview />
      <div className="card mt-4 text-sm text-text2">
        <p className="mb-2">
          Click a payer (coming soon) to inspect DTMF path, edit delays, and apply manual overrides.
        </p>
        <p className="text-[11px] text-text3">Golden paths (★ &gt;0.9) feed the learning loop in M2.</p>
      </div>
    </div>
  );
}
