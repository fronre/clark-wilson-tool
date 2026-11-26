import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { compliantReport, FakeGateway } from "../test/fakes";
import { GatewayProvider, useGateway } from "./gatewayContext";

describe("useGateway", () => {
  it("returns the injected gateway", () => {
    const gateway = new FakeGateway(compliantReport);
    const wrapper = ({ children }: { children: ReactNode }) => (
      <GatewayProvider gateway={gateway}>{children}</GatewayProvider>
    );
    expect(renderHook(() => useGateway(), { wrapper }).result.current).toBe(gateway);
  });

  it("throws a clear error without a provider", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => renderHook(() => useGateway())).toThrow(/inside <GatewayProvider>/);
    vi.restoreAllMocks();
  });
});
