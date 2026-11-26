/**
 * Domain types – mirror the backend contract. No React, no fetch here.
 */
export interface TransformationProcedure {
  readonly name: string;
  readonly reads: readonly string[];
  readonly writes: readonly string[];
  readonly validates_input: boolean;
}

export interface IntegrityVerificationProcedure {
  readonly name: string;
  readonly checks: readonly string[];
}

export interface AccessTriple {
  readonly user: string;
  readonly tp: string;
  readonly cdis: readonly string[];
}

export interface SeparationOfDuty {
  readonly first_tp: string;
  readonly second_tp: string;
}

export interface ClarkWilsonModel {
  readonly users: readonly string[];
  readonly certifiers: readonly string[];
  readonly cdis: readonly string[];
  readonly udis: readonly string[];
  readonly tps: readonly TransformationProcedure[];
  readonly ivps: readonly IntegrityVerificationProcedure[];
  readonly triples: readonly AccessTriple[];
  readonly separation_of_duties: readonly SeparationOfDuty[];
  readonly audit_log: string | null;
}

export type Severity = "error" | "warning";

export interface Violation {
  readonly rule_id: string;
  readonly message: string;
  readonly subject: string;
  readonly severity: Severity;
}

export interface VerificationReport {
  readonly is_compliant: boolean;
  readonly violations: readonly Violation[];
  readonly rules_checked: readonly string[];
}

export const countBySeverity = (report: VerificationReport, severity: Severity): number =>
  report.violations.filter((v) => v.severity === severity).length;
