import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { App } from "../App";

/** Renders the whole app at `path`, with its providers, as a user would see it. */
export function renderApp(path = "/") {
  window.history.pushState({}, "", path);
  const user = userEvent.setup();
  return { user, ...render(<App />) };
}

type User = ReturnType<typeof userEvent.setup>;

/** Types a "YYYY-MM-DD" day into the French day field labelled `label`, as a person would (JJ/MM/AAAA), then leaves the field, which closes its calendar. */
export async function pickDay(user: User, label: string | RegExp, day: string) {
  const [y, m, d] = day.split("-");
  const field = screen.getByLabelText(label);
  await user.clear(field);
  await user.type(field, `${d}/${m}/${y}`);
  await user.tab();
}
