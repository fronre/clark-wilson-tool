import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { createServiceContext } from "./serviceContext";

interface Clock {
  now(): number;
}

describe("createServiceContext", () => {
  const [ClockProvider, useClock] = createServiceContext<Clock>("Clock");

  it("provides the injected service", () => {
    const clock: Clock = { now: () => 42 };
    const wrapper = ({ children }: { children: ReactNode }) => (
      <ClockProvider service={clock}>{children}</ClockProvider>
    );
    expect(renderHook(() => useClock(), { wrapper }).result.current.now()).toBe(42);
  });

  it("names the missing provider in the error", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => renderHook(() => useClock())).toThrow("useClock must be used inside <ClockProvider>.");
    vi.restoreAllMocks();
  });
});
