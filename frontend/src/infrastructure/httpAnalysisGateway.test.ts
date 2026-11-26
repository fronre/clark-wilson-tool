import { describe, expect, it, vi } from "vitest";
import { analysisResult, enabledStatus } from "../test/fakes";
import { HttpAnalysisGateway } from "./httpAnalysisGateway";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("HttpAnalysisGateway", () => {
  it("GETs the LLM status", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json(enabledStatus));
    const status = await new HttpAnalysisGateway("http://api", fetchFn).status();
    expect(status).toEqual(enabledStatus);
    expect(fetchFn).toHaveBeenCalledWith("http://api/api/v1/llm/status", undefined);
  });

  it("POSTs the description and returns the parsed analysis", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json(analysisResult));
    const result = await new HttpAnalysisGateway("http://api", fetchFn).analyze("A bank system.");
    expect(result).toEqual(analysisResult);
    const [url, init] = fetchFn.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://api/api/v1/models/analyze");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ description: "A bank system." });
  });

  it("surfaces the server's 503 message", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json({ detail: "No LLM is configured." }, 503));
    await expect(new HttpAnalysisGateway("http://api", fetchFn).analyze("x")).rejects.toThrow(
      "No LLM is configured.",
    );
  });

  it("rejects a malformed analysis", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json({ ...analysisResult, rounds: "nope" }));
    await expect(new HttpAnalysisGateway("http://api", fetchFn).analyze("x")).rejects.toThrow(
      "unexpected response",
    );
  });

  it("uses the global fetch by default", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(enabledStatus));
    await new HttpAnalysisGateway("http://api").status();
    expect(spy).toHaveBeenCalledOnce();
    spy.mockRestore();
  });
});
