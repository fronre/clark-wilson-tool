import { z } from "zod";
import type { AnalysisResult, LlmStatus } from "../domain/analysis";
import type { ClarkWilsonModel, VerificationReport } from "../domain/model";

const names = z.array(z.string().min(1)).default([]);
const name = z.string().min(1);

export const modelSchema = z
  .object({
    users: names,
    certifiers: names,
    cdis: names,
    udis: names,
    tps: z
      .array(
        z
          .object({ name, reads: names, writes: names, validates_input: z.boolean().default(false) })
          .strict(),
      )
      .default([]),
    ivps: z.array(z.object({ name, checks: names }).strict()).default([]),
    triples: z.array(z.object({ user: name, tp: name, cdis: names }).strict()).default([]),
    separation_of_duties: z
      .array(z.object({ first_tp: name, second_tp: name }).strict())
      .default([]),
    audit_log: z.string().min(1).nullable().default(null),
  })
  .strict() satisfies z.ZodType<ClarkWilsonModel, unknown>;

export const reportSchema = z.object({
  is_compliant: z.boolean(),
  violations: z.array(
    z.object({
      rule_id: z.string(),
      message: z.string(),
      subject: z.string(),
      severity: z.enum(["error", "warning"]),
    }),
  ),
  rules_checked: z.array(z.string()),
}) satisfies z.ZodType<VerificationReport, unknown>;

export const llmStatusSchema = z.object({
  enabled: z.boolean(),
  provider: z.string().nullable(),
  model: z.string().nullable(),
  error: z.string().nullable(),
}) satisfies z.ZodType<LlmStatus, unknown>;

export const analysisSchema = z.object({
  llm: z.string(),
  examples_used: z.array(z.string()),
  extracted_model: modelSchema,
  initial_report: reportSchema,
  explanations: z.array(z.object({ rule_id: z.string(), explanation: z.string(), fix: z.string() })),
  repaired_model: modelSchema.nullable(),
  final_report: reportSchema.nullable(),
  rounds: z.array(
    z.object({
      number: z.number().int(),
      rules_before: z.array(z.string()),
      rules_after: z.array(z.string()),
    }),
  ),
  repaired: z.boolean(),
}) satisfies z.ZodType<AnalysisResult, unknown>;
