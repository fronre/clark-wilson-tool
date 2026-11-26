import { describe, expect, it } from "vitest";
import { countBySeverity, type VerificationReport } from "./model";

const report = (severities: ("error" | "warning")[]): VerificationReport => ({
  is_compliant: false,
  rules_checked: [],
  violations: severities.map((severity, i) => ({
    rule_id: `R${i}`,
    message: "m",
    subject: "s",
    severity,
  })),
});

describe("countBySeverity", () => {
  it("returns 0 for an empty report", () => {
    expect(countBySeverity(report([]), "error")).toBe(0);
  });

  it("counts only the requested severity", () => {
    const r = report(["error", "warning", "error"]);
    expect(countBySeverity(r, "error")).toBe(2);
    expect(countBySeverity(r, "warning")).toBe(1);
  });
});
