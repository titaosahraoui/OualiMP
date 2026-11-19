import { Badge, Card, createTheme, Modal, NavLink, Paper, Table, Title, Tooltip } from "@mantine/core";

/** One look for every page: set here rather than repeated on each component. */
export const theme = createTheme({
  primaryColor: "indigo",
  defaultRadius: "md",
  cursorType: "pointer",
  fontFamily:
    "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
  headings: { fontWeight: "650" },
  components: {
    Card: Card.extend({ defaultProps: { withBorder: true, radius: "md", padding: "lg" } }),
    Paper: Paper.extend({ defaultProps: { radius: "md" } }),
    Table: Table.extend({ defaultProps: { highlightOnHover: true, verticalSpacing: "sm" } }),
    Title: Title.extend({ styles: { root: { letterSpacing: "-0.01em" } } }),
    Badge: Badge.extend({ defaultProps: { radius: "sm" } }),
    Modal: Modal.extend({ defaultProps: { radius: "md", centered: true } }),
    NavLink: NavLink.extend({ styles: { root: { borderRadius: "var(--mantine-radius-md)" } } }),
    Tooltip: Tooltip.extend({ defaultProps: { withArrow: true, openDelay: 300 } }),
  },
});
