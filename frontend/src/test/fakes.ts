import type { AnalysisGateway, VerificationGateway } from "../application/ports";
import type { AnalysisResult, LlmStatus } from "../domain/analysis";
import { bankSample } from "../domain/samples";
import type { ClarkWilsonModel, VerificationReport } from "../domain/model";

/** In-memory test double for the VerificationGateway port. */
export class FakeGateway implements VerificationGateway {
  readonly received: ClarkWilsonModel[] = [];

  constructor(private readonly outcome: VerificationReport | Error) {}

  verify(model: ClarkWilsonModel): Promise<VerificationReport> {
    this.received.push(model);
    return this.outcome instanceof Error
      ? Promise.reject(this.outcome)
      : Promise.resolve(this.outcome);
  }
}

export const compliantReport: VerificationReport = {
  is_compliant: true,
  violations: [],
  rules_checked: ["REF", "C1"],
};

export const failingReport: VerificationReport = {
  is_compliant: false,
  violations: [
    { rule_id: "C1", message: "CDI 'balance' is not checked by any IVP.", subject: "balance", severity: "error" },
    { rule_id: "E1", message: "TP 'x' is unreachable.", subject: "x", severity: "warning" },
  ],
  rules_checked: ["C1", "E1"],
};

export class FakeAnalysisGateway implements AnalysisGateway {
  readonly analyzed: string[] = [];

  constructor(
    private readonly llmStatus: LlmStatus | Error,
    private readonly outcome: AnalysisResult | Error = new Error("not scripted"),
  ) {}

  status(): Promise<LlmStatus> {
    return this.llmStatus instanceof Error
      ? Promise.reject(this.llmStatus)
      : Promise.resolve(this.llmStatus);
  }

  analyze(description: string): Promise<AnalysisResult> {
    this.analyzed.push(description);
    return this.outcome instanceof Error ? Promise.reject(this.outcome) : Promise.resolve(this.outcome);
  }
}

export const enabledStatus: LlmStatus = {
  enabled: true,
  provider: "anthropic",
  model: "claude-opus-5-5",
  error: null,
};

export const disabledStatus: LlmStatus = { enabled: false, provider: "none", model: null, error: null };

export const repairedModel: ClarkWilsonModel = { ...bankSample, certifiers: ["auditor"] };

export const analysisResult: AnalysisResult = {
  llm: "anthropic:claude-opus-5-5",
  examples_used: ["bank_branch", "payroll"],
  extracted_model: { ...bankSample, ivps: [] },
  initial_report: failingReport,
  explanations: [{ rule_id: "C1", explanation: "Balances are never reconciled.", fix: "Add a reconciliation IVP." }],
  repaired_model: repairedModel,
  final_report: compliantReport,
  rounds: [{ number: 1, rules_before: ["C1", "E1"], rules_after: [] }],
  repaired: true,
};

export const cleanAnalysis: AnalysisResult = {
  ...analysisResult,
  examples_used: [],
  initial_report: compliantReport,
  explanations: [],
  repaired_model: null,
  final_report: null,
  rounds: [],
  repaired: false,
};
