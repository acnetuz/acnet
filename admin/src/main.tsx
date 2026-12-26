import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "./index.css";
import { createApiClient, type AdminApi } from "@/api/client";
import { startSession, takeToken } from "@/auth/session";
import { App } from "./app";

// Strip the login token from the URL before anything else runs.
const token = takeToken();

let expired: () => void = () => {};
const onExpired = (handler: () => void) => {
  expired = handler;
};

let api: AdminApi;
// Statically false in normal builds, so the mock and its fixtures are not bundled.
if (import.meta.env.VITE_MOCK === "1") {
  const { createMockApi } = await import("./mock");
  api = createMockApi(window.location.search);
} else {
  api = createApiClient({ onUnauthorized: () => expired() });
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App api={api} initialSession={startSession(api, token)} onExpired={onExpired} />
  </StrictMode>,
);
