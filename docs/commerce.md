# Membership, support and launch-day giveaway

Website pages: `/membership`, `/donate`, `/spin`. Private administration stays
at `/admin/operator/commerce` and requires the designated verified administrator.
No generic `/admin` route is exposed. School clients need no frontend update:
all grants feed the existing transactional account wallet and old response shapes.

## Approved plans and giveaway

Spark: CAD $3/month, 100 replies. Explore: $6/month, 250 replies. Deep Dive:
$10/month, 500 replies. Free, invitation and unused credits are retained.
Support payments are optional one-time tips for using Debate Agora, CAD
$2–$1,000, with $3/$5/$10/$20 presets. They do not award credits or enter the
giveaway; confirmation is not a charitable receipt. Keep `/donate`, the
`donation` request kind and existing ledger/mail kinds stable for compatibility;
the public page and Stripe checkout describe the payment as support/a tip.

Free giveaway runs December 4, 2026 13:00 through December 5 00:00 in
America/Vancouver. Initial 300 verified accounts, one committed draw each.
Initial odds: cash CAD $20 (1 stock, 0.5%), six months Explore (2, 1.5%), one
month Explore (10, 5%), 10 replies (35%), 100 replies (15%), 30 replies (33%),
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
Cash payout is manual; marking delivered never moves money. Migration 23 retires
the former candy prize and copies its current weight into the 10-reply prize.
Existing candy winners retain their original claim and manual collection path.
No old winner is redrawn or credited again. The event revision advances once.

## Stripe connection (separate activation)

This release defaults `GIZMO_BILLING_ENABLED=0`. Public pages and the free event
work independently of Stripe. Until connection, checkout is disabled.
Complete Stripe onboarding, then configure the protected server environment:
`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PORTAL_CONFIGURATION`, and
the three `STRIPE_PRICE_*` values in `.env.example`. Never put credentials in
the frontend or repository.
Prices must be CAD monthly, quantity one, matching the exact amounts above.
The adapter pins Stripe API version `2026-11-18.endive`.

`STRIPE_MANAGED_PAYMENTS=1` explicitly selects Managed Payments for memberships.
Its activation, product tax category and pricing tax behavior must be confirmed
in Stripe before opening sales. Each AI product needs the confirmed eligible
cloud AI category and each price an explicit inclusive/exclusive tax behavior.
The adapter leaves payment methods, automatic tax and Adaptive Pricing to Stripe.
Standard checkout explicitly sends `managed_payments[enabled]=false`; it never
inherits an unexpected account default.

`GIZMO_DONATIONS_ENABLED=1` is a separate switch, default off. Support payments
use standard Stripe, never a fictional digital-product tax category in Managed
Payments. The user confirmed optional product tips, not charitable donations.
Membership activation alone does not open support payments.

Webhook: `/api/membership/webhook`. Subscribe to `checkout.session.completed`,
`checkout.session.expired`, `checkout.session.async_payment_succeeded`,
`invoice.paid`, `invoice.payment_failed`, `customer.subscription.created`,
`customer.subscription.updated`, `customer.subscription.deleted`. Configure
a dedicated Billing Portal configuration for payment methods, invoice history
and end-of-period cancellation without proration; subscription price changes,
coupons, trials, customer-balance adjustments and quantity changes are not
supported. Managed Payments invoices support Stripe-calculated inclusive and
exclusive taxes while checking the exact underlying monthly price, quantity,
owner, currency, total, amount due and amount paid. Prorated and partial invoices
cannot issue a full monthly allowance. Standard invoices retain exact-price
validation. Do not enable other adjustments without implementing and testing
them. Refunds/disputes require manual review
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
Then set `GIZMO_BILLING_ENABLED=1` and restart the application. Separately enable
support payments only after their flow is approved and verified. Existing
subscriptions must continue receiving signed renewal events even if checkout
is temporarily disabled. Customers can still open the configured billing portal
while new sales are disabled.

Run `scripts/check_stripe_ready.py --mode test --account <expected_account_id>`
using the protected environment, then repeat with `--mode live` before activation.
This read-only check verifies account ownership, charge/payout readiness in live
mode, exact monthly prices, cancellation settings and the webhook destination,
version and events. It never charges, changes settings or prints credentials.
It does not prove webhook secret delivery or replace end-to-end payment tests.

Reference: https://docs.stripe.com/billing/subscriptions/webhooks and
https://docs.stripe.com/events/manage-webhook-endpoints .

### Real Stripe sandbox verification (December 4, 2026)

An isolated local database and reserved `example.com` customer addresses were
used with Stripe's real sandbox API and signed CLI webhook forwarding. No live
payment, real account allowance, or outgoing email was used.

- Spark CAD $3 completed through hosted Checkout and added exactly 100 replies.
  Explore and Deep Dive initial invoices added 250 and 500, retaining the free 50.
- A custom CAD $7.25 donation was declined with Stripe's decline test card, then
  completed using its successful test card. Decline generated no paid order or
  confirmation email; success generated one confirmation and no reply credits.
- Test Clock renewals added each paid monthly allowance once. Portal cancellation
  kept the paid period available, then stopped renewal without removing credits.
- A declined renewal changed the subscription to past due without adding replies;
  successful recovery added exactly the missing 250 replies.
- Duplicate clicks reused one Checkout Session. Stripe session expiration synced
  without payment or allowance. Nine actual event payloads were replayed twice
  with test signatures, without duplicate credits, invoices or confirmation mail.
- Eight confirmation emails were captured locally, with the actual test amounts
  and billing periods. The rendered membership and donation templates were viewed
  in a browser. A repeated job run generated no additional emails.

The test harness used loopback return URLs and explicitly disabled Managed
Payments only on its sandbox Checkout requests. The account default was not
changed. The user subsequently chose Managed Payments; live activation still
requires matching production configuration and completion of Stripe onboarding.
The two flows are not interchangeable.
Real integration exposed and fixed Endive's `allowed_payment_method_types`
parameter and Billing Portal's `cancel_at` cancellation-date representation.

### Managed Payments sandbox verification (December 4, 2026)

New fictional customers/products and a separate local database were used; no
live product category was changed. Real hosted Sandbox Checkout completed for:

- Spark, CAD $3 base + $0.36 tax, paid $3.36 with exactly 100 replies.
- Explore, CAD $6 tax-inclusive (including $0.65 tax), paid $6 with 250 replies.
  A declined test card was shown an error before a successful test-card retry.
- Deep Dive, CAD $10 base + $2 French tax, paid $12 with 500 replies. Stripe CLI
  delivered signed events to the real local handler and received HTTP 200.
- Three actual paid-invoice event payloads were replayed twice with local test
  signatures: no duplicate grants or mail. The first two original deliveries
  preceded the local listener; their verification used this replay.
- A Test Clock renewal charged the fictional Deep Dive customer $12 and added
  exactly 500 replies. Cancellation through the real sandbox Billing Portal
  ended at the paid period boundary. Advancing past that boundary produced no
  third invoice or further grant, and retained existing replies.

All real test transactions above remained in CAD. Local-currency presentment
is covered by fixtures and Stripe's documented integration-currency fields,
not by a completed foreign-currency charge in this run. Emails were queued or
rendered locally only, with no external delivery. Managed notices direct users
to their payment receipt instead of describing a tax-inclusive total as the
underlying plan price. Production Managed activation, category confirmation,
account-readiness verification and live webhook delivery remain release gates.
The live dashboard now reports Managed Payments **Ready to use**, with all three
products eligible in the confirmed personal-use cloud AI category. The user
confirmed tax-exclusive pricing: CAD $3/$6/$10 plus applicable tax at checkout.
All three live prices now explicitly use exclusive tax behavior; sales remain
disabled until the remaining readiness and release checks are complete.

After the support wording change, a new CAD $5 tip was created through the
local website, paid using hosted Stripe Sandbox Checkout, and confirmed through
the signed CLI-forwarded webhook (HTTP 200). The test account retained its 50
replies and exactly one pending confirmation was queued; no real mail was sent.

## Maintenance and deployment

Back up the live database before applying migrations 22–23. Install the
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

## Website presentation

Membership uses three independent cards; Support retains the Invite surface.
The wheel renders the active server prize list, with odds in an initially closed
details section. Equal-size slices are decorative, not probability indicators.
`commerce-wheel.js` animates only after a committed server result, lands on that
exact slice, and restores it on reload without replaying a celebration. Reduced
motion and hidden tabs complete directly; no near-miss or client-side draw logic.
