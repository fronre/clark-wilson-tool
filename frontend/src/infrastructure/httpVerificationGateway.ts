import type { VerificationGateway } from "../application/ports";
import { reportSchema } from "../application/schemas";
import type { ClarkWilsonModel, VerificationReport } from "../domain/model";
import { defaultFetch, type FetchFn, postJson, requestJson } from "./httpClient";

export { ApiError } from "./httpClient";

/** Adapter: implements the VerificationGateway port over HTTP. */
export class HttpVerificationGateway implements VerificationGateway {
  constructor(
    private readonly baseUrl: string,
    private readonly fetchFn: FetchFn = defaultFetch,
  ) {}

  verify(model: ClarkWilsonModel): Promise<VerificationReport> {
    return requestJson(
      this.fetchFn,
      `${this.baseUrl}/api/v1/models/verify`,
      reportSchema,
      postJson(model),
    );
  }
}
