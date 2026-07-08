import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "@/App";
import "@/i18n";
import "@/index.css";
import { applyTheme, useThemeStore } from "@/lib/theme";

applyTheme(useThemeStore.getState().choice);
useThemeStore.subscribe((state) => applyTheme(state.choice));
window
  .matchMedia("(prefers-color-scheme: dark)")
  .addEventListener("change", () => applyTheme(useThemeStore.getState().choice));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
