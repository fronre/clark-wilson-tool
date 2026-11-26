import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { compliantReport, failingReport } from "../test/fakes";
import { ReportView } from "./ReportView";

describe("ReportView", () => {
  it("shows a compliant badge and no violation list", () => {
    render(<ReportView report={compliantReport} />);
    expect(screen.getByRole("status")).toHaveTextContent("Compliant with Clark–Wilson");
    expect(screen.getByText(/0 error\(s\), 0 warning\(s\)/)).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("lists rules checked", () => {
    render(<ReportView report={compliantReport} />);
    expect(screen.getByText(/rules checked: REF, C1/)).toBeInTheDocument();
  });

  it("shows a non-compliant badge and every violation", () => {
    render(<ReportView report={failingReport} />);
    expect(screen.getByRole("status")).toHaveTextContent("Not compliant");
    expect(screen.getByText(/1 error\(s\), 1 warning\(s\)/)).toBeInTheDocument();
    const items = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("C1");
    expect(items[0]).toHaveClass("error");
    expect(items[1]).toHaveClass("warning");
  });
});
