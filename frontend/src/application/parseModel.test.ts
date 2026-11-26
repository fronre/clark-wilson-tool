import { describe, expect, it } from "vitest";
import { bankSample } from "../domain/samples";
import { parseModel } from "./parseModel";

describe("parseModel", () => {
  it("accepts the bank sample unchanged", () => {
    expect(parseModel(JSON.stringify(bankSample))).toEqual({ ok: true, model: bankSample });
  });

  it("fills defaults for an empty object", () => {
    const result = parseModel("{}");
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.model.tps).toEqual([]);
      expect(result.model.audit_log).toBeNull();
    }
  });

  it("defaults validates_input to false", () => {
    const result = parseModel('{"tps":[{"name":"t"}]}');
    expect(result.ok && result.model.tps[0]?.validates_input).toBe(false);
  });

  it("rejects invalid JSON syntax", () => {
    expect(parseModel("{oops")).toEqual({ ok: false, error: "Invalid JSON syntax." });
  });

  it("rejects unknown fields", () => {
    const result = parseModel('{"hackers":[]}');
    expect(result.ok).toBe(false);
  });

  it("reports the path of the invalid field", () => {
    const result = parseModel('{"tps":[{"name":""}]}');
    expect(result).toMatchObject({ ok: false });
    if (!result.ok) expect(result.error).toMatch(/^tps\.0\.name:/);
  });

  it("reports (root) when the whole value is wrong", () => {
    const result = parseModel("42");
    expect(result).toMatchObject({ ok: false });
    if (!result.ok) expect(result.error).toMatch(/^\(root\):/);
  });
});
