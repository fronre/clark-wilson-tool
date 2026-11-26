import type { AnalysisGateway } from "../application/ports";
import { analysisSchema, llmStatusSchema } from "../application/schemas";
import type { AnalysisResult, LlmStatus } from "../domain/analysis";
import { defaultFetch, type FetchFn, postJson, requestJson } from "./httpClient";

/** Adapter: implements the AnalysisGateway port over HTTP. */
export class HttpAnalysisGateway implements AnalysisGateway {
  constructor(
    private readonly baseUrl: string,
    private readonly fetchFn: FetchFn = defaultFetch,
  ) {}

  status(): Promise<LlmStatus> {
    return requestJson(this.fetchFn, `${this.baseUrl}/api/v1/llm/status`, llmStatusSchema);
  }

  analyze(description: string): Promise<AnalysisResult> {
    return requestJson(
      this.fetchFn,
      `${this.baseUrl}/api/v1/models/analyze`,
      analysisSchema,
      postJson({ description }),
    );
  }
}
