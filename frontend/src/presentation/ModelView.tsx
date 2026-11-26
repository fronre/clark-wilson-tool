import { useMemo, useState } from "react";
import { toGraph } from "../application/modelGraph";
import type { ClarkWilsonModel, Violation } from "../domain/model";
import { ModelDiagram } from "./ModelDiagram";
import { ModelTables } from "./ModelTables";

type Mode = "diagram" | "tables";

/** Shows a model as a diagram or as tables, with violations highlighted. */
export function ModelView({
  model,
  violations,
  title,
}: {
  readonly model: ClarkWilsonModel;
  readonly violations: readonly Violation[];
  readonly title: string;
}) {
  const [mode, setMode] = useState<Mode>("diagram");
  const graph = useMemo(() => toGraph(model, violations), [model, violations]);

  return (
    <section className="model-view" aria-label={title}>
      <div className="toggle" role="group" aria-label={`${title} view`}>
        {(["diagram", "tables"] as const).map((m) => (
          <button key={m} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}>
            {m === "diagram" ? "Diagram" : "Tables"}
          </button>
        ))}
      </div>
      {mode === "diagram" ? (
        <ModelDiagram graph={graph} label={title} />
      ) : (
        <ModelTables model={model} violations={violations} />
      )}
    </section>
  );
}
