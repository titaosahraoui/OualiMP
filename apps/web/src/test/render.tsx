import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { App } from "../App";

/** Renders the whole app at `path`, with its providers, as a user would see it. */
export function renderApp(path = "/") {
  window.history.pushState({}, "", path);
  const user = userEvent.setup();
  return { user, ...render(<App />) };
}
