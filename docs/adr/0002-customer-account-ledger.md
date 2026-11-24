# Customer Account is a ledger; Deposits are not allocated to Orders

_Superseded by ADR 0004 (Order Payments are allocated to Orders; Debt only by Admin Override)._

The Cashier collects money for every product line (concrete, asphalt, gravel…), often independently of a specific Order, so money is credited to a single Customer Account per Customer. An Order's full value is debited at its Payment Confirmation by the Cashier (shortfall becomes Debt within the Credit Limit); unwithdrawn value is credited back if the Order is reduced or closed early. The balance is the sum of immutable entries — corrections are reversing entries or Adjustments, never edits or deletes. We rejected allocating each payment to specific Orders (PAYMENT_ALLOCATION in the first ERD) because it forces the Cashier to know which Order a payment is for and breaks for product lines that have no module yet.

## Consequences

- Withdrawals and Gate Exits never touch money; they only consume an Order's confirmed quantity.
- Debt is decided at the cash desk, not at the gate.
