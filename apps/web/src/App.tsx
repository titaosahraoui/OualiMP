import "@mantine/core/styles.css";
import "./i18n";

import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";

import { HomePage } from "./home/HomePage";

export function App() {
  const [queryClient] = useState(() => new QueryClient());
  return (
    <MantineProvider defaultColorScheme="auto">
      <QueryClientProvider client={queryClient}>
        <HomePage />
      </QueryClientProvider>
    </MantineProvider>
  );
}
