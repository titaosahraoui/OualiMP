import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

// A passive touchstart listener makes :active press states work on iOS Safari.
document.addEventListener("touchstart", () => {}, { passive: true });
