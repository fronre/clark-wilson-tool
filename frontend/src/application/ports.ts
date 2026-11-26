import type { AnalysisResult, LlmStatus } from "../domain/analysis";
import type { ClarkWilsonModel, VerificationReport } from "../domain/model";

/**
 * Ports (Dependency Inversion): the UI depends on these abstractions,
 * not on fetch/HTTP. Infrastructure provides the concrete adapters.
 */
export interface VerificationGateway {
  verify(model: ClarkWilsonModel): Promise<VerificationReport>;
}

export interface AnalysisGateway {
  status(): Promise<LlmStatus>;
  analyze(description: string): Promise<AnalysisResult>;
}
