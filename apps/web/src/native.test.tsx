import { render } from "@testing-library/react";

import { App } from "./App";

describe("native layer", () => {
  it("the native layer is loaded", () => {
    render(<App />);
    expect(getComputedStyle(document.documentElement).getPropertyValue("--tabbar-h").trim()).toBe("56px");
  });
});
