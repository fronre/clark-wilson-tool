import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { AnalysisGateway } from "../application/ports";
import type { ClarkWilsonModel } from "../domain/model";
import {
  analysisResult,
  cleanAnalysis,
  disabledStatus,
  enabledStatus,
  FakeAnalysisGateway,
  repairedModel,
} from "../test/fakes";
import { AnalysisPanel } from "./AnalysisPanel";
import { AnalysisGatewayProvider } from "./gatewayContext";

const DESCRIPTION = "A bank where tellers post deposits from slips.";

function setup(gateway: AnalysisGateway) {
  const onOpenModel = vi.fn<(model: ClarkWilsonModel) => void>();
  render(
    <AnalysisGatewayProvider gateway={gateway}>
      <AnalysisPanel onOpenModel={onOpenModel} />
    </AnalysisGatewayProvider>,
  );
  return { user: userEvent.setup(), onOpenModel };
}

const analyzeButton = () => screen.getByRole("button", { name: /Analyze with AI|Analyzing/ });

async function analyze(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByText(/LLM: anthropic/);
  await user.type(screen.getByLabelText("System description"), DESCRIPTION);
  await user.click(analyzeButton());
}

describe("AnalysisPanel – status", () => {
  it("shows checking, then the configured model", async () => {
    setup(new FakeAnalysisGateway(enabledStatus));
    expect(screen.getByTestId("llm-status")).toHaveTextContent("checking…");
    expect(await screen.findByText("LLM: anthropic · claude-opus-5-5")).toBeInTheDocument();
    expect(analyzeButton()).toBeEnabled();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
  });

  it("explains how to enable the LLM and disables the button", async () => {
    setup(new FakeAnalysisGateway(disabledStatus));
    expect(await screen.findByRole("note")).toHaveTextContent("CW_LLM_PROVIDER=anthropic");
    expect(screen.getByTestId("llm-status")).toHaveTextContent("not configured");
    expect(analyzeButton()).toBeDisabled();
  });

  it("shows the configuration error from the server", async () => {
    setup(new FakeAnalysisGateway({ ...disabledStatus, error: "CW_LLM_EFFORT must be one of …" }));
    expect(await screen.findByRole("note")).toHaveTextContent("CW_LLM_EFFORT must be one of");
  });
});

describe("AnalysisPanel – analysis", () => {
  it("shows extraction, explanations, repair rounds and final report", async () => {
    const gateway = new FakeAnalysisGateway(enabledStatus, analysisResult);
    const { user } = setup(gateway);
    await analyze(user);

    expect(gateway.analyzed).toEqual([DESCRIPTION]);
    expect(await screen.findByText(/few-shot examples: bank_branch, payroll/)).toBeInTheDocument();
    const reports = screen.getAllByRole("status");
    expect(reports[0]).toHaveTextContent("Not compliant");
    expect(reports[1]).toHaveTextContent("Compliant with Clark–Wilson");

    const explanations = within(screen.getByRole("list", { name: "Explanations" }));
    expect(explanations.getByText(/Balances are never reconciled/)).toBeInTheDocument();
    expect(explanations.getByText("Fix: Add a reconciliation IVP.")).toBeInTheDocument();

    const rounds = within(screen.getByRole("list", { name: "Repair rounds" }));
    expect(rounds.getByText("Round 1: C1, E1 → no violations")).toBeInTheDocument();
    expect(screen.queryByText(/stopped before every violation/)).not.toBeInTheDocument();
  });

  it("opens the extracted and repaired models in the editor", async () => {
    const { user, onOpenModel } = setup(new FakeAnalysisGateway(enabledStatus, analysisResult));
    await analyze(user);
    await user.click(await screen.findByRole("button", { name: "Open extracted model in editor" }));
    expect(onOpenModel).toHaveBeenLastCalledWith(analysisResult.extracted_model);
    await user.click(screen.getByRole("button", { name: "Open repaired model in editor" }));
    expect(onOpenModel).toHaveBeenLastCalledWith(repairedModel);
  });

  it("hides repair sections when the extraction is already clean", async () => {
    const { user } = setup(new FakeAnalysisGateway(enabledStatus, cleanAnalysis));
    await analyze(user);
    expect(await screen.findByRole("button", { name: "Open extracted model in editor" })).toBeInTheDocument();
    expect(screen.queryByText(/few-shot examples/)).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Explanations" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open repaired model in editor" })).not.toBeInTheDocument();
  });

  it("warns when the repair loop did not converge", async () => {
    const partial = {
      ...analysisResult,
      repaired: false,
      final_report: analysisResult.initial_report,
      rounds: [{ number: 1, rules_before: [], rules_after: ["C3"] }],
    };
    const { user } = setup(new FakeAnalysisGateway(enabledStatus, partial));
    await analyze(user);
    expect(await screen.findByText(/stopped before every violation was fixed/)).toBeInTheDocument();
    expect(screen.getByText("Round 1: none → C3")).toBeInTheDocument();
  });

  it("shows errors", async () => {
    const { user } = setup(new FakeAnalysisGateway(enabledStatus, new Error("Anthropic API error 401")));
    await analyze(user);
    expect(await screen.findByRole("alert")).toHaveTextContent("Anthropic API error 401");
  });

  it("disables the button while analyzing", async () => {
    const gateway: AnalysisGateway = {
      status: () => Promise.resolve(enabledStatus),
      analyze: () => new Promise(() => {}),
    };
    const { user } = setup(gateway);
    await analyze(user);
    expect(screen.getByRole("button", { name: "Analyzing…" })).toBeDisabled();
  });

  it("draws the extracted model with its violations and the repaired model", async () => {
    const { user } = setup(new FakeAnalysisGateway(enabledStatus, analysisResult));
    await analyze(user);
    const extracted = await screen.findByRole("img", { name: "Extracted model" });
    expect(within(extracted).getByTestId("node-data:balance")).toHaveClass("violated");
    const repaired = screen.getByRole("img", { name: "Repaired model" });
    expect(within(repaired).getByTestId("node-data:balance")).not.toHaveClass("violated");
  });
});
