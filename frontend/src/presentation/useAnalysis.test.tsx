import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import type { AnalysisGateway } from "../application/ports";
import { analysisResult, enabledStatus, FakeAnalysisGateway } from "../test/fakes";
import { AnalysisGatewayProvider } from "./gatewayContext";
import { useAnalysis, useLlmStatus } from "./useAnalysis";

const wrapperFor =
  (gateway: AnalysisGateway) =>
  ({ children }: { children: ReactNode }) => (
    <AnalysisGatewayProvider gateway={gateway}>{children}</AnalysisGatewayProvider>
  );

const DESCRIPTION = "A bank where tellers post deposits.";

describe("useLlmStatus", () => {
  it("is null while loading, then the status", async () => {
    const { result } = renderHook(() => useLlmStatus(), {
      wrapper: wrapperFor(new FakeAnalysisGateway(enabledStatus)),
    });
    expect(result.current).toBeNull();
    await waitFor(() => expect(result.current).toEqual(enabledStatus));
  });

  it("turns a failed status call into a disabled status with the error", async () => {
    const { result } = renderHook(() => useLlmStatus(), {
      wrapper: wrapperFor(new FakeAnalysisGateway(new Error("Cannot reach the server."))),
    });
    await waitFor(() =>
      expect(result.current).toEqual({
        enabled: false,
        provider: null,
        model: null,
        error: "Cannot reach the server.",
      }),
    );
  });

  it("handles non-Error rejections", async () => {
    const gateway: AnalysisGateway = {
      status: () => Promise.reject("boom"),
      analyze: () => Promise.reject("unused"),
    };
    const { result } = renderHook(() => useLlmStatus(), { wrapper: wrapperFor(gateway) });
    await waitFor(() => expect(result.current?.error).toBe("Unknown error."));
  });

  it("ignores a late answer after unmount", async () => {
    let resolve!: (value: typeof enabledStatus) => void;
    const gateway: AnalysisGateway = {
      status: () => new Promise((r) => (resolve = r)),
      analyze: () => Promise.reject("unused"),
    };
    const { result, unmount } = renderHook(() => useLlmStatus(), { wrapper: wrapperFor(gateway) });
    unmount();
    await act(async () => resolve(enabledStatus));
    expect(result.current).toBeNull();
  });

  it("ignores a late failure after unmount", async () => {
    let reject!: (reason: unknown) => void;
    const gateway: AnalysisGateway = {
      status: () => new Promise((_, r) => (reject = r)),
      analyze: () => Promise.reject("unused"),
    };
    const { result, unmount } = renderHook(() => useLlmStatus(), { wrapper: wrapperFor(gateway) });
    unmount();
    await act(async () => reject(new Error("late")));
    expect(result.current).toBeNull();
  });
});

describe("useAnalysis", () => {
  it("starts idle", () => {
    const { result } = renderHook(() => useAnalysis(), {
      wrapper: wrapperFor(new FakeAnalysisGateway(enabledStatus, analysisResult)),
    });
    expect(result.current.state).toEqual({ status: "idle" });
  });

  it("sends the trimmed description and ends in success", async () => {
    const gateway = new FakeAnalysisGateway(enabledStatus, analysisResult);
    const { result } = renderHook(() => useAnalysis(), { wrapper: wrapperFor(gateway) });
    await act(() => result.current.analyze(`  ${DESCRIPTION}  `));
    expect(gateway.analyzed).toEqual([DESCRIPTION]);
    expect(result.current.state).toEqual({ status: "success", result: analysisResult });
  });

  it("refuses too-short descriptions without calling the server", async () => {
    const gateway = new FakeAnalysisGateway(enabledStatus, analysisResult);
    const { result } = renderHook(() => useAnalysis(), { wrapper: wrapperFor(gateway) });
    await act(() => result.current.analyze("   tiny   "));
    expect(gateway.analyzed).toEqual([]);
    expect(result.current.state).toEqual({
      status: "error",
      message: "Describe the system in at least 20 characters.",
    });
  });

  it("goes through loading", async () => {
    let resolve!: (r: typeof analysisResult) => void;
    const gateway: AnalysisGateway = {
      status: () => Promise.resolve(enabledStatus),
      analyze: () => new Promise((r) => (resolve = r)),
    };
    const { result } = renderHook(() => useAnalysis(), { wrapper: wrapperFor(gateway) });
    act(() => void result.current.analyze(DESCRIPTION));
    expect(result.current.state.status).toBe("loading");
    await act(async () => resolve(analysisResult));
    await waitFor(() => expect(result.current.state.status).toBe("success"));
  });

  it("exposes server errors", async () => {
    const gateway = new FakeAnalysisGateway(enabledStatus, new Error("The LLM returned invalid output"));
    const { result } = renderHook(() => useAnalysis(), { wrapper: wrapperFor(gateway) });
    await act(() => result.current.analyze(DESCRIPTION));
    expect(result.current.state).toEqual({ status: "error", message: "The LLM returned invalid output" });
  });
});
