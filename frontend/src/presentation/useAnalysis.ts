import { useCallback, useEffect, useState } from "react";
import { type AnalysisResult, type LlmStatus, MIN_DESCRIPTION_LENGTH } from "../domain/analysis";
import { useAnalysisGateway } from "./gatewayContext";

export type AnalysisState =
  | { readonly status: "idle" }
  | { readonly status: "loading" }
  | { readonly status: "success"; readonly result: AnalysisResult }
  | { readonly status: "error"; readonly message: string };

const errorMessage = (error: unknown) => (error instanceof Error ? error.message : "Unknown error.");

/** Loads the LLM status once; `null` while loading. */
export function useLlmStatus(): LlmStatus | null {
  const gateway = useAnalysisGateway();
  const [status, setStatus] = useState<LlmStatus | null>(null);

  useEffect(() => {
    let active = true;
    gateway
      .status()
      .then((s) => active && setStatus(s))
      .catch((error: unknown) =>
        active && setStatus({ enabled: false, provider: null, model: null, error: errorMessage(error) }),
      );
    return () => {
      active = false;
    };
  }, [gateway]);

  return status;
}

/** State machine: idle -> loading -> success | error. */
export function useAnalysis() {
  const gateway = useAnalysisGateway();
  const [state, setState] = useState<AnalysisState>({ status: "idle" });

  const analyze = useCallback(
    async (description: string) => {
      const text = description.trim();
      if (text.length < MIN_DESCRIPTION_LENGTH) {
        setState({
          status: "error",
          message: `Describe the system in at least ${MIN_DESCRIPTION_LENGTH} characters.`,
        });
        return;
      }
      setState({ status: "loading" });
      try {
        setState({ status: "success", result: await gateway.analyze(text) });
      } catch (error) {
        setState({ status: "error", message: errorMessage(error) });
      }
    },
    [gateway],
  );

  return { state, analyze };
}
