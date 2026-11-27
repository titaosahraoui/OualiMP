# Admins are told about pending approvals by Web Push, sent after commit and not retried

The Admin works away from the office, and two things block the Cashiers until the Admin acts: an Override request and a Refund Decision. Today the Admin finds them only by opening _À valider_. The web app is now installable on the iPhone Home Screen, so the API can push a **Notification** to the Admin's installed app the moment one of them appears. The inbox stays the source of truth; the Notification is only a nudge.

## Decisions

- **Web Push (VAPID)** sent from the API with `pywebpush`, to the push service of each subscribed device.
- **A new `notifications` module** owns the push subscriptions and the sending. Other modules call `notify_admins(session, kind, reference, plant_code)`, which only queues the message on the session (`db.info`); it sends nothing itself.
- **Sent after commit, and nothing waits for the result.** A `before_commit` hook on the root transaction flushes, then, in a savepoint, reads the recipients and the inbox count and takes the queued messages. Sending happens after the commit, on a `ThreadPoolExecutor(max_workers=4)`. `after_soft_rollback` drops the messages of a rolled-back savepoint, and `after_transaction_end` clears the queue. So a Notification never goes out for work that rolled back, and the request never waits on a push service.
- **No outbox and no retries.** A push that fails is lost. A `404` or `410` from the push service means the subscription is gone, so it is deleted.
- **The payload carries the type, reference, Plant, inbox count and URL.** Never an amount and never a Customer name: it passes through Apple's and Google's servers and shows on a lock screen.
- Every push is **high urgency with a 1-hour TTL** (an old approval request is not worth delivering late), and all share `tag: "approvals"`, so a newer one replaces the previous one on the device instead of stacking.

## Consequences

- A lost push is not recovered. The Admin sees the item in _À valider_ the next time they open the app, and the count in the payload keeps the badge honest.
- New secrets: `OUALIMP_VAPID_PRIVATE_KEY`, `OUALIMP_VAPID_PUBLIC_KEY` and `OUALIMP_VAPID_SUBJECT`.
- The API makes outbound HTTPS calls to `*.push.apple.com` (and to the FCM and Mozilla endpoints if other browsers subscribe).
- Only installed apps are supported, on iOS 16.4 or later: Safari tabs cannot receive Web Push on iPhone.

## Alternatives considered

- **An outbox table with a worker.** More reliable (retries, nothing lost on a crash), but too much machinery for about 100 users and two event types.
- **Sending synchronously inside the request.** Slows the Cashier's request, and a Notification could go out for a transaction that later rolls back.
- **Queueing per endpoint with FastAPI `BackgroundTasks`.** First idea, dropped: Refund Decisions are created from several service paths, so every endpoint would have to remember to queue. The session hook catches them all from one place.
- **Polling from the service worker.** iOS has no periodic background sync.
