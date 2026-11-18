import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { server } from "../test/server";
import { renderApp } from "../test/render";

it("shows the API as online when health is ok", async () => {
  renderApp();
  expect(await screen.findByText("API : en ligne")).toBeInTheDocument();
});

it("shows the API as unreachable when health fails", async () => {
  server.use(http.get("*/api/health", () => new HttpResponse(null, { status: 502 })));
  renderApp();
  expect(await screen.findByText("API : injoignable")).toBeInTheDocument();
});

it("shows the product name in French UI", async () => {
  renderApp();
  expect(await screen.findByRole("heading", { name: "OualiMP" })).toBeInTheDocument();
});
