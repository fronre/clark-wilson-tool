import { describe, expect, it } from "vitest";
import { describeLlm } from "./analysis";

describe("describeLlm", () => {
  it("shows provider and model when enabled", () => {
    expect(describeLlm({ enabled: true, provider: "anthropic", model: "claude-opus-5-5", error: null })).toBe(
      "anthropic · claude-opus-5-5",
    );
  });

  it("uses placeholders when provider or model are missing", () => {
    expect(describeLlm({ enabled: true, provider: null, model: null, error: null })).toBe(
      "llm · default model",
    );
  });

  it("says not configured when disabled", () => {
    expect(describeLlm({ enabled: false, provider: "none", model: null, error: null })).toBe("not configured");
  });
});
