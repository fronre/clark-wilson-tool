import { countBySeverity, type VerificationReport } from "../domain/model";

export function ReportView({ report }: { readonly report: VerificationReport }) {
  const errors = countBySeverity(report, "error");
  const warnings = countBySeverity(report, "warning");

  return (
    <section aria-label="Verification report" className="report">
      <p role="status" className={report.is_compliant ? "badge ok" : "badge ko"}>
        {report.is_compliant ? "Compliant with Clark–Wilson" : "Not compliant"}
      </p>
      <p className="summary">
        {errors} error(s), {warnings} warning(s) — rules checked: {report.rules_checked.join(", ")}
      </p>
      {report.violations.length > 0 && (
        <ul className="violations">
          {report.violations.map((v, i) => (
            <li key={`${v.rule_id}-${v.subject}-${i}`} className={v.severity}>
              <strong>{v.rule_id}</strong> <span className="sev">{v.severity}</span> {v.message}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
