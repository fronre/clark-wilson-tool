import { useCallback, useState } from "react";
import { parseModel } from "../application/parseModel";
import type { ClarkWilsonModel, VerificationReport } from "../domain/model";
import { useGateway } from "./gatewayContext";

export type VerificationState =
  | { readonly status: "idle" }
  | { readonly status: "loading" }
  | {
      readonly status: "success";
      readonly report: VerificationReport;
      readonly model: ClarkWilsonModel;
    }
  | { readonly status: "error"; readonly message: string };

/** State machine: idle -> loading -> success | error. */
export function useVerification() {
  const gateway = useGateway();
  const [state, setState] = useState<VerificationState>({ status: "idle" });

  const verify = useCallback(
    async (text: string) => {
      const parsed = parseModel(text);
      if (!parsed.ok) {
        setState({ status: "error", message: parsed.error });
        return;
      }
      setState({ status: "loading" });
      try {
        const report = await gateway.verify(parsed.model);
        setState({ status: "success", report, model: parsed.model });
      } catch (error) {
        const message = error instanceof Error ? error.message : "Unknown error.";
        setState({ status: "error", message });
      }
    },
    [gateway],
  );

  return { state, verify };
}
