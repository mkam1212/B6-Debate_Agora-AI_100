# Membership, support and launch-day giveaway

Website pages: `/membership`, `/donate`, `/spin`. Private administration stays
at `/admin/guolinn/commerce` and requires the designated verified administrator.
No generic `/admin` route is exposed. School clients need no frontend update:
all grants feed the existing transactional account wallet and old response shapes.

## Approved plans and giveaway

Spark: CAD $3/month, 100 replies. Explore: $6/month, 250 replies. Deep Dive:
$10/month, 500 replies. Free, invitation and unused credits are retained.
Donations are one-time CAD $2–$1,000, with $3/$5/$10/$20 presets. They do not
award credits or enter the giveaway; confirmation is not a charitable receipt.

Free giveaway runs December 4, 2026 13:00 through December 5 00:00 in
America/Vancouver. Initial 300 verified accounts, one committed draw each.
Initial odds: cash CAD $20 (1 stock, 0.5%), six months Explore (2, 1.5%), one
month Explore (10, 5%), candy (100, 35%), 100 replies (15%), 30 replies (33%),
no prize (10%). Cash may remain unawarded. After a limited prize sells out,
remaining prize weights are rescaled; the configured no-prize rate is retained.
Admin can adjust weights, finite stock, entry limit and pause the event, with
an audit reason. Cash total stock is always one. Account verification is not
proof of a unique physical person; the rules prohibit multiple-account entry.
No paid extra spins or purchase-dependent odds.

All draws, inventory and wallet grants share one SQLite transaction. Retry
returns the existing result, even after the closing time. Settings revisions
prevent a draw using a stale, administrator-edited prize pool. Calendar-month
Explore gifts grant 250 each month for the awarded term (no card or renewal).
The maintenance job catches up missed grants; existing account usage/reserve
calls do so too. Cash email is private to the winner and designated admin.
Cash payout and candy delivery are manual; marking delivered never moves money.

## Stripe connection (separate activation)

This release defaults `GIZMO_BILLING_ENABLED=0`. Public pages and the free event
work independently of Stripe. Until connection, checkout is disabled.
Complete Stripe onboarding, then configure the protected server environment:
`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, and the three `STRIPE_PRICE_*`
values in `.env.example`. Never put credentials in the frontend or repository.
Prices must be CAD monthly, quantity one, matching the exact amounts above.
The adapter pins Stripe API version `2026-11-18.endive`.

Webhook: `/api/membership/webhook`. Subscribe to `checkout.session.completed`,
`checkout.session.expired`, `checkout.session.async_payment_succeeded`,
`invoice.paid`, `invoice.payment_failed`, `customer.subscription.created`,
`customer.subscription.updated`, `customer.subscription.deleted`. Configure
Billing Portal for payment methods and cancellation only; subscription
price changes, coupons, trials, taxes and quantity changes are not supported
by this exact-price release. Do not enable those options without implementing
and testing their invoice adjustments. Refunds/disputes require manual review
and account adjustment in the existing administrator console; no automatic
credit clawback is implemented.

Only a signed, current, correct-mode webhook plus a retrieved paid invoice
can award membership credits. Deduplicate events, invoices and billing periods.
Browser success URLs never confirm payment or grant credits. Checkout is
idempotent and validates user ownership; an existing membership prevents
another subscription. Authoritative Stripe status handles out-of-order events.
Payment is never taken directly by this frontend.

Before enabling live mode, use Stripe test mode end-to-end: initial payment,
renewal, declined payment, expired checkout, duplicate webhook, cancellation,
portal ownership and donation email. Local mocked tests do not replace this.
Then set `GIZMO_BILLING_ENABLED=1` and restart the application. Existing
subscriptions must continue receiving signed renewal events even if checkout
is temporarily disabled.

Reference: https://docs.stripe.com/billing/subscriptions/webhooks and
https://docs.stripe.com/events/manage-webhook-endpoints .

## Maintenance and deployment

Back up the live database before applying additive migration 22. Install the
`deploy/debate-agora-commerce.service` and `.timer` files under systemd; the job
runs once per minute, grants due gifts and retries durable confirmation emails
using the existing protected Resend configuration. A frozen email payload and
stable provider idempotency key protect retries. No email is sent by a test.

The activity closes based on server time, even if a browser stays open. The
frontend polls status every 30 seconds and every POST checks time and inventory.
Restarting the server never resets entries, stock, gifts or payment grants.
For rollback stop the maintenance timer before restoring the previous code.
Do not restore an old database after accepting payments or spins without first
reconciling new grants and claims.
