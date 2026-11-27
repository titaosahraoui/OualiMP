# OualiMP

ERP for a public-works company that produces and sells construction materials (concrete, asphalt, gravel, …) to businesses and individuals from several production sites. The first scope is the concrete sales process and the company-wide cashier.

## Organization

**Plant**:
A production site of the company. Orders and Withdrawals always belong to one Plant.
_Avoid_: Site, unité, organization

**Commercial Agent**:
Staff member at the first desk of a Plant who takes Orders and records Withdrawals.
_Avoid_: Poste 1, vendeur, agent (alone)

**Cashier**:
Staff member at the second desk who takes Order Payments and Account Top-ups for every product line of the company, not only concrete, and pays out cash Refunds.
_Avoid_: Poste 2, finance, caissier

**Manager**:
Staff member responsible for one or more Plants; approves discounts beyond an agent's ceiling.
_Avoid_: Chef, responsable

**Gate Guard**:
Staff member at a Plant's exit who scans Delivery Notes to record Gate Exits.
_Avoid_: Gardien, security

**Admin**:
User who manages reference data (prices, Plants, users, role ceilings), sees the company-wide dashboard, and alone grants Overrides and takes Refund Decisions.

## Customers and money

**Customer**:
A business or an individual who buys from the company. Shared across all Plants.
_Avoid_: Client account, buyer

**Walk-in Customer**:
A Customer recorded from just a name and an optional phone when an Order is taken, flagged occasional. Pays like any Customer; recognised by phone when they return and can be promoted to a regular Customer, keeping the same Customer Account.
_Avoid_: client de passage (in code), DIVERS, one-shot

**Customer Account**:
The running money position of a Customer with the company, made of ledger entries; its balance is the sum of those entries. One per Customer, across all products and Plants.
_Avoid_: Solde, wallet, compte

**Account Top-up**:
Money (cash or cheque) received from a Customer by a Cashier and credited to their Customer Account, independent of any specific Order. Stored as `deposit` in code and database.
_Avoid_: Deposit (in new text), versement, alimentation

**Order Payment**:
Money received by a Cashier for one specific Order (or quantity increase): cash, cheque, Account Debit (from the Customer Account's available balance) or Internal (Internal Orders only, no money). Cash and cheque are also posted to the Customer Account; an Account Debit is not (the money is already there), nor is Internal, which has no Customer Account but still a Receipt. An Order may receive several. Cancelled only by reversal, with a reason: by the Cashier the same day before their Cash Closing while the Order is unconfirmed, otherwise by an Admin. A confirmed Order without Withdrawals goes back to _Awaiting payment_ (every charge posted on it reversed, its applied quantity increases included); a payment of an applied increase reopens only that increase (its quantity comes back off the Order). Refused once the Order has Withdrawals, a pending increase, or a Refund Decision (money has already gone back).
_Avoid_: Paiement de commande (in code), payment (alone), encaissement

**Available balance**:
What an Account Debit may take from a Customer Account: its balance minus what is already paid toward Orders (or quantity increases) not yet confirmed, and minus money held in a Refund Decision. Never below zero.

**Refund Decision**:
Money going back to a Customer (reduction, early close, cancellation of a paid Order or of a paid quantity increase, or an Adjustment credit) held until an Admin chooses credit to the Customer Account or a cash Refund. Held money is not usable. A cash Refund is refused while it would leave the Customer in Debt: the money must go against the Debt first.
_Avoid_: Avoir, blocked balance

**Refund**:
Cash paid out by a Cashier to a Customer after an Admin's Refund Decision, with a Receipt.
_Avoid_: Remboursement (in code), payout

**Debt**:
The amount by which a Customer Account balance is below zero. Only created by an Override.
_Avoid_: Dette, credit (as a noun for the balance)

**Override**:
A one-off, recorded approval by an Admin letting one Order be confirmed with an unpaid remainder, which becomes Debt. Requested by the Cashier or granted directly by the Admin. Ends _used_ (by the confirmation), _voided_ (its Order cancelled or closed, or its increase cancelled) or _expired_ (granted by a Manager before Overrides became Admin-only).
_Avoid_: Exception, dérogation

**Receipt**:
The numbered document given for every movement of money at the desk: Account Top-up, Order Payment or Refund. One numbering series.
_Avoid_: Reçu, bon de versement

**Opening Balance**:
The single ledger entry that carries a Customer's balance over from the system used before OualiMP.
_Avoid_: Report, solde initial

**Cash Closing**:
The Cashier's end-of-day count of cash on hand, compared with that day's cash Account Top-ups and cash Order Payments minus cash Refunds paid. Cheques are listed apart.
_Avoid_: Clôture de caisse, Z report

**Notification**:
A Web Push message to an Admin's installed app about something waiting in _À valider_ (an Override request or a Refund Decision). It only carries a reference: the type, the reference, the Plant and how many items wait, never an amount or a Customer name.
_Avoid_: Alert, SMS, email

## Concrete sales

**Product**:
A concrete mix (e.g. B25) sold per cubic metre.
_Avoid_: Article, designation

**Price List**:
The current prices of a Plant: product per m³, Admixture per m³, Mixer Truck per km, Pump per m³ and per km. Prices are copied onto an Order when it is taken.
_Avoid_: Tarif, grille

**Order**:
A Customer's commitment to buy a total quantity of concrete at one Plant for one destination, at a Unit Price fixed when the Order is taken.
_Avoid_: Commande (in code), bon de commande, purchase

**Unit Price**:
The price per m³ of an Order before VAT: product + transport (km × price per km) + Admixture + Pump per m³, copied from the Price List when the Order is taken. The Pump's travel (km × pump price per km) is charged once per Order, not per m³.
_Avoid_: Prix/U, PU

**Payment Confirmation**:
What happens automatically when an Order (or a quantity increase) is fully paid, or paid with an Override for the rest: its value is charged to the Customer Account and Withdrawals may start. There is no separate confirm step.
_Avoid_: Validation, encaissement

**Pending charge**:
What a Payment Confirmation would charge now: an Order awaiting confirmation (its total) or a pending quantity increase (its amount), with the change it makes to the Order once charged. Decided by the concrete module; the cash desk takes Order Payments against it and posts it once covered.
_Avoid_: Montant dû

**Internal Order**:
An Order for the company's own use (e.g. Sarl Ouali) with no price and no Customer Account; confirmed at the cash desk with an Internal Order Payment.
_Avoid_: Consommation interne, free order

**Adjustment**:
A Manager's recorded correction to an Order after a Gate Exit (quantity and/or credit), always with a reason. Its credit is held in a Refund Decision like any money going back.
Returned quantity goes back to the Order (re-delivered, or credited by a reduction or an early close); a credit only covers concrete the Customer keeps, so an Order's Adjustment credits together never exceed the value of what stays delivered.
_Avoid_: Correction, edit, retour

**Withdrawal**:
One truck load taken from a confirmed Order's remaining quantity. An Order is usually fulfilled through several Withdrawals.
_Avoid_: Tranche, distribution, livraison (alone)

**Delivery Note**:
The numbered, barcoded document printed for a Withdrawal; it travels with the truck.
_Avoid_: Bon de livraison, BL, exit ticket

**Paper Delivery Note**:
A pre-printed Delivery Note (`BLP-<PLANT>-NNNNNN`) used while the system is unreachable, entered afterwards as an exited Withdrawal.
_Avoid_: BL manuel

**Gate Exit**:
The moment a Gate Guard scans a Delivery Note and the truck leaves the Plant. A Withdrawal is considered delivered at its Gate Exit; there is no later on-site confirmation.
_Avoid_: Sortie, exit ticket, delivery confirmation

**Delivered Withdrawal**:
A Withdrawal transported by a company Mixer Truck to the Order's destination.

**Collected Withdrawal**:
A Withdrawal picked up by the Customer's own truck; its Order carries no transport in its Unit Price.
_Avoid_: Enlèvement client, pickup

**Order status**:
_Awaiting payment_, _Open_ (confirmed, no Withdrawal yet), _In progress_, _Completed_ (the whole quantity has exited the gate; a printed but unscanned Delivery Note keeps the Order in progress), or _Closed early_ (remaining quantity released).

**Withdrawal status**:
_Created_ (Delivery Note printed), _Exited_ (scanned at the gate, i.e. delivered), or _Cancelled_ (never left the Plant; quantity returns to the Order).

**Admixture**:
A chemical additive (with a name and dosage) added to the concrete of an Order.
_Avoid_: ADJ, adjuvant (in code)

**Mixer Truck**:
A truck that transports concrete to the Order's destination, owned or rented (see Vehicle and Ownership); charged per kilometre.
_Avoid_: Camion malaxeur, toupie

**Pump**:
Boom pump used to place concrete on site, owned or rented (see Vehicle and Ownership); charged per cubic metre plus a one-time travel charge per Order.
_Avoid_: Pompe girafe

**Vehicle**:
A Mixer Truck or Pump the company sends out, owned or rented, identified by its registration plate.
_Avoid_: Engin, camion (alone)

**Ownership**:
_owned_ (company vehicle) or _rented_ (from a Lessor). A Customer's own vehicle is never a Vehicle.

**Lessor**:
A company the Vehicles or Drivers are rented from.
_Avoid_: Loueur, sous-traitant

**Driver**:
A person who drives a Vehicle; an employee, or provided by a Lessor with a rented truck. Not an app user; drivers do not log in.
_Avoid_: Chauffeur

**Home Plant**:
The Plant a Vehicle or Driver normally works from. Used for lists and figures, not as a restriction.

**Out of Service**:
A Vehicle that cannot be picked until put back in service (breakdown, maintenance, accident).
