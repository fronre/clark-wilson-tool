import { describe, expect, it } from "vitest";
import type { ClarkWilsonModel, Violation } from "../domain/model";
import { bankSample } from "../domain/samples";
import { edgePath, LAYOUT, sodPath, toGraph, violationsBySubject } from "./modelGraph";

const violation = (rule_id: string, subject: string): Violation => ({
  rule_id,
  subject,
  message: "m",
  severity: "error",
});

const empty: ClarkWilsonModel = {
  users: [],
  certifiers: [],
  cdis: [],
  udis: [],
  tps: [],
  ivps: [],
  triples: [],
  separation_of_duties: [],
  audit_log: null,
};

describe("violationsBySubject", () => {
  it("groups unique rule ids by subject", () => {
    const map = violationsBySubject([violation("C1", "a"), violation("C4", "a"), violation("C1", "a")]);
    expect(map.get("a")).toEqual(["C1", "C4"]);
    expect(map.get("b")).toBeUndefined();
  });
});

describe("toGraph – nodes", () => {
  const graph = toGraph(bankSample);
  const node = (id: string) => graph.nodes.find((n) => n.id === id);

  it("puts every element in its column", () => {
    expect(node("user:clerk")?.column).toBe(0);
    expect(node("tp:post_deposit")?.column).toBe(1);
    expect(node("data:balance")?.column).toBe(2);
    expect(node("data:deposit_form")?.column).toBe(2);
    expect(node("ivp:reconcile")?.column).toBe(3);
    expect(graph.nodes).toHaveLength(3 + 2 + 3 + 1);
  });

  it("gives each node its kind", () => {
    expect(node("user:clerk")?.kind).toBe("user");
    expect(node("user:auditor")?.kind).toBe("certifier");
    expect(node("data:balance")?.kind).toBe("cdi");
    expect(node("data:ledger")?.kind).toBe("auditLog");
    expect(node("data:deposit_form")?.kind).toBe("udi");
  });

  it("uses the layout columns and stacks rows", () => {
    expect(node("user:clerk")?.x).toBe(LAYOUT.columnX[0]);
    expect(node("ivp:reconcile")?.x).toBe(LAYOUT.columnX[3]);
    expect(node("user:manager")!.y - node("user:clerk")!.y).toBe(LAYOUT.rowGap);
  });

  it("centres short columns vertically", () => {
    // 3 rows max; the single IVP sits on the middle row
    expect(node("ivp:reconcile")?.y).toBe(LAYOUT.top + LAYOUT.rowGap);
    expect(graph.height).toBe(LAYOUT.top + 3 * LAYOUT.rowGap + LAYOUT.bottom);
  });

  it("marks violated nodes with their rule ids", () => {
    const g = toGraph(bankSample, [violation("C3", "clerk"), violation("C1", "balance")]);
    expect(g.nodes.find((n) => n.id === "user:clerk")?.violations).toEqual(["C3"]);
    expect(g.nodes.find((n) => n.id === "data:balance")?.violations).toEqual(["C1"]);
    expect(g.nodes.find((n) => n.id === "user:manager")?.violations).toEqual([]);
  });

  it("handles an empty model", () => {
    const g = toGraph(empty);
    expect(g.nodes).toEqual([]);
    expect(g.edges).toEqual([]);
    expect(g.height).toBe(LAYOUT.top + LAYOUT.rowGap + LAYOUT.bottom);
  });

  it("ignores duplicate names and UDIs also declared as CDIs", () => {
    const g = toGraph({ ...empty, users: ["a", "a"], cdis: ["x"], udis: ["x", "y"] });
    expect(g.nodes.map((n) => n.id)).toEqual(["user:a", "data:x", "data:y"]);
  });
});

describe("toGraph – edges", () => {
  const graph = toGraph(bankSample);
  const kinds = (kind: string) => graph.edges.filter((e) => e.kind === kind).map((e) => `${e.from} ${e.to}`);

  it("links users to the TPs they may run", () => {
    expect(kinds("runs")).toEqual(["user:clerk tp:post_deposit", "user:manager tp:approve_transfer"]);
  });

  it("links TPs to what they write", () => {
    expect(kinds("writes")).toContain("tp:post_deposit data:balance");
    expect(kinds("writes")).toHaveLength(4);
  });

  it("links untrusted input to the TP reading it (not trusted reads)", () => {
    expect(kinds("input")).toEqual(["data:deposit_form tp:post_deposit"]);
  });

  it("links IVPs to the data they check", () => {
    expect(kinds("checks")).toEqual(["ivp:reconcile data:balance", "ivp:reconcile data:ledger"]);
  });

  it("links conflicting TPs (separation of duty)", () => {
    expect(graph.sod).toEqual([{ id: "sod:post_deposit|approve_transfer", first: "tp:post_deposit", second: "tp:approve_transfer" }]);
  });

  it("skips links to undeclared elements and duplicates", () => {
    const g = toGraph({
      ...bankSample,
      triples: [...bankSample.triples, { user: "ghost", tp: "post_deposit", cdis: [] }, bankSample.triples[0]!],
      separation_of_duties: [{ first_tp: "post_deposit", second_tp: "ghost_tp" }],
    });
    expect(g.edges.filter((e) => e.kind === "runs")).toHaveLength(2);
    expect(g.sod).toEqual([]);
  });
});

describe("paths", () => {
  const graph = toGraph(bankSample);
  const edge = (kind: string) => graph.edges.find((e) => e.kind === kind)!;

  it("draws left-to-right edges from the right side of the source", () => {
    const d = edgePath(graph, edge("runs"));
    const clerk = graph.nodes.find((n) => n.id === "user:clerk")!;
    expect(d.startsWith(`M${clerk.x + LAYOUT.nodeWidth},${clerk.y + LAYOUT.nodeHeight / 2}`)).toBe(true);
  });

  it("draws right-to-left edges ending on the right side of the target", () => {
    const d = edgePath(graph, edge("input"));
    const tp = graph.nodes.find((n) => n.id === "tp:post_deposit")!;
    expect(d.endsWith(`${tp.x + LAYOUT.nodeWidth},${tp.y + LAYOUT.nodeHeight / 2}`)).toBe(true);
  });

  it("returns an empty path for unknown nodes", () => {
    expect(edgePath(graph, { id: "x", from: "a", to: "b", kind: "runs" })).toBe("");
    expect(sodPath(graph, { id: "x", first: "a", second: "b" }).d).toBe("");
  });

  it("bends separation-of-duty links to the left of the TP column", () => {
    const { d, labelX } = sodPath(graph, graph.sod[0]!);
    expect(d.startsWith(`M${LAYOUT.columnX[1]},`)).toBe(true);
    expect(labelX).toBeLessThan(LAYOUT.columnX[1]);
  });
});
