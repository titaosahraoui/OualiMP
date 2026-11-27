# Order Payments are allocated to Orders; Debt only by Admin Override

_Supersedes ADR 0002 (Customer Account is a ledger; Deposits are not allocated to Orders)._

Every Order now goes through the cash desk before it is confirmed: the Customer takes an Order, pays it at the Cashier, and the Order is confirmed once fully paid. Money received for an Order is recorded as an **Order Payment** that names that Order, so the Cashier, the Receipt and the Order all show what was paid for what. We reverse ADR 0002 because the business wants the Cashier to collect against a specific Order, and wants Debt to be a deliberate, per-Order Admin decision rather than a standing Credit Limit.

The **Customer Account stays the single money ledger**: an Order Payment also posts a credit entry, and confirming the Order posts its charge, so the balance remains the sum of immutable entries and Account Top-ups (money without an Order) keep working. Allocation is added on top of the ledger, not instead of it.

## Decisions

- **Order Payment methods:** Cash, Cheque, Account Debit (uses the Customer Account's available balance), Internal (only for Internal Orders; no money, no ledger entry). **Account Top-up methods:** Cash, Cheque. Bank transfer is no longer offered; past transfer Deposits stay in history.
- **Partial payments** are allowed; an Order stays _Awaiting payment_ with an amount left to pay. The payment that brings it to zero **confirms the Order automatically** — there is no separate confirm step. Quantity increases follow the same path.
- **No Credit Limit.** An Account Debit can never take the balance below zero. The only way to confirm with an unpaid remainder is an **Override granted by an Admin** (Managers no longer can) for that Order; the remainder becomes Debt. The Cashier requests it from the queue; the Admin approves it in the _À valider_ inbox, or grants it directly on the Order.
- **Internal Orders** go through the cash desk queue and are confirmed with the Internal method, replacing the Manager approval.
- **Money going back** (reduction, early close, cancellation of a paid or partly paid Order or quantity increase, and Adjustment credits) is **held** in a Refund Decision: neither usable on the account nor paid out until an Admin chooses _credit to account_ or _cash refund_. A cash refund is paid out by the Cashier from the queue, with a Receipt. No cash refund while it would leave the Customer in Debt (counting cash refunds already queued): a Customer who has not paid gets no cash back, so the credit goes against the Debt.
- **One Receipt series** for every movement of money at the desk (Top-up, Order Payment, Refund).
- **Cancelling an Order Payment:** the Cashier may, with a reason, the same day (before the Cash Closing) while the Order is unconfirmed; otherwise only an Admin, and the Order goes back to _Awaiting payment_ if no Withdrawal has been made. Every charge posted on the Order is reversed, so its applied quantity increases fold back into it and their payments count toward it; cancelling a payment of an applied increase reopens only that increase. Refused while an increase is pending, and once a Refund Decision exists for the Order: money has already gone back (a cash Refund may have left the desk), so reopening would count it twice.
- **Cash Closing** expects cash Top-ups + cash Order Payments − cash Refunds paid; cheques are listed apart.

## Consequences

- The Cashier must know which Order a payment is for. Product lines without an Order module yet (asphalt, gravel) can only be paid by Account Top-up until their module exists.
- Withdrawals and Gate Exits still never touch money; they only consume an Order's confirmed quantity.
- Existing data: `credit_limit` and the per-role credit ceilings are removed; existing negative balances stay as Debt; Orders awaiting confirmation enter the queue with their full total left to pay; unused Overrides not granted by an Admin are marked expired (`expired_at`), Admin ones stay valid.
