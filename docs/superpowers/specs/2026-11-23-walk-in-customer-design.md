# Client de passage (Walk-in Customer) — design

## Intent
Some sales are one-off: the buyer is not a registered Customer and cannot wait while a full record is created. The Commercial Agent must be able to take the Order on a plain name (person or company), and the system should suggest registering the buyer properly when they come back.

Such a buyer always pays in full at the Cashier before the Payment Confirmation; they never leave owing money.

## Goals
- Take a sale Order on a name (+ optional phone) without leaving the order form.
- Cash desk, Customer Account ledger, early-close refunds and reports work unchanged.
- Detect a returning walk-in and offer to promote them to a regular Customer, keeping their history.

## Non-goals
- No credit for walk-ins. No change to the Payment Confirmation rules.
- No automatic merge of duplicate records.

## Anti-goals
- Money that bypasses the Customer Account (ADR 0002).
- Walk-in records cluttering the customer list or the picker.

## Approaches
- **A. Auto-created occasional Customer (picked).** A real Customer row flagged `occasional`, credit limit 0. Everything money-related keeps working; recurrence is detectable.
- B. Sale Order with no Customer, just a name. Rejected: money would bypass the ledger; confirmation, refunds and reports would need parallel paths.
- C. One shared "DIVERS" Customer. Rejected: mixes different people's money in one account, refunds ambiguous, no way to spot regulars.

## Design
- **Data:** `customer.occasional boolean not null default false`. Occasional customers keep `credit_limit = 0` (cannot be raised while occasional). Glossary gains **Walk-in Customer**.
- **Order creation:** the order body accepts either `customer_id` or `walk_in: {kind, name, phone?}`. The API creates the occasional Customer in the same transaction as the Order, so an abandoned form leaves no record. If `phone` matches an existing occasional Customer, that one is reused instead of creating a new one (so history accumulates).
- **Form:** under the Customer picker, a link "Client de passage" switches to name / type (personne / entreprise) / phone fields. The account summary shows "Paiement intégral à la caisse".
- **Recurrence:** when an occasional Customer reaches their 2nd Order (phone match), the form and the Order page show "Ce client revient — l'enregistrer ?" linking to the customer edit page, pre-filled. Promotion = complete the record (NIF, RC…) and set `occasional = false`; id and ledger are unchanged.
- **Lists:** the customer list and CustomerPicker exclude occasional customers by default; the customer list has an "Occasionnels" filter.
- **Cash desk / documents:** show the name as usual, with a "passage" badge.

## Builder's calls (marked as mine)
- Match key is the phone only (names are too unreliable to match on). Without a phone, no recurrence detection.
- Threshold for the suggestion: 2nd Order.
- Permissions: whoever can take a sale Order can create a walk-in; promotion follows existing customer-edit permissions.
