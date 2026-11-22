import { MantineProvider } from "@mantine/core";
import { DatesProvider } from "@mantine/dates";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import "dayjs/locale/fr";

import { DayInput } from "./DayInput";

function Harness({ initial, onChange, max }: { initial: string; onChange: (day: string) => void; max?: string }) {
  const [value, setValue] = useState(initial);
  return (
    <DayInput
      label="Jour"
      value={value}
      max={max}
      onChange={(day) => {
        setValue(day);
        onChange(day);
      }}
    />
  );
}

function setup(initial: string, max?: string) {
  const onChange = vi.fn();
  const user = userEvent.setup();
  render(
    <MantineProvider>
      <DatesProvider settings={{ locale: "fr" }}>
        <Harness initial={initial} onChange={onChange} max={max} />
      </DatesProvider>
    </MantineProvider>,
  );
  return { user, onChange, input: screen.getByLabelText("Jour") };
}

it("shows the day in French order", () => {
  const { input } = setup("2026-11-22");
  expect(input).toHaveValue("22/11/2026");
});

it("reports a picked day as YYYY-MM-DD", async () => {
  const { user, onChange, input } = setup("2026-11-22");
  await user.click(input);
  await user.click(await screen.findByRole("button", { name: /^15/ }));
  expect(onChange).toHaveBeenLastCalledWith("2026-11-15");
  expect(input).toHaveValue("15/11/2026");
});

it("keeps the calendar day at the year end", async () => {
  const { user, onChange, input } = setup("2026-12-30");
  await user.click(input);
  await user.click(await screen.findByRole("button", { name: /^31/ }));
  expect(onChange).toHaveBeenLastCalledWith("2026-12-31");
});

it("accepts a day typed by hand, without a time-zone shift", async () => {
  const { user, onChange, input } = setup("2026-11-22");
  await user.clear(input);
  await user.type(input, "31/12/2026");
  expect(onChange).toHaveBeenLastCalledWith("2026-12-31");
  expect(onChange).not.toHaveBeenCalledWith("2026-12-30");
});

it("ignores a year still being typed", async () => {
  const { user, onChange, input } = setup("2026-11-22");
  await user.clear(input);
  await user.type(input, "01/02/0020");
  expect(onChange).not.toHaveBeenCalled();
});

it("refuses days after max", async () => {
  const { user, input } = setup("2026-11-20", "2026-11-22");
  await user.click(input);
  expect(await screen.findByRole("button", { name: /^23/ })).toBeDisabled();
  expect(screen.getByRole("button", { name: /^22/ })).not.toBeDisabled();
});
