"""Activation guard tests use invented Stripe objects and never contact Stripe."""
import copy
import unittest
from scripts.check_stripe_ready import EVENTS, VERSION, ReadinessError, check


class StripeReadinessTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            'STRIPE_SECRET_KEY': 'sk_test_fixture', 'STRIPE_WEBHOOK_SECRET': 'whsec_fixture',
            'GIZMOAPP_PUBLIC_URL': 'https://agora.example.com', 'GIZMOAPP_URL_PREFIX': '/preview',
            'STRIPE_PRICE_SPARK': 'price_spark', 'STRIPE_PRICE_EXPLORE': 'price_explore',
            'STRIPE_PRICE_DEEP_DIVE': 'price_deep', 'STRIPE_PORTAL_CONFIGURATION': 'bpc_fixture',
        }
        self.objects = {'account': {'id': 'acct_fixture', 'charges_enabled': True,
                                   'payouts_enabled': True, 'details_submitted': True}}
        for name, amount in [('spark', 300), ('explore', 600), ('deep', 1000)]:
            self.objects['prices/price_' + name] = {
                'id': 'price_' + name, 'active': True, 'livemode': False, 'currency': 'cad',
                'unit_amount': amount, 'type': 'recurring', 'billing_scheme': 'per_unit',
                'recurring': {'interval': 'month', 'interval_count': 1, 'usage_type': 'licensed'},
                'product': 'prod_' + name,
            }
            self.objects['products/prod_' + name] = {'active': True, 'livemode': False}
        self.portal = {'active': True, 'livemode': False, 'features': {
            'subscription_cancel': {'enabled': True, 'mode': 'at_period_end', 'proration_behavior': 'none'},
            'subscription_update': {'enabled': False}, 'payment_method_update': {'enabled': True},
            'invoice_history': {'enabled': True},
        }}
        self.objects['billing_portal/configurations/bpc_fixture'] = self.portal
        self.webhook = {'id': 'we_fixture', 'url': 'https://agora.example.com/preview/api/membership/webhook',
                        'status': 'enabled', 'livemode': False, 'api_version': VERSION, 'enabled_events': list(EVENTS)}
        self.objects['webhook_endpoints?limit=100'] = {'data': [self.webhook], 'has_more': False}

    def run_check(self, mode='test'):
        return check(self.config, mode, 'acct_fixture', self.objects.__getitem__)

    def test_complete_configuration_is_not_claimed_as_a_payment_test(self):
        result = self.run_check()
        self.assertEqual(result['configuration'], 'passed')
        self.assertIn('requires separate', result['payment_delivery'])

    def test_wrong_account_and_mode_are_rejected(self):
        with self.assertRaises(ReadinessError):
            self.run_check('live')
        self.objects['account']['id'] = 'acct_other'
        with self.assertRaises(ReadinessError):
            self.run_check()

    def test_live_account_must_accept_charges_and_payouts(self):
        self.config['STRIPE_SECRET_KEY'] = 'rk_live_fixture'
        for obj in self.objects.values():
            if 'livemode' in obj:
                obj['livemode'] = True
        self.webhook['livemode'] = True
        self.assertEqual(self.run_check('live')['mode'], 'live')
        for field in ('charges_enabled', 'payouts_enabled', 'details_submitted'):
            self.objects['account'][field] = False
            with self.assertRaises(ReadinessError):
                self.run_check('live')
            self.objects['account'][field] = True

    def test_price_mismatch_inactive_product_and_metered_billing_rejected(self):
        original = copy.deepcopy(self.objects['prices/price_explore'])
        for change in ({'unit_amount': 601}, {'currency': 'usd'}, {'active': False},
                       {'livemode': True}, {'recurring': {'interval': 'year', 'interval_count': 1}},
                       {'recurring': {'interval': 'month', 'interval_count': 1, 'usage_type': 'metered'}},
                       {'transform_quantity': {'divide_by': 100, 'round': 'up'}}):
            with self.subTest(change=change):
                self.objects['prices/price_explore'] = {**original, **change}
                with self.assertRaises(ReadinessError):
                    self.run_check()
        self.objects['prices/price_explore'] = original
        self.objects['products/prod_explore']['active'] = False
        with self.assertRaises(ReadinessError):
            self.run_check()

    def test_portal_cannot_allow_unsupported_plan_changes_or_immediate_cancellation(self):
        self.portal['features']['subscription_update']['enabled'] = True
        with self.assertRaises(ReadinessError):
            self.run_check()
        self.portal['features']['subscription_update']['enabled'] = False
        self.portal['features']['subscription_cancel']['mode'] = 'immediately'
        with self.assertRaises(ReadinessError):
            self.run_check()

    def test_managed_activation_requires_explicit_tax_behavior_and_ai_category(self):
        self.config['STRIPE_MANAGED_PAYMENTS']='1'
        with self.assertRaises(ReadinessError):self.run_check()
        for name in ('spark','explore','deep'):
            self.objects['products/prod_'+name]['tax_code']='txcd_10105001'
            self.objects['prices/price_'+name]['tax_behavior']='exclusive'
        self.assertEqual(self.run_check()['membership_checkout'],'managed')
        self.objects['prices/price_spark']['tax_behavior']='unspecified'
        with self.assertRaises(ReadinessError):self.run_check()

    def test_webhook_url_events_and_version_must_match(self):
        original = copy.deepcopy(self.webhook)
        for change in ({'url': 'https://other.example.com/api/membership/webhook'},
                       {'enabled_events': ['invoice.paid']}, {'api_version': '2020-08-27'},
                       {'status': 'disabled'}, {'livemode': True}):
            with self.subTest(change=change):
                self.webhook.clear()
                self.webhook.update({**original, **change})
                with self.assertRaises(ReadinessError):
                    self.run_check()

    def test_webhook_listing_paginates_and_rejects_duplicate_destinations(self):
        self.objects['webhook_endpoints?limit=100'] = {
            'data': [{'id': 'we_other', 'url': 'https://other.example.com/'}], 'has_more': True}
        self.objects['webhook_endpoints?limit=100&starting_after=we_other'] = {
            'data': [self.webhook], 'has_more': False}
        self.run_check()
        self.objects['webhook_endpoints?limit=100&starting_after=we_other']['data'].append(dict(self.webhook, id='we_duplicate'))
        with self.assertRaises(ReadinessError):
            self.run_check()


if __name__ == '__main__':
    unittest.main()
