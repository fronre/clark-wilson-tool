import type { ClarkWilsonModel } from "./model";

export const bankSample: ClarkWilsonModel = {
  users: ["clerk", "manager", "auditor"],
  certifiers: ["auditor"],
  cdis: ["balance", "ledger"],
  udis: ["deposit_form"],
  tps: [
    {
      name: "post_deposit",
      reads: ["deposit_form"],
      writes: ["balance", "ledger"],
      validates_input: true,
    },
    {
      name: "approve_transfer",
      reads: ["balance"],
      writes: ["balance", "ledger"],
      validates_input: false,
    },
  ],
  ivps: [{ name: "reconcile", checks: ["balance", "ledger"] }],
  triples: [
    { user: "clerk", tp: "post_deposit", cdis: ["balance", "ledger"] },
    { user: "manager", tp: "approve_transfer", cdis: ["balance", "ledger"] },
  ],
  separation_of_duties: [{ first_tp: "post_deposit", second_tp: "approve_transfer" }],
  audit_log: "ledger",
};
