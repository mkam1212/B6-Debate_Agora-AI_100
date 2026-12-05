"""Isolated commerce tests: fictional accounts, no real email/payment transports."""
import hashlib
import hmac
import json
import secrets
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
from pathlib import Path
from unittest.mock import patch
from server.gizmoapp_server import create_app
from server.gizmoapp_server.account_api import _digest
from server.gizmoapp_server.account_usage import ensure_wallet, usage_summary
from server.gizmoapp_server.commerce import add_months, grant_promotion_due, handle_event, queue_mail
from server.gizmoapp_server.commerce_jobs import run_jobs, email_content
from server.gizmoapp_server.db import get_db
from server.gizmoapp_server.giveaway import EVENT_ID


class CommerceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'test.sqlite'
        self.app=create_app({'TESTING':True,'DB_PATH':self.path,'SECRET_KEY':'fictional-test','URL_PREFIX':'/agora','ADMIN_SLUG':'operator','AUTO_MIGRATE':True,'PUBLIC_APP_URL':'https://agora.example.com','RESEND_API_KEY':'test-mock','RESEND_FROM_EMAIL':'test@example.com','BILLING_ENABLED':True,'STRIPE_SECRET_KEY':'sk_test_mock','STRIPE_WEBHOOK_SECRET':'whsec_mock','STRIPE_PRICE_SPARK':'price_spark','STRIPE_PRICE_EXPLORE':'price_explore','STRIPE_PRICE_DEEP_DIVE':'price_deep','STRIPE_PORTAL_CONFIGURATION':'bpc_test'},shell_variant='text')
        self.app.config['ADMIN_EMAIL'] = 'operator@example.com'
        self.app.config['DONATIONS_ENABLED'] = True
        for uid,email in [('alice','alice@example.com'),('bob','bob@example.com'),('admin','operator@example.com')]:
            with self.app.app_context():
                db=get_db(); db.execute('INSERT INTO account_users(id,name,email,password_hash,created_at) VALUES (?,?,?,?,?)',(uid,uid,email,'unused',int(time.time())))
                ensure_wallet(db,uid)
                if uid=='admin': db.execute('INSERT INTO account_admins VALUES (?)',(uid,))
                db.commit()
        self.client=self.login('alice'); self.other=self.login('bob'); self.admin=self.login('admin')
        self.revision=self.sql('SELECT revision FROM giveaway_events WHERE id=?',(EVENT_ID,))[0][0]
        # An accidental provider call fails the test; every successful call is explicitly mocked.
        self.network=patch('server.gizmoapp_server.commerce.urlopen',side_effect=AssertionError('No real Stripe requests in tests'));self.network.start();self.addCleanup(self.network.stop)
        self.mail=patch('server.gizmoapp_server.commerce_jobs._deliver',side_effect=AssertionError('No real mail in tests'));self.mail.start();self.addCleanup(self.mail.stop)

    def login(self,uid):
        client=self.app.test_client(); token=secrets.token_hex(24)
        with self.app.app_context():
            self.sql('INSERT INTO account_sessions VALUES (?,?,?)',(_digest(token),uid,int(time.time())+3600))
        with client.session_transaction() as s:s.update(account_token=token,csrf='csrf')
        return client

    def sql(self,query,args=()):
        with sqlite3.connect(self.path) as db:return db.execute(query,args).fetchall()

    def post(self,path,data,client=None):
        return (client or self.client).post('/agora/'+path,json=data,headers={'X-CSRF-Token':'csrf'})

    def open_event(self):
        self.sql('UPDATE giveaway_events SET starts_at=?,ends_at=?',(int(time.time())-5,int(time.time())+1000))

    def spin(self,client=None):return self.post('api/giveaway/spin',{'revision':self.revision},client)
    def balance(self,uid='alice'):return self.sql('SELECT balance FROM account_wallets WHERE user_id=?',(uid,))[0][0]

    def subscription(self):
        return {'id':'sub_mock','customer':'cus_alice','status':'active','cancel_at_period_end':False,'items':{'data':[{'quantity':1,'price':{'id':'price_explore','currency':'cad','unit_amount':600,'recurring':{'interval':'month','interval_count':1}}}]}}

    def invoice(self):
        return {'id':'in_mock','customer':'cus_alice','subscription':'sub_mock','status':'paid','billing_reason':'subscription_cycle','currency':'cad','amount_paid':600,
                'subtotal':600,'total':600,'amount_due':600,'amount_remaining':0,'starting_balance':0,'ending_balance':0,'collection_method':'charge_automatically','total_taxes':[],
                'lines':{'data':[{'price':{'id':'price_explore'},'currency':'cad','amount':600,'quantity':1,'period':{'start':10000,'end':20000}}]}}

    def managed_invoice(self, behavior='exclusive'):
        sub=self.subscription();sub['managed_payments']={'enabled':True}
        sub['items']['data'][0]['price']['tax_behavior']=behavior
        invoice=self.invoice()
        tax=72 if behavior=='exclusive' else 64
        total=672 if behavior=='exclusive' else 600
        invoice.update(amount_paid=total,amount_due=total,total=total,total_excluding_tax=total-tax,
                       total_taxes=[{'amount':tax,'tax_behavior':behavior}],
                       automatic_tax={'enabled':True,'status':'complete'})
        return invoice,sub

    def event(self,kind='invoice.paid',eid='evt_mock',oid='in_mock'):
        return {'id':eid,'type':kind,'livemode':False,'data':{'object':{'id':oid}}}

    def deliver_invoice(self,event=None,invoice=None,sub=None):
        self.sql('INSERT OR IGNORE INTO billing_customers VALUES (?,?)',('alice','cus_alice'))
        with self.app.app_context(),patch('server.gizmoapp_server.commerce.stripe_request',side_effect=lambda path: invoice or self.invoice() if path.startswith('invoices/') else sub or self.subscription()):
            handle_event(event or self.event())

    def test_pages_prefixed_assets_auth_and_school_response_shapes(self):
        before=self.client.get('/agora/api/account/usage').json
        for path in ('membership','donate','spin'):
            res=self.client.get('/agora/'+path);self.assertEqual(res.status_code,200);self.assertIn('<base href="/agora/">',res.text);self.assertIn('no-store',res.headers['Cache-Control'])
        for path in ('app/base.css','app/text/commerce.js','app/text/assets/debate-agora-wordmark.png'):
            response=self.client.get('/agora/'+path);self.assertEqual(response.status_code,200,path);response.close()
        self.deliver_invoice()
        after=self.client.get('/agora/api/account/usage').json
        self.assertEqual(set(before),set(after));self.assertEqual(set(before['usage']),set(after['usage']));self.assertEqual(after['usage']['remaining'],before['usage']['remaining']+250)
        self.assertEqual(self.app.test_client().post('/agora/api/giveaway/spin',json={'revision':1}).status_code,401)
        self.assertEqual(self.client.post('/agora/api/giveaway/spin',json={'revision':1}).status_code,403)

    def test_checkout_validates_amounts_and_ownership_and_reuses_operation(self):
        op='a'*32;calls=[]
        def stripe(path,data=None,**kw):
            calls.append((path,data,kw))
            if path=='customers':return {'id':'cus_alice'}
            return {'id':'cs_mock','url':'https://checkout.stripe.com/c/pay/mock'}
        with patch('server.gizmoapp_server.commerce.stripe_request',side_effect=stripe):
            body={'kind':'membership','plan':'explore','amount':1,'operation':op}
            first=self.post('api/membership/checkout',body);self.assertEqual(first.status_code,200,first.text)
            self.assertEqual(self.post('api/membership/checkout',body).json,first.json)
            self.assertEqual(self.post('api/membership/checkout',body,self.other).status_code,409)
        checkout=[c for c in calls if c[0]=='checkout/sessions'];self.assertEqual(len(checkout),1)
        self.assertEqual(checkout[0][1]['line_items[0][price]'],'price_explore')
        self.assertEqual(checkout[0][1]['allowed_payment_method_types[0]'],'card')
        self.assertEqual(checkout[0][1]['managed_payments[enabled]'],'false')
        self.assertNotIn('payment_method_types[0]',checkout[0][1])
        self.assertEqual(checkout[0][1]['success_url'],'https://agora.example.com/agora/membership?payment=success')
        self.assertEqual(self.sql('SELECT amount FROM billing_orders'),[(600,)])
        for amount in (True,199,100001,3.5,'500'):
            self.assertEqual(self.post('api/membership/checkout',{'kind':'donation','amount':amount,'operation':'b'*32}).status_code,400)
        self.assertEqual(self.post('api/membership/checkout',{'kind':'membership','plan':[],'operation':'b'*32}).status_code,400)

    def test_expired_checkout_reconciles_before_switching_plans(self):
        self.sql('INSERT INTO billing_customers VALUES (?,?)',('alice','cus_alice'))
        self.sql("INSERT INTO billing_orders(id,user_id,kind,plan,amount,session_id,state,created_at,expires_at) VALUES ('old','alice','membership','spark',300,'cs_old','open',1,2)")
        def stripe(path,data=None,**kw):
            if path=='checkout/sessions/cs_old':return {'id':'cs_old','status':'expired'}
            return {'id':'cs_new','url':'https://checkout.stripe.com/c/pay/new'}
        with patch('server.gizmoapp_server.commerce.stripe_request',side_effect=stripe):
            result=self.post('api/membership/checkout',{'kind':'membership','plan':'explore','operation':'c'*32})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(self.sql("SELECT state FROM billing_orders WHERE id='old'"),[('expired',)])

    def test_unknown_checkout_timeout_is_reconciled_before_new_payment(self):
        self.sql('INSERT INTO billing_customers VALUES (?,?)',('alice','cus_alice'))
        self.sql("INSERT INTO billing_orders(id,user_id,kind,plan,amount,created_at,expires_at) VALUES ('old','alice','membership','spark',300,1,2)")
        with patch('server.gizmoapp_server.commerce.stripe_request',return_value={'data':[{'id':'cs_old','client_reference_id':'old','status':'complete'}],'has_more':False}):
            result=self.post('api/membership/checkout',{'kind':'membership','plan':'explore','operation':'c'*32})
        self.assertEqual(result.status_code,409)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM billing_orders'),[(1,)])

    def test_unconnected_billing_is_disabled_without_breaking_free_accounts(self):
        self.app.config['BILLING_ENABLED']=False
        self.assertFalse(self.client.get('/agora/api/membership').json['enabled'])
        self.assertEqual(self.post('api/membership/checkout',{}).status_code,503)
        self.assertEqual(self.client.get('/agora/api/account/usage').status_code,200)

    def test_signed_webhook_rejects_tampering_timestamp_mode_and_bad_shape(self):
        stamp=int(time.time());body=json.dumps(self.event()).encode()
        def signature(payload,at=stamp):return f't={at},v1='+hmac.new(b'whsec_mock',str(at).encode()+b'.'+payload,hashlib.sha256).hexdigest()
        for raw,sig in [(body,'bad'),(body,signature(body,stamp-301)),(body+b' ',signature(body)),(b'[]',signature(b'[]'))]:
            self.assertEqual(self.client.post('/agora/api/membership/webhook',data=raw,headers={'Stripe-Signature':sig}).status_code,400)
        live=json.dumps({**self.event(),'livemode':True}).encode()
        self.assertEqual(self.client.post('/agora/api/membership/webhook',data=live,headers={'Stripe-Signature':signature(live)}).status_code,400)
        with patch('server.gizmoapp_server.commerce.handle_event') as handler:
            self.assertEqual(self.client.post('/agora/api/membership/webhook',data=body,headers={'Stripe-Signature':signature(body)}).status_code,200);handler.assert_called_once()

    def test_restricted_keys_and_signature_mode_are_checked(self):
        stamp=int(time.time()); event=self.event();event['livemode']=True
        body=json.dumps(event).encode()
        signature=f't={stamp},v1='+hmac.new(b'whsec_mock',str(stamp).encode()+b'.'+body,hashlib.sha256).hexdigest()
        self.app.config['STRIPE_SECRET_KEY']='rk_live_fixture'
        with patch('server.gizmoapp_server.commerce.handle_event') as handler:
            self.assertEqual(self.client.post('/agora/api/membership/webhook',data=body,headers={'Stripe-Signature':signature}).status_code,200)
            handler.assert_called_once()
        self.app.config['STRIPE_SECRET_KEY']='rk_test_fixture'
        self.assertEqual(self.client.post('/agora/api/membership/webhook',data=body,headers={'Stripe-Signature':signature}).status_code,400)
        self.assertEqual(self.client.post('/agora/api/membership/webhook',data=body,headers={'Stripe-Signature':f't={stamp},v1=invalid'}).status_code,400)

    def test_portal_uses_pinned_cancellation_configuration_and_customer(self):
        self.sql('INSERT INTO billing_customers VALUES (?,?)',('alice','cus_alice'))
        with patch('server.gizmoapp_server.commerce.stripe_request',return_value={'url':'https://billing.stripe.com/p/session/fixture'}) as stripe:
            self.assertEqual(self.post('api/membership/portal',{}).status_code,200)
            self.assertEqual(stripe.call_args.args[1]['configuration'],'bpc_test')
            self.assertEqual(stripe.call_args.args[1]['customer'],'cus_alice')
            self.assertEqual(self.post('api/membership/portal',{},self.other).status_code,404)
        self.app.config['STRIPE_PORTAL_CONFIGURATION']=''
        self.assertFalse(self.client.get('/agora/api/membership').json['enabled'])
        self.assertEqual(self.post('api/membership/portal',{}).status_code,503)

    def test_non_subscription_invoice_with_null_parent_is_ignored(self):
        with self.app.app_context(),patch('server.gizmoapp_server.commerce.stripe_request',return_value={'id':'in_mock','subscription':None,'parent':None}):
            handle_event(self.event())
        self.assertEqual(self.balance(),50)

    def test_paused_sales_keep_cancellation_and_renewal_grants_available(self):
        self.app.config['BILLING_ENABLED']=False
        self.deliver_invoice()
        self.assertEqual(self.balance(),300)
        info=self.client.get('/agora/api/membership').json
        self.assertFalse(info['enabled']);self.assertTrue(info['portalAvailable'])
        with patch('server.gizmoapp_server.commerce.stripe_request',return_value={'url':'https://billing.stripe.com/p/session/fixture'}):
            self.assertEqual(self.post('api/membership/portal',{}).status_code,200)
        self.assertEqual(self.post('api/membership/checkout',{'kind':'membership','plan':'spark','operation':'c'*32}).status_code,503)

    def test_paid_invoice_once_across_events_and_invoice_aliases(self):
        self.deliver_invoice();self.deliver_invoice();self.deliver_invoice(self.event(eid='evt_again'))
        alias={**self.invoice(),'id':'in_alias'};self.deliver_invoice(self.event(eid='evt_alias',oid='in_alias'),alias)
        self.assertEqual(self.balance(),300);self.assertEqual(self.sql('SELECT COUNT(*) FROM billing_mail'),[(1,)])
        renewal=self.invoice();renewal['id']='in_renewal';renewal['lines']['data'][0]['period']={'start':20000,'end':30000}
        self.deliver_invoice(self.event(eid='evt_next',oid='in_renewal'),renewal)
        self.assertEqual(self.balance(),550)

    def test_failed_invoice_and_out_of_order_subscription_do_not_grant(self):
        invoice={**self.invoice(),'status':'open','amount_paid':0}
        self.deliver_invoice(self.event('invoice.payment_failed'),invoice)
        self.assertEqual(self.balance(),50)
        sub={**self.subscription(),'status':'canceled','cancel_at_period_end':True}
        with self.app.app_context(),patch('server.gizmoapp_server.commerce.stripe_request',return_value=sub):
            handle_event(self.event('customer.subscription.updated','evt_late','sub_mock'))
        self.assertEqual(self.sql('SELECT status FROM billing_subscriptions'),[('canceled',)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM billing_mail'),[(0,)])

    def test_stripe_portal_cancellation_date_is_shown_and_can_be_removed(self):
        self.deliver_invoice()
        for cancel_at,expected in [(20000,True),(None,False)]:
            sub={**self.subscription(),'cancel_at_period_end':False,'cancel_at':cancel_at}
            with self.app.app_context(),patch('server.gizmoapp_server.commerce.stripe_request',return_value=sub):
                handle_event(self.event('customer.subscription.updated','evt_cancel_'+str(expected),'sub_mock'))
            state=self.client.get('/agora/api/membership').json['membership']['subscription']
            self.assertEqual(state['cancelAtEnd'],expected)
            self.assertEqual(self.balance(),300)

    def test_invalid_invoice_rolls_back_whole_grant(self):
        for change in ({'amount_paid':1},{'currency':'usd'},{'customer':'cus_other'}):
            with self.assertRaises(Exception):self.deliver_invoice(invoice={**self.invoice(),**change})
        self.assertEqual(self.balance(),50);self.assertEqual(self.sql('SELECT COUNT(*) FROM billing_events'),[(0,)])

    def test_managed_checkout_uses_stripe_methods_and_support_is_separate(self):
        self.app.config['STRIPE_MANAGED_PAYMENTS']=True
        def stripe(path,data=None,**kw):
            return {'id':'cus_alice'} if path=='customers' else {'id':'cs_'+data['mode'],'url':'https://checkout.stripe.com/c/pay/mock'}
        with patch('server.gizmoapp_server.commerce.stripe_request',side_effect=stripe) as provider:
            self.assertEqual(self.post('api/membership/checkout',{'kind':'membership','plan':'spark','operation':'d'*32}).status_code,200)
            values=provider.call_args.args[1]
            self.assertEqual(values['managed_payments[enabled]'],'true')
            self.assertNotIn('allowed_payment_method_types[0]',values)
            self.assertNotIn('automatic_tax[enabled]',values)
            self.app.config['DONATIONS_ENABLED']=False
            self.assertFalse(self.client.get('/agora/api/membership').json['donationsEnabled'])
            before=provider.call_count
            self.assertEqual(self.post('api/membership/checkout',{'kind':'donation','amount':500,'operation':'e'*32}).status_code,503)
            self.assertEqual(provider.call_count,before)
            self.app.config['DONATIONS_ENABLED']=True
            self.assertEqual(self.post('api/membership/checkout',{'kind':'donation','amount':500,'operation':'e'*32}).status_code,200)
            self.assertEqual(provider.call_args.args[1]['managed_payments[enabled]'],'false')
            self.assertEqual(provider.call_args.args[1]['submit_type'],'pay')

    def test_managed_tax_exclusive_invoice_adds_plan_credits_once(self):
        before=self.client.get('/agora/api/account/session').json
        invoice,sub=self.managed_invoice()
        self.deliver_invoice(invoice=invoice,sub=sub)
        self.deliver_invoice(self.event(eid='evt_repeat'),invoice=invoice,sub=sub)
        self.assertEqual(self.balance(),300)
        self.assertEqual(self.sql('SELECT amount,replies FROM billing_invoices'),[(672,250)])
        self.assertEqual(len(self.sql('SELECT * FROM billing_mail')),1)
        after=self.client.get('/agora/api/account/session').json
        self.assertEqual(set(before),set(after))
        self.assertEqual(set(before['usage']),set(after['usage']))
        self.assertEqual(after['usage']['remaining'],before['usage']['remaining']+250)

    def test_managed_inclusive_tax_and_local_presentment_do_not_change_credits(self):
        invoice,sub=self.managed_invoice('inclusive')
        sub['presentment_details']={'presentment_currency':'eur'}
        self.deliver_invoice(invoice=invoice,sub=sub)
        self.assertEqual(self.balance(),300)
        self.assertEqual(self.sql('SELECT amount FROM billing_invoices'),[(600,)])

    def test_managed_zero_tax_invoice_is_supported(self):
        invoice,sub=self.managed_invoice()
        invoice.update(total_taxes=[],total=600,amount_paid=600,amount_due=600,total_excluding_tax=600)
        self.deliver_invoice(invoice=invoice,sub=sub)
        self.assertEqual(self.balance(),300)

    def test_managed_checkout_and_invoice_events_share_one_grant(self):
        invoice,sub=self.managed_invoice()
        self.sql('INSERT INTO billing_customers VALUES (?,?)',('alice','cus_alice'))
        self.sql("INSERT INTO billing_orders(id,user_id,kind,plan,amount,created_at,expires_at) VALUES ('managed_order','alice','membership','explore',600,1,2)")
        remote={'id':'cs_managed','mode':'subscription','payment_status':'paid','status':'complete','customer':'cus_alice','client_reference_id':'managed_order','currency':'cad','amount_total':672,'invoice':'in_mock','subscription':'sub_mock'}
        def stripe(path):
            return remote if path.startswith('checkout/') else invoice if path.startswith('invoices/') else sub
        with self.app.app_context(),patch('server.gizmoapp_server.commerce.stripe_request',side_effect=stripe):
            handle_event(self.event('checkout.session.completed','evt_checkout','cs_managed'))
            handle_event(self.event())
        self.assertEqual(self.balance(),300)
        self.assertEqual(self.sql('SELECT state FROM billing_orders'),[('paid',)])
        self.assertEqual(len(self.sql('SELECT * FROM billing_mail')),1)

    def test_managed_mismatched_tax_totals_and_adjustments_rollback(self):
        changes=[{'amount_paid':600},{'total':600},{'subtotal':500},{'amount_due':600},
            {'starting_balance':-72},{'amount_remaining':1},
            {'total_taxes':[{'amount':72,'tax_behavior':'inclusive'}]},
            {'total_taxes':[{'amount':-1,'tax_behavior':'exclusive'}]},
            {'total_discount_amounts':[{'amount':10}]},
            {'automatic_tax':{'enabled':True,'status':'requires_location_inputs'}}]
        for change in changes:
            with self.subTest(change=change):
                invoice,sub=self.managed_invoice();invoice.update(change)
                with self.assertRaises(Exception):self.deliver_invoice(invoice=invoice,sub=sub)
        self.assertEqual(self.balance(),50)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM billing_events'),[(0,)])

    def test_proration_extra_lines_and_quantity_are_not_monthly_grants(self):
        for change in ({'quantity':2},{'amount':300},{'proration':True},{'currency':'usd'}):
            invoice,sub=self.managed_invoice();invoice['lines']['data'][0].update(change)
            with self.assertRaises(Exception):self.deliver_invoice(invoice=invoice,sub=sub)
        invoice,sub=self.managed_invoice();invoice['lines']['has_more']=True
        with self.assertRaises(Exception):self.deliver_invoice(invoice=invoice,sub=sub)
        self.assertEqual(self.balance(),50)

    def test_standard_invoice_does_not_silently_accept_new_tax(self):
        invoice,_=self.managed_invoice()
        with self.assertRaises(Exception):self.deliver_invoice(invoice=invoice)
        self.assertEqual(self.balance(),50)

    def test_managed_email_does_not_present_tax_inclusive_payment_as_plan_price(self):
        with self.app.test_request_context():
            rendered=email_content('membership',{'plan':'explore','replies':250,'amount':672,'periodEnd':2000000000,'managed':True})
        self.assertNotIn('6.72 per month',str(rendered))
        self.assertIn('payment receipt',str(rendered))

    def test_donation_confirms_once_without_reply_grant(self):
        self.sql('INSERT INTO billing_customers VALUES (?,?)',('alice','cus_alice'))
        self.sql('INSERT INTO billing_orders(id,user_id,kind,amount,created_at,expires_at) VALUES (?,?,?,?,?,?)',('op','alice','donation',500,1,100))
        remote={'id':'cs_donate','client_reference_id':'op','customer':'cus_alice','status':'complete','payment_status':'paid','currency':'cad','amount_total':500,'mode':'payment'}
        with self.app.app_context(),patch('server.gizmoapp_server.commerce.stripe_request',return_value=remote):
            handle_event(self.event('checkout.session.completed','evt_donate','cs_donate'));handle_event(self.event('checkout.session.completed','evt_redeliver','cs_donate'))
        self.assertEqual(self.balance(),50);self.assertEqual(self.sql('SELECT COUNT(*) FROM billing_mail'),[(1,)])
        self.assertEqual(self.sql('SELECT state FROM billing_orders'),[('paid',)])

    def test_gift_calendar_and_lazy_school_credit_idempotence(self):
        start=int(datetime(2026,1,31,15,tzinfo=UTC).timestamp())
        self.assertEqual(datetime.fromtimestamp(add_months(start,1),UTC).day,28)
        self.assertEqual(datetime.fromtimestamp(add_months(start,2),UTC).day,31)
        self.sql('INSERT INTO promotional_memberships(id,user_id,plan,starts_at,months) VALUES (?,?,?,?,?)',('gift','alice','explore',start,6))
        with self.app.app_context():
            db=get_db();grant_promotion_due(db,'alice',add_months(start,2));grant_promotion_due(db,'alice',add_months(start,2));db.commit()
        self.assertEqual(self.balance(),800)
        # Existing account endpoint lazily grants missed monthly credits with the same response shape.
        self.client.get('/agora/api/account/usage');self.client.get('/agora/api/account/usage')
        self.assertEqual(self.balance(),1550);self.assertEqual(self.sql('SELECT granted_months FROM promotional_memberships'),[(6,)])

    def test_event_exact_window_capacity_and_revision(self):
        now=int(time.time());self.sql('UPDATE giveaway_events SET starts_at=?,ends_at=?',(now+2,now+10))
        self.assertEqual(self.spin().status_code,409)
        self.sql('UPDATE giveaway_events SET starts_at=?,ends_at=?',(now,now))
        self.assertEqual(self.spin().status_code,409)
        self.open_event();self.sql('UPDATE giveaway_events SET revision=?',(self.revision+1,))
        self.assertEqual(self.spin().status_code,409)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM giveaway_entries'),[(0,)])
        self.sql('UPDATE giveaway_events SET revision=?,max_entries=1',(self.revision,))
        with patch('server.gizmoapp_server.giveaway.secrets.randbelow',return_value=0):self.assertEqual(self.spin().status_code,200)
        self.assertEqual(self.spin(self.other).status_code,409)

    def test_repeat_spin_after_closure_returns_saved_result(self):
        self.open_event()
        with patch('server.gizmoapp_server.giveaway.secrets.randbelow',side_effect=[99,899]):first=self.spin()
        self.assertEqual(first.json['result']['prize'],'thirty');self.assertEqual(self.balance(),80)
        self.sql('UPDATE giveaway_events SET ends_at=1')
        self.assertEqual(self.spin().json,first.json);self.assertEqual(self.balance(),80)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM giveaway_entries'),[(1,)])

    def test_small_reply_prize_replaces_candy_and_is_credited_once(self):
        self.open_event()
        prizes=self.client.get('/agora/api/giveaway').json['prizes']
        self.assertNotIn('candy',[p['id'] for p in prizes])
        small=next(p for p in prizes if p['id']=='ten')
        self.assertEqual((small['label'],small['kind'],small['remaining'],small['probability']),('10 AI replies','credits',None,35))
        with patch('server.gizmoapp_server.giveaway.secrets.randbelow',side_effect=[99,70]):
            first=self.spin()
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(first.json['result']['prize'],'ten')
        self.assertIsNone(first.json['result']['claimCode'])
        self.assertEqual(self.spin().json,first.json)
        self.assertEqual(self.balance(),60)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM billing_mail'),[(1,)])
        self.assertEqual(self.client.get('/agora/api/account/usage').json['usage']['remaining'],60)

    def test_retired_prize_is_readable_and_fulfillable_but_cannot_be_reactivated(self):
        self.sql('INSERT INTO giveaway_entries(id,event_id,user_id,prize_id,claim_code,created_at) VALUES (?,?,?,?,?,?)',('old-claim',EVENT_ID,'alice','candy','DA-OLD',100))
        saved=self.client.get('/agora/api/giveaway').json['result']
        self.assertEqual((saved['kind'],saved['label'],saved['claimCode']),('candy','Something sweet','DA-OLD'))
        self.assertEqual(self.spin().json['result'],saved)
        data={'action':'fulfill','entry':'old-claim','reason':'Historical claim collected','operation':secrets.token_hex(16)}
        self.assertEqual(self.post('admin/operator/commerce',data,self.admin).status_code,200)
        self.assertTrue(self.client.get('/agora/api/giveaway').json['result']['fulfilled'])
        body=self.settings();body['prizes'].append({'id':'candy','weight':350,'stock':100})
        self.assertEqual(self.post('admin/operator/commerce',body,self.admin).status_code,400)
        self.assertEqual(self.balance(),50)

    def test_concurrent_draws_never_duplicate_entry_or_cash_inventory(self):
        self.open_event()
        # Only cash and unlimited reply fallback, always pick the first available prize.
        self.sql("UPDATE giveaway_prizes SET weight=CASE WHEN id IN ('cash','thirty') THEN 1 ELSE 0 END")
        self.sql('UPDATE giveaway_events SET thanks_percent=0')
        def run(client):return self.spin(client).status_code
        clients=[self.login('alice'),self.login('alice'),self.login('bob')]
        with patch('server.gizmoapp_server.giveaway.secrets.randbelow',return_value=0),ThreadPoolExecutor(max_workers=3) as pool:
            self.assertEqual(list(pool.map(run,clients)),[200,200,200])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM giveaway_entries'),[(2,)])
        self.assertEqual(self.sql("SELECT claimed FROM giveaway_prizes WHERE id='cash'"),[(1,)])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM giveaway_entries WHERE prize_id='cash'"),[(1,)])

    def test_cash_contact_private_and_only_winner_can_claim(self):
        self.open_event()
        with patch('server.gizmoapp_server.giveaway.secrets.randbelow',side_effect=[99,0]):self.assertEqual(self.spin().status_code,200)
        self.assertEqual(self.post('api/giveaway/claim',{'email':'payout@example.com'},self.other).status_code,404)
        self.assertEqual(self.post('api/giveaway/claim',{'email':'payout@example.com'}).status_code,200)
        own=self.client.get('/agora/api/giveaway');self.assertTrue(own.json['result']['contactSaved']);self.assertNotIn('payout@example.com',own.text)
        self.assertIsNone(self.other.get('/agora/api/giveaway').json['result'])
        self.assertIn('payout@example.com',self.admin.get('/agora/admin/operator/commerce').text)

    def test_initial_odds_sold_out_rescaling_and_gift_reward(self):
        info=self.client.get('/agora/api/giveaway').json
        self.assertEqual([p['probability'] for p in info['prizes']],[.5,1.5,5,35,15,33]);self.assertEqual(info['thanksPercent'],10)
        self.sql("UPDATE giveaway_prizes SET claimed=stock WHERE id='cash'")
        info=self.client.get('/agora/api/giveaway').json
        self.assertEqual(info['prizes'][0]['probability'],0);self.assertAlmostEqual(sum(p['probability'] for p in info['prizes']),90,places=3)
        self.open_event()
        with patch('server.gizmoapp_server.giveaway.secrets.randbelow',side_effect=[99,0]):res=self.spin()
        self.assertEqual(res.json['result']['prize'],'six-months');self.assertEqual(self.balance(),300)
        self.assertEqual(self.sql('SELECT months,granted_months FROM promotional_memberships'),[(6,1)])

    def settings(self):
        return {'action':'settings','revision':self.revision,'thanksPercent':20,'maxEntries':300,'enabled':True,'reason':'Fictional adjustment','operation':secrets.token_hex(16),'prizes':[{'id':row[0],'weight':row[1],'stock':row[2]} for row in self.sql('SELECT id,weight,stock FROM giveaway_prizes WHERE retired=0')]}

    def test_admin_permissions_stock_rules_and_audit(self):
        for path in ('/agora/admin','/agora/admin/commerce','/agora/admin/operator/commerce'):
            self.assertEqual(self.client.get(path).status_code,404)
        self.assertEqual(self.admin.get('/agora/admin/operator/commerce').status_code,200)
        body=self.settings();body['prizes'][0]['stock']=2
        self.assertEqual(self.post('admin/operator/commerce',body,self.admin).status_code,400)
        body=self.settings();body['prizes'][0]['id']=[]
        self.assertEqual(self.post('admin/operator/commerce',body,self.admin).status_code,400)
        body=self.settings();self.assertEqual(self.post('admin/operator/commerce',body,self.admin).status_code,200)
        self.assertEqual(self.post('admin/operator/commerce',body,self.admin).status_code,409)
        info=self.client.get('/agora/api/giveaway').json
        self.assertEqual(info['thanksPercent'],20);self.assertAlmostEqual(sum(p['probability'] for p in info['prizes']),80,places=3)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM admin_audit WHERE action='commerce_settings'"),[(1,)])

    def test_manual_fulfillment_requires_email_and_is_not_a_payment(self):
        self.open_event()
        with patch('server.gizmoapp_server.giveaway.secrets.randbelow',side_effect=[99,0]):entry=self.spin().json['result']['id']
        data={'action':'fulfill','entry':entry,'reason':'Manually paid in fictional test','operation':secrets.token_hex(16)}
        self.assertEqual(self.post('admin/operator/commerce',data,self.admin).status_code,400)
        self.post('api/giveaway/claim',{'email':'payout@example.com'})
        self.assertEqual(self.post('admin/operator/commerce',data,self.admin).status_code,200)
        self.assertEqual(self.post('api/giveaway/claim',{'email':'other@example.com'}).status_code,409)

    def test_mail_outbox_retries_same_content_once_and_branded_templates(self):
        with self.app.app_context():
            db=get_db();queue_mail(db,'donation:test','alice','donation',{'amount':500});db.commit()
            with patch('server.gizmoapp_server.commerce_jobs._deliver',return_value=False) as delivery:
                self.assertEqual(run_jobs(),0);original=delivery.call_args.args[0]
            self.sql('UPDATE billing_mail SET next_attempt=0');self.sql("UPDATE account_users SET email='changed@example.com' WHERE id='alice'")
            with patch('server.gizmoapp_server.commerce_jobs._deliver',return_value=True) as delivery:
                self.assertEqual(run_jobs(),1);self.assertEqual(delivery.call_args.args[0],original);self.assertEqual(run_jobs(),0)
            rendered=email_content('membership',{'plan':'explore','replies':250,'amount':600,'periodEnd':2000000000})
            self.assertIn('250 AI replies added',rendered['html']);self.assertEqual(len(rendered['attachments']),2)
        self.assertEqual(self.sql('SELECT state,attempts FROM billing_mail'),[('sent',2)])
