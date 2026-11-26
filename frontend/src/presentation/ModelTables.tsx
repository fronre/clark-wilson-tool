import type { ReactNode } from "react";
import { violationsBySubject } from "../application/modelGraph";
import type { ClarkWilsonModel, Violation } from "../domain/model";

interface Section {
  readonly title: string;
  readonly headers: readonly string[];
  readonly rows: readonly { readonly key: string; readonly subject: string; readonly cells: readonly ReactNode[] }[];
}

const list = (items: readonly string[]) => (items.length ? items.join(", ") : "—");

function sections(m: ClarkWilsonModel): Section[] {
  return [
    {
      title: "Users",
      headers: ["User", "Role"],
      rows: m.users.map((u) => ({
        key: u,
        subject: u,
        cells: [u, m.certifiers.includes(u) ? "certifier (never executes)" : "executes TPs"],
      })),
    },
    {
      title: "Data items",
      headers: ["Item", "Type"],
      rows: [
        ...m.cdis.map((c) => ({ key: `cdi-${c}`, subject: c, cells: [c, c === m.audit_log ? "CDI · audit log" : "CDI · protected"] })),
        ...m.udis.map((u) => ({ key: `udi-${u}`, subject: u, cells: [u, "UDI · untrusted input"] })),
      ],
    },
    {
      title: "Transformation procedures (TP)",
      headers: ["TP", "Reads", "Writes", "Validates input"],
      rows: m.tps.map((t) => ({
        key: t.name,
        subject: t.name,
        cells: [t.name, list(t.reads), list(t.writes), t.validates_input ? "yes" : "no"],
      })),
    },
    {
      title: "Integrity checks (IVP)",
      headers: ["IVP", "Checks"],
      rows: m.ivps.map((i) => ({ key: i.name, subject: i.name, cells: [i.name, list(i.checks)] })),
    },
    {
      title: "Who may run what (triples)",
      headers: ["User", "TP", "On data"],
      rows: m.triples.map((t, i) => ({ key: `${t.user}-${t.tp}-${i}`, subject: t.user, cells: [t.user, t.tp, list(t.cdis)] })),
    },
    {
      title: "Separation of duty",
      headers: ["Never together", ""],
      rows: m.separation_of_duties.map((s) => ({
        key: `${s.first_tp}-${s.second_tp}`,
        subject: "",
        cells: [s.first_tp, s.second_tp],
      })),
    },
  ];
}

export function ModelTables({
  model,
  violations,
}: {
  readonly model: ClarkWilsonModel;
  readonly violations: readonly Violation[];
}) {
  const bySubject = violationsBySubject(violations);
  return (
    <div className="model-tables">
      {sections(model).map((section) => (
        <section key={section.title} aria-label={section.title}>
          <h4>{section.title}</h4>
          <table>
            <thead>
              <tr>
                {section.headers.map((h, i) => (
                  <th key={`${h}-${i}`}>{h}</th>
                ))}
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {section.rows.length === 0 && (
                <tr>
                  <td colSpan={section.headers.length + 1} className="none">
                    none
                  </td>
                </tr>
              )}
              {section.rows.map((row) => {
                const rules = bySubject.get(row.subject) ?? [];
                return (
                  <tr key={row.key} className={rules.length ? "violated" : undefined}>
                    {row.cells.map((cell, i) => (
                      <td key={i}>{cell}</td>
                    ))}
                    <td>{rules.length ? <span className="rule-badge">{rules.join(" ")}</span> : "ok"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      ))}
    </div>
  );
}
