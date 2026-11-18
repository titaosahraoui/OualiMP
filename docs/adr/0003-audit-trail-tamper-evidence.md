# Audit trail: append-only table plus hash chain, with a known limit

The audit trail will hold the company's most sensitive actions (user and Plant changes now; Overrides, Credit Limits, Adjustments and cancellations later). We make it tamper-evident in two layers: a database trigger refuses UPDATE, DELETE and TRUNCATE on `audit_event`, and every event stores a SHA-256 over the previous event's hash and its own content, so `oualimp audit-verify` finds the first altered event. We chose this over a plain table (edits would be invisible) and over an external log service or HMAC key (more moving parts than a single VPS justifies today).

## Consequences

- **Known limit:** someone holding the database owner's credentials (today the application's own role) can disable the trigger, delete the newest events, or rewrite the tail and recompute every hash; the chain alone cannot reveal that. `audit-verify` therefore prints the head (`#seq hash`); recording it outside the database (with each nightly backup, or on paper) and comparing later closes most of that gap. Before money events arrive, the planned improvements are a separate non-owner database role for the application and/or an HMAC key kept outside the database.
- **Writer rules:** `data` may hold only strings, integers, booleans, null, lists and string-keyed objects — money goes in as strings — because floats and decimals do not survive a JSONB round-trip unchanged and would break hashes. Writers must run at READ COMMITTED (PostgreSQL's default); `record_event` refuses other isolation levels so the chain cannot fork.
- **Hashes use UTC timestamps,** so verification does not depend on the database or client time zone.
- All audited writes are serialised by one advisory lock. That is fine at this company's scale; revisit if audited writes ever become a throughput bottleneck.
