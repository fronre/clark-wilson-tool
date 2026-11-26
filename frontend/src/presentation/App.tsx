import { useState } from "react";
import type { ClarkWilsonModel } from "../domain/model";
import { bankSample } from "../domain/samples";
import { AnalysisPanel } from "./AnalysisPanel";
import { ModelView } from "./ModelView";
import { ReportView } from "./ReportView";
import { useVerification } from "./useVerification";

const pretty = (value: unknown) => JSON.stringify(value, null, 2);

export function App() {
  const [text, setText] = useState(() => pretty(bankSample));
  const { state, verify } = useVerification();

  const openModel = (model: ClarkWilsonModel) => {
    setText(pretty(model));
    document.getElementById("model-editor")?.focus();
  };

  return (
    <main className="app">
      <h1>Clark–Wilson Modeler</h1>
      <AnalysisPanel onOpenModel={openModel} />

      <section aria-label="Model editor" className="panel">
        <label htmlFor="model-editor">System model (JSON)</label>
        <textarea
          id="model-editor"
          value={text}
          onChange={(e) => setText(e.target.value)}
          spellCheck={false}
          rows={24}
        />
        <div className="actions">
          <button type="button" onClick={() => setText(pretty(bankSample))}>
            Load bank sample
          </button>
          <button
            type="button"
            className="primary"
            disabled={state.status === "loading"}
            onClick={() => void verify(text)}
          >
            {state.status === "loading" ? "Verifying…" : "Verify"}
          </button>
        </div>
        {state.status === "error" && (
          <p role="alert" className="error">
            {state.message}
          </p>
        )}
        {state.status === "success" && (
          <>
            <ReportView report={state.report} />
            <ModelView model={state.model} violations={state.report.violations} title="Verified model" />
          </>
        )}
      </section>
    </main>
  );
}
