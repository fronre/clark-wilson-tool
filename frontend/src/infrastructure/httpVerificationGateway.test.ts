import { describe, expect, it, vi } from "vitest";
import type { VerificationReport } from "../domain/model";
import { bankSample } from "../domain/samples";
import { ApiError, HttpVerificationGateway } from "./httpVerificationGateway";

const okReport: VerificationReport = { is_compliant: true, violations: [], rules_checked: ["C1"] };

const jsonResponse = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

describe("HttpVerificationGateway", () => {
  it("POSTs the model as JSON to the verify endpoint", async () => {
    const fetchFn = vi.fn().mockResolvedValue(jsonResponse(okReport));
    await new HttpVerificationGateway("http://api", fetchFn).verify(bankSample);

    expect(fetchFn).toHaveBeenCalledOnce();
    const [url, init] = fetchFn.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://api/api/v1/models/verify");
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({ "Content-Type": "application/json" });
    expect(JSON.parse(init.body as string)).toEqual(bankSample);
  });

  it("returns the parsed report", async () => {
    const fetchFn = vi.fn().mockResolvedValue(jsonResponse(okReport));
    const report = await new HttpVerificationGateway("http://api", fetchFn).verify(bankSample);
    expect(report).toEqual(okReport);
  });

  it("throws ApiError with status on HTTP error", async () => {
    const fetchFn = vi.fn().mockResolvedValue(jsonResponse({ detail: "x" }, 422));
    const promise = new HttpVerificationGateway("http://api", fetchFn).verify(bankSample);
    await expect(promise).rejects.toBeInstanceOf(ApiError);
    await expect(promise).rejects.toMatchObject({ status: 422 });
  });

  it("throws ApiError when the network fails", async () => {
    const fetchFn = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(
      new HttpVerificationGateway("http://api", fetchFn).verify(bankSample),
    ).rejects.toThrow("Cannot reach the server.");
  });

  it("throws ApiError when the response shape is wrong", async () => {
    const fetchFn = vi.fn().mockResolvedValue(jsonResponse({ unexpected: true }));
    await expect(
      new HttpVerificationGateway("http://api", fetchFn).verify(bankSample),
    ).rejects.toThrow("unexpected response format");
  });

  it("uses the global fetch by default", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(okReport));
    await new HttpVerificationGateway("http://api").verify(bankSample);
    expect(spy).toHaveBeenCalledOnce();
    spy.mockRestore();
  });
});
