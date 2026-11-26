import { useState } from "react";
import { type AnalysisResult, describeLlm } from "../domain/analysis";
import type { ClarkWilsonModel } from "../domain/model";
import { ModelView } from "./ModelView";
import { ReportView } from "./ReportView";
import { useAnalysis, useLlmStatus } from "./useAnalysis";

interface Props {
  readonly onOpenModel: (model: ClarkWilsonModel) => void;
}

export function AnalysisPanel({ onOpenModel }: Props) {
  const status = useLlmStatus();
  const { state, analyze } = useAnalysis();
  const [description, setDescription] = useState("");
  const enabled = status?.enabled === true;

  return (
    <section aria-label="AI analysis" className="panel">
      <div className="panel-head">
        <h2>Describe your system</h2>
        <span className={enabled ? "chip on" : "chip off"} data-testid="llm-status">
          LLM: {status === null ? "checking…" : describeLlm(status)}
        </span>
      </div>
      {status !== null && !enabled && (
        <p className="hint" role="note">
          {status.error ??
            "Start the backend with CW_LLM_PROVIDER=anthropic (and ANTHROPIC_API_KEY) or CW_LLM_PROVIDER=ollama to enable AI analysis."}
        </p>
      )}
      <label htmlFor="system-description" className="sr-only">
        System description
      </label>
      <textarea
        id="system-description"
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        rows={6}
        placeholder="e.g. A clinic where receptionists register patients from paper forms, doctors write diagnoses and an auditor reviews records…"
      />
      <div className="actions">
        <button
          type="button"
          className="primary"
          disabled={!enabled || state.status === "loading"}
          onClick={() => void analyze(description)}
        >
          {state.status === "loading" ? "Analyzing…" : "Analyze with AI"}
        </button>
      </div>
      {state.status === "error" && (
        <p role="alert" className="error">
          {state.message}
        </p>
      )}
      {state.status === "success" && <AnalysisView result={state.result} onOpenModel={onOpenModel} />}
    </section>
  );
}

function AnalysisView({
  result,
  onOpenModel,
}: {
  readonly result: AnalysisResult;
  readonly onOpenModel: (model: ClarkWilsonModel) => void;
}) {
  const repairedModel = result.repaired_model;
  return (
    <div className="analysis">
      <p className="meta">
        Model: {result.llm}
        {result.examples_used.length > 0 && <> · few-shot examples: {result.examples_used.join(", ")}</>}
      </p>

      <h3>1. Extracted model</h3>
      <ReportView report={result.initial_report} />
      <ModelView
        model={result.extracted_model}
        violations={result.initial_report.violations}
        title="Extracted model"
      />
      <button type="button" onClick={() => onOpenModel(result.extracted_model)}>
        Open extracted model in editor
      </button>

      {result.explanations.length > 0 && (
        <>
          <h3>2. Why it matters</h3>
          <ul className="explanations" aria-label="Explanations">
            {result.explanations.map((e, i) => (
              <li key={`${e.rule_id}-${i}`}>
                <strong>{e.rule_id}</strong> {e.explanation}
                <div className="fix">Fix: {e.fix}</div>
              </li>
            ))}
          </ul>
        </>
      )}

      {result.final_report !== null && repairedModel !== null && (
        <>
          <h3>3. Suggested repair</h3>
          <ol className="rounds" aria-label="Repair rounds">
            {result.rounds.map((r) => (
              <li key={r.number}>
                Round {r.number}: {r.rules_before.join(", ") || "none"} →{" "}
                {r.rules_after.join(", ") || "no violations"}
              </li>
            ))}
          </ol>
          <ReportView report={result.final_report} />
          <ModelView
            model={repairedModel}
            violations={result.final_report.violations}
            title="Repaired model"
          />
          {!result.repaired && (
            <p className="hint">The repair loop stopped before every violation was fixed.</p>
          )}
          <button type="button" onClick={() => onOpenModel(repairedModel)}>
            Open repaired model in editor
          </button>
        </>
      )}
    </div>
  );
}
