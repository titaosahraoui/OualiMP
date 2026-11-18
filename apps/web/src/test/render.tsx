import { render } from "@testing-library/react";

import { App } from "../App";

/** Renders the whole app with its providers, as a user would see it. */
export function renderApp() {
  return render(<App />);
}
