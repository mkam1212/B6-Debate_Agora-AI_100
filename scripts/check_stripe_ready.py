#!/usr/bin/env python3
"""Read-only Stripe activation checks. Credentials come only from the environment.

This verifies configuration, not payment delivery. Run real test-mode checkout and
webhook tests separately before enabling the application billing flag.
"""
import argparse
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

VERSION = '2026-11-18.endive'
PLANS = {'SPARK': 300, 'EXPLORE': 600, 'DEEP_DIVE': 1000}
EVENTS = {
    'checkout.session.completed', 'checkout.session.expired',
    'checkout.session.async_payment_succeeded', 'invoice.paid',
    'invoice.payment_failed', 'customer.subscription.created',
    'customer.subscription.updated', 'customer.subscription.deleted',
}


class ReadinessError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise ReadinessError(message)


def identifier(value, prefix):
    require(isinstance(value, str) and re.fullmatch(prefix + r'_[A-Za-z0-9]+', value),
            'A required Stripe object ID is missing or invalid.')
    return value


def stripe_get(secret, path):
    req = Request('https://api.stripe.com/v1/' + path, headers={
        'Authorization': 'Bearer ' + secret, 'Stripe-Version': VERSION,
    })
    try:
        with urlopen(req, timeout=20) as response:
            return json.loads(response.read(2_000_000))
    except HTTPError as exc:
        raise ReadinessError(f'Stripe read failed (HTTP {exc.code}); check key permissions.') from None
    except (URLError, OSError, ValueError):
        raise ReadinessError('Stripe could not be read; no configuration was changed.') from None


def check(config, mode, account, get):
    """Fail closed without printing provider responses or personal information."""
    key_mode = re.match(r'^(?:sk|rk)_(test|live)_', config.get('STRIPE_SECRET_KEY', ''))
    require(key_mode and key_mode[1] == mode, 'Secret key mode does not match the requested mode.')
    identifier(account, 'acct')
    require(config.get('STRIPE_WEBHOOK_SECRET', '').startswith('whsec_'), 'Webhook signing secret is missing.')
    origin = config.get('GIZMOAPP_PUBLIC_URL', '').rstrip('/')
    url = urlsplit(origin)
    require(url.scheme == 'https' and url.hostname and not any((url.username, url.password, url.path, url.query, url.fragment)),
            'Public URL must be an HTTPS origin without a path or credentials.')
    prefix = config.get('GIZMOAPP_URL_PREFIX', '').strip('/')
    require(not prefix or all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._~-]*', s) for s in prefix.split('/')),
            'Invalid application URL prefix.')
    base = origin + ('/' + prefix if prefix else '')
    live = mode == 'live'
    managed = str(config.get('STRIPE_MANAGED_PAYMENTS', '')).lower() in ('1', 'true', 'yes', 'on')
    remote = get('account')
    require(remote.get('id') == account, 'The key belongs to a different Stripe account.')
    if live:
        require(all(remote.get(k) is True for k in ('charges_enabled', 'payouts_enabled', 'details_submitted')),
                'Stripe has not enabled live charges and payouts for this account.')

    price_ids = set()
    for plan, amount in PLANS.items():
        price_id = identifier(config.get('STRIPE_PRICE_' + plan), 'price')
        require(price_id not in price_ids, 'Each membership must have its own price.')
        price_ids.add(price_id)
        price = get('prices/' + price_id)
        recurring = price.get('recurring') or {}
        require(price.get('id') == price_id and price.get('active') is True and price.get('livemode') is live
                and price.get('currency') == 'cad' and price.get('unit_amount') == amount
                and price.get('type') == 'recurring' and price.get('billing_scheme') == 'per_unit'
                and recurring.get('interval') == 'month' and recurring.get('interval_count') == 1
                and recurring.get('usage_type') == 'licensed' and not price.get('transform_quantity'),
                plan + ' must be an active, fixed-price CAD monthly plan in the selected mode.')
        product = get('products/' + identifier(price.get('product'), 'prod'))
        require(product.get('active') is True and product.get('livemode') is live,
                plan + ' product is inactive or belongs to the wrong mode.')
        if managed:
            require(product.get('tax_code') in ('txcd_10105001', 'txcd_10105002'),
                    plan + ' needs the confirmed eligible cloud AI product category.')
            require(price.get('tax_behavior') in ('exclusive', 'inclusive'),
                    plan + ' needs an explicit, reviewed tax-inclusive or tax-exclusive price.')

    portal_id = identifier(config.get('STRIPE_PORTAL_CONFIGURATION'), 'bpc')
    portal = get('billing_portal/configurations/' + portal_id)
    features = portal.get('features') or {}
    cancel = features.get('subscription_cancel') or {}
    require(portal.get('active') is True and portal.get('livemode') is live,
            'Customer portal must be active and in the selected mode.')
    require(cancel.get('enabled') is True and cancel.get('mode') == 'at_period_end'
            and cancel.get('proration_behavior') == 'none'
            and (features.get('subscription_update') or {}).get('enabled') is False
            and (features.get('payment_method_update') or {}).get('enabled') is True
            and (features.get('invoice_history') or {}).get('enabled') is True,
            'Portal must allow payment updates, invoices and end-of-period cancellation, without plan changes.')

    endpoints = []
    cursor = None
    for _ in range(10):
        query = {'limit': 100}
        if cursor:
            query['starting_after'] = cursor
        page = get('webhook_endpoints?' + urlencode(query))
        endpoints.extend(page.get('data', []))
        if not page.get('has_more'):
            break
        require(page.get('data'), 'Webhook listing was incomplete.')
        cursor = identifier(page['data'][-1].get('id'), 'we')
    else:
        raise ReadinessError('Webhook listing exceeded the inspection limit.')
    matching = [e for e in endpoints if e.get('url') == base + '/api/membership/webhook'
                and e.get('status') == 'enabled' and e.get('livemode') is live]
    require(len(matching) == 1, 'Expected one enabled webhook at the application payment endpoint.')
    webhook = matching[0]
    require(webhook.get('api_version') == VERSION, 'Webhook API version does not match this integration.')
    subscribed = set(webhook.get('enabled_events') or [])
    require('*' in subscribed or EVENTS <= subscribed, 'Webhook is missing required payment or subscription events.')
    return {'mode': mode, 'account': account, 'configuration': 'passed',
            'membership_checkout': 'managed' if managed else 'standard',
            'payment_delivery': 'requires separate end-to-end verification'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('test', 'live'), required=True)
    parser.add_argument('--account', required=True)
    args = parser.parse_args()
    try:
        result = check(os.environ, args.mode, args.account,
                       lambda path: stripe_get(os.environ.get('STRIPE_SECRET_KEY', ''), path))
    except ReadinessError as exc:
        print('Not ready: ' + str(exc))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
