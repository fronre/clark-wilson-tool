import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import type { VerificationGateway } from "../application/ports";
import { bankSample } from "../domain/samples";
import { compliantReport, FakeGateway } from "../test/fakes";
import { GatewayProvider } from "./gatewayContext";
import { useVerification } from "./useVerification";

const setup = (gateway: VerificationGateway) =>
  renderHook(() => useVerification(), {
    wrapper: ({ children }: { children: ReactNode }) => (
      <GatewayProvider gateway={gateway}>{children}</GatewayProvider>
    ),
  });

describe("useVerification", () => {
  it("starts idle", () => {
    expect(setup(new FakeGateway(compliantReport)).result.current.state).toEqual({
      status: "idle",
    });
  });

  it("sends the parsed model and ends in success", async () => {
    const gateway = new FakeGateway(compliantReport);
    const { result } = setup(gateway);
    await act(() => result.current.verify(JSON.stringify(bankSample)));
    expect(gateway.received).toEqual([bankSample]);
    expect(result.current.state).toEqual({ status: "success", report: compliantReport, model: bankSample });
  });

  it("goes through loading while waiting", async () => {
    let resolve!: (r: typeof compliantReport) => void;
    const gateway: VerificationGateway = {
      verify: () => new Promise((r) => (resolve = r)),
    };
    const { result } = setup(gateway);
    act(() => void result.current.verify("{}"));
    expect(result.current.state.status).toBe("loading");
    await act(async () => resolve(compliantReport));
    await waitFor(() => expect(result.current.state.status).toBe("success"));
  });

  it("does not call the gateway on invalid JSON", async () => {
    const gateway = new FakeGateway(compliantReport);
    const { result } = setup(gateway);
    await act(() => result.current.verify("{bad"));
    expect(gateway.received).toEqual([]);
    expect(result.current.state).toEqual({ status: "error", message: "Invalid JSON syntax." });
  });

  it("exposes gateway errors", async () => {
    const { result } = setup(new FakeGateway(new Error("Server down")));
    await act(() => result.current.verify("{}"));
    expect(result.current.state).toEqual({ status: "error", message: "Server down" });
  });

  it("handles non-Error rejections", async () => {
    const gateway: VerificationGateway = { verify: () => Promise.reject("boom") };
    const { result } = setup(gateway);
    await act(() => result.current.verify("{}"));
    expect(result.current.state).toEqual({ status: "error", message: "Unknown error." });
  });
});
