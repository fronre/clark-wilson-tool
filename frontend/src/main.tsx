// Composition root: the only place that knows the concrete adapters.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HttpAnalysisGateway } from "./infrastructure/httpAnalysisGateway";
import { HttpVerificationGateway } from "./infrastructure/httpVerificationGateway";
import { App } from "./presentation/App";
import { AnalysisGatewayProvider, GatewayProvider } from "./presentation/gatewayContext";
import "./styles.css";

const apiUrl = import.meta.env["VITE_API_URL"] ?? "http://localhost:8000";
const root = document.getElementById("root");
if (!root) throw new Error("#root element not found");

createRoot(root).render(
  <StrictMode>
    <GatewayProvider gateway={new HttpVerificationGateway(apiUrl)}>
      <AnalysisGatewayProvider gateway={new HttpAnalysisGateway(apiUrl)}>
        <App />
      </AnalysisGatewayProvider>
    </GatewayProvider>
  </StrictMode>,
);
