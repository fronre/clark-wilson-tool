import type { ReactNode } from "react";
import type { AnalysisGateway, VerificationGateway } from "../application/ports";
import { createServiceContext } from "./serviceContext";

const [VerificationProvider, useVerificationGateway] =
  createServiceContext<VerificationGateway>("Gateway");

const [AnalysisProvider, useAnalysisGateway] =
  createServiceContext<AnalysisGateway>("AnalysisGateway");

export function GatewayProvider({
  gateway,
  children,
}: {
  readonly gateway: VerificationGateway;
  readonly children: ReactNode;
}) {
  return <VerificationProvider service={gateway}>{children}</VerificationProvider>;
}

export function AnalysisGatewayProvider({
  gateway,
  children,
}: {
  readonly gateway: AnalysisGateway;
  readonly children: ReactNode;
}) {
  return <AnalysisProvider service={gateway}>{children}</AnalysisProvider>;
}

export const useGateway = useVerificationGateway;
export { useAnalysisGateway };
