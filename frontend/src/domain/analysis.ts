import type { ClarkWilsonModel, VerificationReport } from "./model";

export interface Explanation {
  readonly rule_id: string;
  readonly explanation: string;
  readonly fix: string;
}

export interface RepairRound {
  readonly number: number;
  readonly rules_before: readonly string[];
  readonly rules_after: readonly string[];
}

export interface AnalysisResult {
  readonly llm: string;
  readonly examples_used: readonly string[];
  readonly extracted_model: ClarkWilsonModel;
  readonly initial_report: VerificationReport;
  readonly explanations: readonly Explanation[];
  readonly repaired_model: ClarkWilsonModel | null;
  readonly final_report: VerificationReport | null;
  readonly rounds: readonly RepairRound[];
  readonly repaired: boolean;
}

export interface LlmStatus {
  readonly enabled: boolean;
  readonly provider: string | null;
  readonly model: string | null;
  readonly error: string | null;
}

export const MIN_DESCRIPTION_LENGTH = 20;

export const describeLlm = (status: LlmStatus): string =>
  status.enabled ? `${status.provider ?? "llm"} · ${status.model ?? "default model"}` : "not configured";
