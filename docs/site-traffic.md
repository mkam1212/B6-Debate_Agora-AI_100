# Website visits and registration counts

Admin-only reporting is embedded at `/admin/operator` and refreshed from
`/admin/operator/traffic` every 30 seconds while visible. Both require the existing
designated verified administrator. School credentials do not grant access;
generic `/admin` routes remain unavailable.

Migration 24 starts empty visit counters. Historical device counts cannot be
reconstructed. Registration totals always read the existing account table,
including school registrations; today uses America/Vancouver midnight.

The website issues a separate, signed, HttpOnly, SameSite=Lax anonymous visitor
cookie for 180 days (Secure in production). Only its random identifier's SHA-256
is retained, with first/last visit times, source flags and daily aggregate page
loads. No IP address, fingerprint, raw user agent, URL, query, email or account
linkage is stored. Browser changes, cookie clearing or blocking affect estimated
device counts. DNT and GPC are respected.

Use the admin's QR destination (`/?source=qr`, including any deployment prefix)
when making a QR code. An untagged QR URL is indistinguishable from any other
link to the same address. A QR-tagged URL can also be clicked; the metric measures
that link's reach, not physical camera scans. Internal navigation retains the
entry source for 30 minutes. A later visit can have a different source, so source
unique counts can overlap; total devices deduplicate both. Domain redirects must
preserve the query to retain QR attribution.

Only successful GET HTML page opens for home, app and commerce count. API, SSE,
assets, admin, redirects, errors, prefetch, embedded documents and common bot
agents are excluded. SPA interactions do not count as separate page opens.
Tracking adds no scripts or requirements to the school client and does not
change shared API responses or cookies. Counter writes use their own short
transaction and fail open if busy; analytics may undercount under contention,
without holding up a reply or changing account transactions.

Back up and migrate before release. Readiness reports schema 24. Removing the
reporting feature does not require removing its additive tables.
