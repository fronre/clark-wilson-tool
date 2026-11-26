import type { ClarkWilsonModel, Violation } from "../domain/model";

/**
 * Pure transformation: Clark–Wilson model -> positioned graph (no React, no DOM).
 * Layout: 4 columns  USERS | PROCEDURES (TP) | DATA (CDI/UDI) | CHECKS (IVP).
 */
export type NodeKind = "user" | "certifier" | "tp" | "cdi" | "auditLog" | "udi" | "ivp";
export type EdgeKind = "runs" | "writes" | "input" | "checks";

export interface GraphNode {
  readonly id: string;
  readonly name: string;
  readonly kind: NodeKind;
  readonly column: 0 | 1 | 2 | 3;
  readonly x: number;
  readonly y: number;
  readonly violations: readonly string[];
}

export interface GraphEdge {
  readonly id: string;
  readonly from: string;
  readonly to: string;
  readonly kind: EdgeKind;
}

export interface SodLink {
  readonly id: string;
  readonly first: string;
  readonly second: string;
}

export interface ModelGraph {
  readonly width: number;
  readonly height: number;
  readonly nodes: readonly GraphNode[];
  readonly edges: readonly GraphEdge[];
  readonly sod: readonly SodLink[];
}

export const LAYOUT = {
  width: 940,
  nodeWidth: 178,
  nodeHeight: 38,
  rowGap: 58,
  top: 50,
  bottom: 20,
  columnX: [24, 262, 500, 738],
} as const;

export const COLUMN_TITLES = ["USERS", "PROCEDURES (TP)", "DATA (CDI / UDI)", "CHECKS (IVP)"] as const;

/** rule ids per violation subject, e.g. { doctor: ["C3"] } */
export function violationsBySubject(violations: readonly Violation[]): ReadonlyMap<string, readonly string[]> {
  const map = new Map<string, string[]>();
  for (const v of violations) {
    const rules = map.get(v.subject) ?? [];
    if (!rules.includes(v.rule_id)) rules.push(v.rule_id);
    map.set(v.subject, rules);
  }
  return map;
}

const unique = (names: readonly string[]) => [...new Set(names)];

export function toGraph(model: ClarkWilsonModel, violations: readonly Violation[] = []): ModelGraph {
  const bySubject = violationsBySubject(violations);
  const cdis = unique(model.cdis);
  const columns: { column: 0 | 1 | 2 | 3; prefix: string; items: { name: string; kind: NodeKind }[] }[] = [
    {
      column: 0,
      prefix: "user",
      items: unique(model.users).map((name) => ({
        name,
        kind: model.certifiers.includes(name) ? "certifier" : "user",
      })),
    },
    { column: 1, prefix: "tp", items: unique(model.tps.map((t) => t.name)).map((name) => ({ name, kind: "tp" })) },
    {
      column: 2,
      prefix: "data",
      items: [
        ...cdis.map((name) => ({ name, kind: (name === model.audit_log ? "auditLog" : "cdi") as NodeKind })),
        ...unique(model.udis)
          .filter((name) => !cdis.includes(name))
          .map((name) => ({ name, kind: "udi" as NodeKind })),
      ],
    },
    { column: 3, prefix: "ivp", items: unique(model.ivps.map((i) => i.name)).map((name) => ({ name, kind: "ivp" })) },
  ];

  const rows = Math.max(1, ...columns.map((c) => c.items.length));
  const height = LAYOUT.top + rows * LAYOUT.rowGap + LAYOUT.bottom;

  const nodes: GraphNode[] = columns.flatMap(({ column, prefix, items }) => {
    const offset = ((rows - items.length) * LAYOUT.rowGap) / 2; // centre short columns vertically
    return items.map((item, row) => ({
      id: `${prefix}:${item.name}`,
      name: item.name,
      kind: item.kind,
      column,
      x: LAYOUT.columnX[column],
      y: LAYOUT.top + offset + row * LAYOUT.rowGap,
      violations: bySubject.get(item.name) ?? [],
    }));
  });

  const ids = new Set(nodes.map((n) => n.id));
  const edges: GraphEdge[] = [];
  const add = (from: string, to: string, kind: EdgeKind) => {
    const id = `${kind}:${from}->${to}`;
    if (ids.has(from) && ids.has(to) && !edges.some((e) => e.id === id)) edges.push({ id, from, to, kind });
  };
  for (const t of model.triples) add(`user:${t.user}`, `tp:${t.tp}`, "runs");
  for (const tp of model.tps) {
    for (const item of tp.writes) add(`tp:${tp.name}`, `data:${item}`, "writes");
    for (const item of tp.reads) if (model.udis.includes(item)) add(`data:${item}`, `tp:${tp.name}`, "input");
  }
  for (const ivp of model.ivps) for (const item of ivp.checks) add(`ivp:${ivp.name}`, `data:${item}`, "checks");

  const sod = model.separation_of_duties
    .map((s) => ({ id: `sod:${s.first_tp}|${s.second_tp}`, first: `tp:${s.first_tp}`, second: `tp:${s.second_tp}` }))
    .filter((s) => ids.has(s.first) && ids.has(s.second));

  return { width: LAYOUT.width, height, nodes, edges, sod };
}

/** SVG path for an edge: right side of the left node -> left side of the right node, as a smooth curve. */
export function edgePath(graph: ModelGraph, edge: GraphEdge): string {
  const a = graph.nodes.find((n) => n.id === edge.from);
  const b = graph.nodes.find((n) => n.id === edge.to);
  if (!a || !b) return "";
  const [left, right] = a.x <= b.x ? [a, b] : [b, a];
  const sx = left.x + LAYOUT.nodeWidth;
  const sy = left.y + LAYOUT.nodeHeight / 2;
  const ex = right.x;
  const ey = right.y + LAYOUT.nodeHeight / 2;
  const mid = (sx + ex) / 2;
  // keep the drawing direction = data direction (arrow at the end)
  return a.x <= b.x
    ? `M${sx},${sy} C${mid},${sy} ${mid},${ey} ${ex},${ey}`
    : `M${ex},${ey} C${mid},${ey} ${mid},${sy} ${sx},${sy}`;
}

/** Dashed curve on the left of the TP column linking two conflicting procedures. */
export function sodPath(graph: ModelGraph, link: SodLink): { d: string; labelX: number; labelY: number } {
  const a = graph.nodes.find((n) => n.id === link.first);
  const b = graph.nodes.find((n) => n.id === link.second);
  if (!a || !b) return { d: "", labelX: 0, labelY: 0 };
  const x = a.x;
  const y1 = a.y + LAYOUT.nodeHeight / 2;
  const y2 = b.y + LAYOUT.nodeHeight / 2;
  const bend = x - 34;
  return { d: `M${x},${y1} C${bend},${y1} ${bend},${y2} ${x},${y2}`, labelX: bend - 2, labelY: (y1 + y2) / 2 + 4 };
}
