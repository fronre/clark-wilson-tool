import { COLUMN_TITLES, edgePath, type GraphNode, LAYOUT, type ModelGraph, sodPath } from "../application/modelGraph";

const KIND_LABEL: Record<GraphNode["kind"], string> = {
  user: "user",
  certifier: "certifier",
  tp: "TP",
  cdi: "CDI",
  auditLog: "audit log",
  udi: "UDI · untrusted",
  ivp: "IVP",
};

const ARROWS = ["runs", "writes", "input", "checks"] as const;

const shorten = (name: string) => (name.length > 24 ? `${name.slice(0, 22)}…` : name);

function Node({ node }: { readonly node: GraphNode }) {
  const { nodeWidth: w, nodeHeight: h } = LAYOUT;
  const violated = node.violations.length > 0;
  return (
    <g
      className={`node node-${node.kind}${violated ? " violated" : ""}`}
      data-testid={`node-${node.id}`}
      transform={`translate(${node.x},${node.y})`}
    >
      <title>{violated ? `${node.name} — violates ${node.violations.join(", ")}` : node.name}</title>
      <rect width={w} height={h} rx={node.kind === "user" || node.kind === "certifier" ? h / 2 : 7} />
      <text className="node-name" x={w / 2} y={16} textAnchor="middle">
        {shorten(node.name)}
      </text>
      <text className="node-kind" x={w / 2} y={30} textAnchor="middle">
        {violated ? `${KIND_LABEL[node.kind]} · ${node.violations.join(" ")}` : KIND_LABEL[node.kind]}
      </text>
    </g>
  );
}

export function ModelDiagram({ graph, label }: { readonly graph: ModelGraph; readonly label: string }) {
  return (
    <figure className="diagram">
      <svg viewBox={`0 0 ${graph.width} ${graph.height}`} role="img" aria-label={label}>
        <defs>
          {ARROWS.map((kind) => (
            <marker
              key={kind}
              id={`arrow-${kind}`}
              className={`arrow-${kind}`}
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="7"
              markerHeight="7"
              orient="auto"
            >
              <path d="M0,0 L10,5 L0,10 z" />
            </marker>
          ))}
        </defs>
        {COLUMN_TITLES.map((title, i) => (
          <text key={title} className="column-title" x={LAYOUT.columnX[i]! + LAYOUT.nodeWidth / 2} y={26} textAnchor="middle">
            {title}
          </text>
        ))}
        {graph.edges.map((edge) => (
          <path key={edge.id} className={`edge edge-${edge.kind}`} d={edgePath(graph, edge)} markerEnd={`url(#arrow-${edge.kind})`} />
        ))}
        {graph.sod.map((link) => {
          const { d, labelX, labelY } = sodPath(graph, link);
          return (
            <g key={link.id} className="sod" data-testid={link.id}>
              <path d={d} />
              <text x={labelX} y={labelY} textAnchor="end">
                SoD
              </text>
            </g>
          );
        })}
        {graph.nodes.map((node) => (
          <Node key={node.id} node={node} />
        ))}
      </svg>
      <figcaption className="legend">
        <span><i className="l-runs" />may run (triple)</span>
        <span><i className="l-writes" />writes</span>
        <span><i className="l-input" />untrusted input</span>
        <span><i className="l-checks" />checks (IVP)</span>
        <span><i className="l-sod" />separation of duty</span>
        <span className="l-violation">red border = violation</span>
      </figcaption>
    </figure>
  );
}
