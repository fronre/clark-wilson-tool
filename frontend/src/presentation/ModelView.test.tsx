import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { toGraph } from "../application/modelGraph";
import type { ClarkWilsonModel, Violation } from "../domain/model";
import { bankSample } from "../domain/samples";
import { ModelDiagram } from "./ModelDiagram";
import { ModelTables } from "./ModelTables";
import { ModelView } from "./ModelView";

const c3: Violation = { rule_id: "C3", subject: "clerk", message: "m", severity: "error" };
const c1: Violation = { rule_id: "C1", subject: "balance", message: "m", severity: "error" };

describe("ModelDiagram", () => {
  it("draws one node per element, with an accessible label", () => {
    const { container } = render(<ModelDiagram graph={toGraph(bankSample)} label="Bank model" />);
    expect(screen.getByRole("img", { name: "Bank model" })).toBeInTheDocument();
    expect(container.querySelectorAll("g.node")).toHaveLength(9);
    expect(container.querySelectorAll("path.edge")).toHaveLength(2 + 4 + 1 + 2);
  });

  it("styles nodes by kind and shows column titles", () => {
    render(<ModelDiagram graph={toGraph(bankSample)} label="m" />);
    expect(screen.getByTestId("node-user:auditor")).toHaveClass("node-certifier");
    expect(screen.getByTestId("node-data:deposit_form")).toHaveClass("node-udi");
    expect(screen.getByTestId("node-data:ledger")).toHaveClass("node-auditLog");
    expect(screen.getByText("PROCEDURES (TP)")).toBeInTheDocument();
  });

  it("highlights violated nodes with their rules", () => {
    render(<ModelDiagram graph={toGraph(bankSample, [c3])} label="m" />);
    const clerk = screen.getByTestId("node-user:clerk");
    expect(clerk).toHaveClass("violated");
    expect(within(clerk).getByText("user · C3")).toBeInTheDocument();
    expect(screen.getByTestId("node-user:manager")).not.toHaveClass("violated");
  });

  it("draws separation-of-duty links and the legend", () => {
    render(<ModelDiagram graph={toGraph(bankSample)} label="m" />);
    expect(within(screen.getByTestId("sod:post_deposit|approve_transfer")).getByText("SoD")).toBeInTheDocument();
    expect(screen.getByText("red border = violation")).toBeInTheDocument();
  });

  it("shortens very long names", () => {
    const long = "a_really_long_procedure_name_here";
    const model: ClarkWilsonModel = { ...bankSample, users: [long], triples: [] };
    render(<ModelDiagram graph={toGraph(model)} label="m" />);
    expect(screen.getByText("a_really_long_procedur…")).toBeInTheDocument();
  });
});

describe("ModelTables", () => {
  it("shows every part of the model", () => {
    render(<ModelTables model={bankSample} violations={[]} />);
    for (const title of ["Users", "Data items", "Transformation procedures (TP)", "Integrity checks (IVP)",
      "Who may run what (triples)", "Separation of duty"]) {
      expect(screen.getByRole("region", { name: title })).toBeInTheDocument();
    }
    const tps = within(screen.getByRole("region", { name: "Transformation procedures (TP)" }));
    expect(tps.getByText("deposit_form")).toBeInTheDocument();
    expect(tps.getByText("yes")).toBeInTheDocument();
    expect(screen.getByText("certifier (never executes)")).toBeInTheDocument();
    expect(screen.getByText("CDI · audit log")).toBeInTheDocument();
  });

  it("flags rows that violate a rule", () => {
    render(<ModelTables model={bankSample} violations={[c3, c1]} />);
    const users = within(screen.getByRole("region", { name: "Users" }));
    expect(users.getByText("clerk").closest("tr")).toHaveClass("violated");
    expect(users.getAllByText("C3").length).toBeGreaterThan(0);
    expect(within(screen.getByRole("region", { name: "Data items" })).getByText("C1")).toBeInTheDocument();
  });

  it("says none for empty sections and uses a dash for empty lists", () => {
    const model: ClarkWilsonModel = {
      ...bankSample,
      ivps: [],
      tps: [{ name: "report", reads: [], writes: [], validates_input: false }],
      triples: [],
    };
    render(<ModelTables model={model} violations={[]} />);
    expect(within(screen.getByRole("region", { name: "Integrity checks (IVP)" })).getByText("none")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Transformation procedures (TP)" })).getAllByText("—")).toHaveLength(2);
  });
});

describe("ModelView", () => {
  it("starts on the diagram and switches to tables and back", async () => {
    const user = userEvent.setup();
    render(<ModelView model={bankSample} violations={[c3]} title="Extracted model" />);
    expect(screen.getByRole("img", { name: "Extracted model" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Diagram" })).toHaveAttribute("aria-pressed", "true");

    await user.click(screen.getByRole("button", { name: "Tables" }));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Users" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tables" })).toHaveAttribute("aria-pressed", "true");

    await user.click(screen.getByRole("button", { name: "Diagram" }));
    expect(screen.getByRole("img", { name: "Extracted model" })).toBeInTheDocument();
  });
});
