import { type SolutionOut, TRUST_LABELS, TRUST_REASONS_VI, type TrustReason } from "@/lib/api";

/** Verified or best effort, before anything else about a solution (services/api/app/verification/trust.py). */
export function TrustBanner({ solution }: { solution: SolutionOut }) {
  if (solution.trust === "none") return null;
  const { label, help } = TRUST_LABELS[solution.trust];
  if (solution.trust === "verified") {
    return (
      <div role="status" className="rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-emerald-900">
        <p className="font-semibold">✓ {label}</p>
        <p className="mt-1 text-sm">{help}</p>
      </div>
    );
  }
  return (
    <div role="alert" className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-amber-900">
      <p className="font-semibold">{label}</p>
      <p className="mt-1 text-sm">{help}</p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
        {(solution.trust_reasons as TrustReason[]).map((reason) => (
          <li key={reason}>{TRUST_REASONS_VI[reason]}</li>
        ))}
      </ul>
      {solution.ocr_doubts.length > 0 && (
        <p className="mt-2 text-xs">{solution.ocr_doubts.join(" ")}</p>
      )}
    </div>
  );
}
