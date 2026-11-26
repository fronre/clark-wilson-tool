import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { AnalysisGateway, VerificationGateway } from "../application/ports";
import { bankSample } from "../domain/samples";
import {
  analysisResult,
  compliantReport,
  enabledStatus,
  FakeAnalysisGateway,
  failingReport,
  FakeGateway,
} from "../test/fakes";
import { App } from "./App";
import { AnalysisGatewayProvider, GatewayProvider } from "./gatewayContext";

const renderApp = (
  gateway: VerificationGateway,
  analysis: AnalysisGateway = new FakeAnalysisGateway(enabledStatus, analysisResult),
) => {
  render(
    <GatewayProvider gateway={gateway}>
      <AnalysisGatewayProvider gateway={analysis}>
        <App />
      </AnalysisGatewayProvider>
    </GatewayProvider>,
  );
  return {
    user: userEvent.setup(),
    editor: screen.getByLabelText("System model (JSON)") as HTMLTextAreaElement,
    verifyButton: screen.getByRole("button", { name: "Verify" }),
  };
};

describe("App", () => {
  it("pre-fills the editor with the bank sample", () => {
    const { editor } = renderApp(new FakeGateway(compliantReport));
    expect(JSON.parse(editor.value)).toEqual(bankSample);
  });

  it("shows a compliant report after verifying", async () => {
    const { user, verifyButton } = renderApp(new FakeGateway(compliantReport));
    await user.click(verifyButton);
    expect(await screen.findByRole("status")).toHaveTextContent("Compliant");
  });

  it("shows violations for a non-compliant model", async () => {
    const { user, verifyButton } = renderApp(new FakeGateway(failingReport));
    await user.click(verifyButton);
    expect(await screen.findByText(/not checked by any IVP/)).toBeInTheDocument();
  });

  it("shows a validation error for invalid JSON", async () => {
    const gateway = new FakeGateway(compliantReport);
    const { user, editor, verifyButton } = renderApp(gateway);
    await user.clear(editor);
    await user.type(editor, "not json");
    await user.click(verifyButton);
    expect(screen.getByRole("alert")).toHaveTextContent("Invalid JSON syntax.");
    expect(gateway.received).toHaveLength(0);
  });

  it("disables the button while verifying", async () => {
    const gateway: VerificationGateway = { verify: () => new Promise(() => {}) };
    const { user, verifyButton } = renderApp(gateway);
    await user.click(verifyButton);
    expect(screen.getByRole("button", { name: "Verifying…" })).toBeDisabled();
  });

  it("restores the sample when clicking Load bank sample", async () => {
    const { user, editor } = renderApp(new FakeGateway(compliantReport));
    await user.clear(editor);
    await user.click(screen.getByRole("button", { name: "Load bank sample" }));
    expect(JSON.parse(editor.value)).toEqual(bankSample);
  });

  it("loads a model produced by the AI analysis into the editor", async () => {
    const { user, editor } = renderApp(new FakeGateway(compliantReport));
    await screen.findByText(/LLM: anthropic/);
    await user.type(screen.getByLabelText("System description"), "A bank where tellers post deposits.");
    await user.click(screen.getByRole("button", { name: "Analyze with AI" }));
    await user.click(await screen.findByRole("button", { name: "Open repaired model in editor" }));
    expect(JSON.parse(editor.value)).toEqual(analysisResult.repaired_model);
    expect(editor).toHaveFocus();
  });

  it("shows the verified model as a diagram and as tables", async () => {
    const { user, verifyButton } = renderApp(new FakeGateway(failingReport));
    await user.click(verifyButton);
    const diagram = await screen.findByRole("img", { name: "Verified model" });
    expect(within(diagram).getByTestId("node-data:balance")).toHaveClass("violated");
    await user.click(screen.getByRole("button", { name: "Tables" }));
    expect(screen.getByRole("region", { name: "Users" })).toBeInTheDocument();
  });
});
