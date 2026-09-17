import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { registerCockpitTheme } from "./chart/theme";
import "./styles/global.css";

registerCockpitTheme();

const root = document.getElementById("root");
if (root === null) {
  throw new Error("root element missing");
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
