# Printed documents (Receipts, Order sheet, Delivery Notes) — design

## Intent
What the app prints today is a plain list of "label : value" under the company name. It is handed to Customers and kept by the company, so it must look serious and carry the brand. The owner wants a clean, professional layout with the Ouali logo, not a legal-grade invoice.

## Goals
- One shared, branded A5 layout for every printed document: Receipts (deposit, order payment, refund), Delivery Notes, and a new printable Order sheet.
- Every print produces two copies in one click: "Exemplaire client" and "Exemplaire archive".
- A new Order sheet that works both at order taking (price recap) and later (payments and deliveries so far).

## Non-goals
- No legal mentions (RC, NIF, NIS, AI, company address). No invoice.
- No generated PDF file: "PDF" means the browser's print / "Save as PDF".
- No change to numbering, money rules or what each document records.

## Anti-goals
- Printing stops working offline (the app is a PWA; gate and cash desk must still print during an outage).
- A layout that wastes ink (no large dark fills).
- Two copies that cannot be told apart.

## Approaches
- **A. Browser print with a redesigned shared layout (picked).** React + print CSS, `window.print()`. Works offline, no new dependency, existing pages stay where they are. Rendering can vary slightly between browsers.
- B. Server-side PDF with WeasyPrint. Real file, identical everywhere, but no printing offline and a heavy native dependency (Pango/GTK on Windows). Rejected for now; can be added later on top of the same template.
- C. Client-side PDF with @react-pdf/renderer. Real file offline, but every document rewritten in its primitives and a much bigger bundle. Rejected.

## Design (as decided with the owner)
- **Style "A — Sobre et clair"** (mockup approved 2026-11-28): white background; header with the logo (`assets/ouali-logo-fond-blanc.jpg`) and the company name on the left, document title + number + date/time on the right; a 3px orange rule (`#f5821f`) under the header; information in two bordered boxes with small orange uppercase labels; a table with a light grey header row; a totals block aligned right whose main line is a charcoal (`#32363d`) bar with white text; signature boxes; a small grey footer (company name left, document number + page right).
- **Two copies per print:** the document is rendered twice, separated by a page break; each copy shows a small badge top-right: "EXEMPLAIRE CLIENT" / "EXEMPLAIRE ARCHIVE". Applies to all three documents (Delivery Note: 2 copies, no driver copy).
- **Format:** A5 portrait for all three. Content that overflows (an Order with many Withdrawals) flows onto a next page; each copy starts on a new page.
- **"Annulé" stamp** stays on cancelled Receipts / Delivery Notes, on both copies.
- **Receipt:** boxes "Client" (name, phone, NIF) and "Paiement" (method, cheque/reference, bank, cashier). Table: one line describing what was paid (Order number + product + m³, increase, deposit, or refund + reason). Totals: Order total TTC (order payments), **Montant payé / remboursé** bar, reste à payer (order payments). Signatures: Caissier / Client.
- **Delivery Note:** keeps the barcode (Code 128) under the header. Boxes "Client" (or internal recipient; phone) and "Livraison" (plant, destination, livré/enlevé, pompe, camion, chauffeur). Table: product, admixture, quantity m³. Order number shown. Signatures: Chauffeur / Client.
- **Order sheet (new):** boxes "Client" (name, phone, NIF) and "Livraison" (plant, destination with commune, livré/enlevé, pompe). Price table: product (+ admixture) with quantity, unit price HT and amount; transport (km); pump travel; discount if any. Totals: total HT, TVA, **Total TTC** bar, then payé / reste à payer. When the Order has Withdrawals, a "Livraisons" table (Delivery Note number, date, truck, m³, status) followed by livré / reste à livrer. An Internal Order shows the recipient instead of the Customer and only product + quantity (no prices, no payments). Signatures: Commercial / Client. Printed from a "Imprimer" button on the Order page.

## Builder's calls (mine, to check)
- Shared pieces live in one place (e.g. `apps/web/src/print/`: `PrintDocument` layout with header/footer/copy badge, `InfoBox`, `PrintTable`, `TotalsBlock`, `SignatureBoxes`, one `print.css` holding `@page` + `@media print`). Receipt and Delivery Note pages are rebuilt on it; their on-screen preview shows one copy, the print shows both.
- The Order sheet gets its own route (`/orders/:id/print`) and a dedicated read endpoint `GET /api/orders/{id}/sheet` returning everything it needs in one call (company name, customer phone/NIF, prices and totals, amount paid and left to pay, Withdrawals), following the Receipt / Delivery Note endpoints. Same permissions as reading the Order.
- The printed title is "COMMANDE" rather than "Bon de commande" (the glossary avoids that term).
- No tagline under the company name (the logo already reads "Civil engineering & public works").
- Existing tests that look for print behaviour are updated; new tests cover: two copies with their badges, internal Order sheet without prices, Withdrawals table only when there are some.

## Left to the builder
Exact spacing and font sizes, how the logo is cropped, i18n keys, and whether the shared CSS uses Mantine components or plain elements inside the printed area.
