OualiMP · branch plan-8-fleet · seeded dev data · captured 22 Nov 2026 · 1440×900 and 390×844

# OualiMP workflow canvas

Every working workflow of the ERP, walked as the real role that does it (Admin, Commercial Agent, Cashier, Gate Guard, Manager), with screenshots from the running app. Click a screen to enlarge it. Each lane is scored out of 10; the app-wide UI and UX scorecard is at the end.

UI score**7.6**

UX score**7.3**

Overall**7.5 /10**

Works wellFrictionProblemNo data was saved during capture: forms and dialogs were opened and filled, then closed.

## UI and UX scorecard: whole app

Scores are a heuristic review (Nielsen heuristics plus the ERP's own jobs: speed at the desk, money correctness, plant-floor readability). Accessibility was judged from what the screenshots and the accessibility tree show; no screen-reader or contrast audit was run.

### UI (visual design)

| Criterion | Score |  | Why |
| --- | --- | --- | --- |

### UX (getting work done)

| Criterion | Score |  | Why |
| --- | --- | --- | --- |

### Workflow scores

| Workflow | Role | Score |  |
| --- | --- | --- | --- |

### What the app does best

- Live consequences before commit: the order quote, the account panel on deposits ("Solde après versement") and the payment-confirmation panel all show the money effect before you press the button.
- Role-scoped navigation: each role sees only its own pages; the Gate Guard gets a single screen.
- The gate screen is built for the job: big scan field, huge red/green result cards, readable from a distance.
- Clean, consistent Mantine design: status badges, French money formatting (141 610,00 DA), monospace plates and usernames.
- Traceability is visible: "Créée par … / Confirmée par …", the audit trail and the reasons required on every manager action.
- Dark mode works properly across pages.

### Top fixes, by impact

1. HighAdmin sidebar hides the whole ADMINISTRATION group (Sites, Utilisateurs, Catalogue, Tarifs, Plafonds, Journal) below the user footer at 900 px height. Collapse sections or make the nav scroll visibly.
2. HighNew order, over-ceiling discount: the error shows as a banner at the top, the quote card goes blank and the field itself has no error. Put the error on the Remise field and keep the last quote.
3. MedQuantities use a dot ("29.00 m³", "Remise max : 5.00 %") while money uses French commas. Use the same French number formatting everywhere.
4. MedDate pickers show US format (11/22/2026) inside a French app. Use Mantine DatePickerInput with the fr locale.
5. MedJournal (audit) shows raw keys (order.quantity_reduced, withdrawal.paper_entered, driver.deactivated) and generic objects ("adjustment", "Client"). Translate every action and name the object. Add filters (user, action, date).
6. MedHome page for non-admins is an empty welcome card with "API : EN LIGNE". Show the role's to-do list instead: orders to confirm, increases pending, notes not yet exited.
7. MedPeriod pages (dashboard, fleet figures, deposits, closing) open on today and are often empty; fleet figures shows four empty tables with headers. Default to "7 derniers jours" and show a single empty-state message.
8. MedPhone width: list tables scroll sideways and order numbers wrap over two lines. Use card rows below \~600 px.
9. LowGate "Déjà sortie à 16:15" has no date; the exit was the day before. Show the date when it is not today.
10. LowDetail pages (order, receipt, delivery note) have no back link or breadcrumb; the receipt page is only a Print button and the document.
11. LowVehicles list repeats red "Mettre hors service" and "Désactiver" on every row. Move them into a row menu and keep one primary action visible.
12. LowAn order cancelled before confirmation shows the same "CLÔTURÉE" badge as an order closed early. Give cancelled orders their own label.