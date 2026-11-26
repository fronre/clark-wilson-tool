import type { ClarkWilsonModel } from "../domain/model";
import { modelSchema } from "./schemas";

export type ParseResult =
  | { readonly ok: true; readonly model: ClarkWilsonModel }
  | { readonly ok: false; readonly error: string };

/** Turns raw editor text into a validated model, never throws. */
export function parseModel(text: string): ParseResult {
  let json: unknown;
  try {
    json = JSON.parse(text);
  } catch {
    return { ok: false, error: "Invalid JSON syntax." };
  }
  const result = modelSchema.safeParse(json);
  if (!result.success) {
    const issue = result.error.issues[0];
    const path = issue?.path.join(".") || "(root)";
    return { ok: false, error: `${path}: ${issue?.message ?? "invalid value"}` };
  }
  return { ok: true, model: result.data };
}
