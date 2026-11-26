import { describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { ApiError, defaultFetch, postJson, requestJson } from "./httpClient";

const schema = z.object({ ok: z.boolean() });

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("requestJson", () => {
  it("returns validated data", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json({ ok: true }));
    await expect(requestJson(fetchFn, "http://x", schema)).resolves.toEqual({ ok: true });
    expect(fetchFn).toHaveBeenCalledWith("http://x", undefined);
  });

  it("passes the request init through", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json({ ok: true }));
    const init = postJson({ a: 1 });
    await requestJson(fetchFn, "http://x", schema, init);
    expect(fetchFn).toHaveBeenCalledWith("http://x", init);
  });

  it("uses FastAPI's detail message on HTTP errors", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json({ detail: "No LLM is configured." }, 503));
    const promise = requestJson(fetchFn, "http://x", schema);
    await expect(promise).rejects.toThrow("No LLM is configured.");
    await expect(promise).rejects.toMatchObject({ status: 503 });
  });

  it("falls back to a generic message when detail is not a string", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json({ detail: [{ msg: "too short" }] }, 422));
    await expect(requestJson(fetchFn, "http://x", schema)).rejects.toThrow(
      "Server responded with status 422.",
    );
  });

  it("falls back to a generic message when the body is not JSON", async () => {
    const fetchFn = vi.fn().mockResolvedValue(new Response("<html>", { status: 500 }));
    await expect(requestJson(fetchFn, "http://x", schema)).rejects.toThrow(
      "Server responded with status 500.",
    );
  });

  it("falls back when the error body is JSON but not an object", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json("oops", 500));
    await expect(requestJson(fetchFn, "http://x", schema)).rejects.toThrow("status 500");
  });

  it("reports network failures", async () => {
    const fetchFn = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(requestJson(fetchFn, "http://x", schema)).rejects.toBeInstanceOf(ApiError);
  });

  it("rejects unexpected response shapes", async () => {
    const fetchFn = vi.fn().mockResolvedValue(json({ ok: "yes" }));
    await expect(requestJson(fetchFn, "http://x", schema)).rejects.toThrow("unexpected response");
  });
});

describe("postJson", () => {
  it("builds a JSON POST", () => {
    expect(postJson({ a: 1 })).toEqual({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: '{"a":1}',
    });
  });
});

describe("defaultFetch", () => {
  it("delegates to the global fetch", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ ok: true }));
    await defaultFetch("http://x");
    expect(spy).toHaveBeenCalledWith("http://x", undefined);
    spy.mockRestore();
  });
});
