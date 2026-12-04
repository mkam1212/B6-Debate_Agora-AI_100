"""Website-only payments with signed webhooks and idempotent wallet grants."""
import calendar
import hashlib
import hmac
import json
import re
import secrets
import time
from datetime import datetime, UTC
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from flask import current_app, jsonify, request, session, render_template
from .account_api import AccountError, _require_user, _rate_limit, current_user
from .account_usage import ensure_wallet
from .config import scoped_path
from .db import get_db, WRITE_LOCK
from .views import _public_prefix
from .commerce_validation import validate_paid_cycle

PLANS = {
    'spark': {'name': 'Spark', 'amount': 300, 'replies': 100, 'description': 'A little room to think.'},
    'explore': {'name': 'Explore', 'amount': 600, 'replies': 250, 'description': 'Follow your curiosity further.'},
    'deep-dive': {'name': 'Deep Dive', 'amount': 1000, 'replies': 500, 'description': 'For the questions you keep coming back to.'},
}


def payload():
    expected, supplied = session.get('csrf'), request.headers.get('X-CSRF-Token', '')
    if not isinstance(expected, str) or not hmac.compare_digest(expected.encode(), supplied.encode()):
        raise AccountError('Your session changed. Reopen this page and try again.', 403)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise AccountError('Expected a JSON object.')
    return data


def public_origin():
    value = current_app.config.get('PUBLIC_APP_URL', '').rstrip('/')
    parsed = urlsplit(value)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise AccountError('Payments are not available yet.', 503)
    return value + scoped_path(current_app.config['URL_PREFIX'])


def portal_enabled():
    # Stopping new sales must not stop existing customers cancelling renewal.
    return bool(current_app.config.get('STRIPE_SECRET_KEY') and current_app.config.get('STRIPE_PORTAL_CONFIGURATION'))


def enabled():
    return bool(current_app.config.get('BILLING_ENABLED') and portal_enabled() and current_app.config.get('STRIPE_WEBHOOK_SECRET') and all(current_app.config.get('STRIPE_PRICE_'+p.upper().replace('-', '_')) for p in PLANS))


def donations_enabled():
    return enabled() and bool(current_app.config.get('DONATIONS_ENABLED'))


def stripe_request(path, data=None, *, key=None):
    """Only the fixed Stripe origin receives credentials. Never log provider bodies."""
    headers = {'Authorization': 'Bearer '+current_app.config['STRIPE_SECRET_KEY'], 'Stripe-Version': '2026-11-18.endive'}
    if key:
        headers['Idempotency-Key'] = 'agora-'+key
    body = urlencode(data).encode() if data is not None else None
    if body is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    try:
        with urlopen(Request('https://api.stripe.com/v1/'+path, data=body, headers=headers), timeout=20) as response:
            return json.loads(response.read(2_000_000))
    except (HTTPError, URLError, OSError, ValueError):
        raise AccountError('The payment service is taking a moment. Please try again.', 502) from None


def object_id(value):
    value = value.get('id') if isinstance(value, dict) else value
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9_]{3,180}', value):
        raise AccountError('Payment information is incomplete.', 400)
    return value


def credit(connection, uid, kind, reference, amount):
    ensure_wallet(connection, uid)
    inserted = connection.execute('INSERT OR IGNORE INTO account_usage_entries VALUES (?,?,?,?,?,?)',
        (secrets.token_hex(16), uid, kind, amount, reference, int(time.time()))).rowcount
    if inserted:
        connection.execute('UPDATE account_wallets SET balance=balance+? WHERE user_id=?', (amount, uid))
    return bool(inserted)


def queue_mail(db, mid, uid, kind, context):
    db.execute('INSERT OR IGNORE INTO billing_mail(id,user_id,kind,context_json,created_at) VALUES (?,?,?,?,?)',
               (mid, uid, kind, json.dumps(context), int(time.time())))


def add_months(timestamp, count):
    dt = datetime.fromtimestamp(timestamp, UTC)
    month = dt.year*12+dt.month-1+count
    year, month = divmod(month, 12)
    return int(dt.replace(year=year, month=month+1, day=min(dt.day, calendar.monthrange(year, month+1)[1])).timestamp())


def grant_promotion_due(db, uid, now=None):
    """Called inside the caller's wallet transaction; safe for pinned school clients."""
    now = int(time.time()) if now is None else now
    for row in db.execute('SELECT * FROM promotional_memberships WHERE user_id=? AND granted_months<months', (uid,)).fetchall():
        done = row['granted_months']
        while done < row['months'] and add_months(row['starts_at'], done) <= now:
            credit(db, uid, 'membership_gift', row['id']+':'+str(done), PLANS[row['plan']]['replies'])
            done += 1
        db.execute('UPDATE promotional_memberships SET granted_months=? WHERE id=?', (done, row['id']))


def membership_state(uid):
    db = get_db()
    row = db.execute('SELECT * FROM billing_subscriptions WHERE user_id=? ORDER BY period_end DESC LIMIT 1', (uid,)).fetchone()
    gifts = db.execute('SELECT plan,starts_at,months FROM promotional_memberships WHERE user_id=?', (uid,)).fetchall()
    now = int(time.time())
    return {'subscription': ({'plan':row['plan'], 'name':PLANS[row['plan']]['name'], 'status':row['status'], 'periodEnd':row['period_end'], 'cancelAtEnd':bool(row['cancel_at_end'])} if row else None),
            'gifts':[{'plan':g['plan'], 'name':PLANS[g['plan']]['name'], 'endsAt':add_months(g['starts_at'],g['months'])} for g in gifts if add_months(g['starts_at'],g['months'])>now]}


def _customer(uid, email):
    db = get_db()
    row = db.execute('SELECT customer_id FROM billing_customers WHERE user_id=?', (uid,)).fetchone()
    if row:
        return row[0]
    customer = stripe_request('customers', {'email':email, 'metadata[agora_user_id]':uid}, key='customer-'+uid)
    cid = object_id(customer)
    with WRITE_LOCK:
        db.execute('INSERT OR IGNORE INTO billing_customers VALUES (?,?)', (uid,cid))
        db.commit()
    return db.execute('SELECT customer_id FROM billing_customers WHERE user_id=?', (uid,)).fetchone()[0]


def reconcile_checkout(uid, now):
    """Recover expired/abandoned membership checkout without risking a second charge."""
    db = get_db()
    row = db.execute("SELECT * FROM billing_orders WHERE user_id=? AND kind='membership' AND state IN ('pending','open') AND expires_at<=?", (uid,now)).fetchone()
    if not row:
        return
    remote = None
    if row['session_id']:
        remote = stripe_request('checkout/sessions/'+object_id(row['session_id']))
    else:
        customer = db.execute('SELECT customer_id FROM billing_customers WHERE user_id=?',(uid,)).fetchone()
        if customer:
            # A timeout can hide a successfully created session. Reconcile first.
            result = stripe_request('checkout/sessions?'+urlencode({'customer':customer[0],'created[gte]':row['created_at']-60,'limit':100}))
            if result.get('has_more'):
                raise AccountError('Your previous checkout is still being checked. Please try again later.',409)
            matches = [s for s in result.get('data',[]) if s.get('client_reference_id')==row['id']]
            remote = matches[0] if matches else None
    if remote and remote.get('status')!='expired':
        raise AccountError('Your payment is being confirmed. Please wait a moment.',409)
    with WRITE_LOCK:
        db.execute("UPDATE billing_orders SET state='expired' WHERE id=? AND state IN ('pending','open')",(row['id'],))
        db.commit()


def create_checkout(user, data):
    if not enabled():
        raise AccountError('Payments open soon. Your free replies are still available.', 503)
    kind = data.get('kind')
    plan = data.get('plan') if kind == 'membership' else None
    if kind == 'membership' and isinstance(plan, str) and plan in PLANS:
        amount = PLANS[plan]['amount']
    elif kind == 'donation' and type(data.get('amount')) is int and 200 <= data['amount'] <= 100000:
        amount = data['amount']
    else:
        raise AccountError('Choose a plan or enter CAD $2–$1,000.')
    if kind == 'donation' and not donations_enabled():
        raise AccountError('Support payments open soon.', 503)
    op = data.get('operation', '')
    if not isinstance(op, str) or not re.fullmatch(r'[a-f0-9]{32}',op):
        raise AccountError('Reopen this form and try again.')
    _rate_limit('checkout:'+user['id'], 20, 3600)
    db, now = get_db(), int(time.time())
    if kind == 'membership':
        reconcile_checkout(user['id'], now)
    with WRITE_LOCK:
        db.execute('BEGIN IMMEDIATE')
        try:
            row = db.execute('SELECT * FROM billing_orders WHERE id=?', (op,)).fetchone()
            if row and (row['user_id'],row['kind'],row['plan'],row['amount']) != (user['id'],kind,plan,amount):
                raise AccountError('This payment form has already been used.',409)
            if kind == 'membership':
                existing = db.execute("SELECT 1 FROM billing_subscriptions WHERE user_id=? AND (status IN ('active','trialing','past_due','unpaid','incomplete') OR period_end>?)", (user['id'],now)).fetchone()
                if existing:
                    raise AccountError('Manage your current membership before starting another.',409)
                pending = db.execute("SELECT * FROM billing_orders WHERE user_id=? AND kind='membership' AND state IN ('pending','open')", (user['id'],)).fetchone()
                if pending:
                    row = pending
                    if row['plan'] != plan:
                        raise AccountError('Finish or wait for your current checkout to expire before changing plans.',409)
            if not row:
                db.execute('INSERT INTO billing_orders(id,user_id,kind,plan,amount,created_at,expires_at) VALUES (?,?,?,?,?,?,?)', (op,user['id'],kind,plan,amount,now,now+3600))
                row = db.execute('SELECT * FROM billing_orders WHERE id=?', (op,)).fetchone()
            db.commit()
        except BaseException:
            db.rollback(); raise
    if row['state'] == 'paid':
        return {'url':public_origin()+('membership' if kind=='membership' else 'donate')+'?payment=success'}
    if row['state'] in ('expired','failed'):
        raise AccountError('This checkout expired. Reopen the form to try again.',409)
    if row['checkout_url'] and row['expires_at']>now:
        return {'url':row['checkout_url']}
    if row['session_id']:
        remote = stripe_request('checkout/sessions/'+object_id(row['session_id']))
        if remote.get('status') == 'expired':
            with WRITE_LOCK:
                db.execute("UPDATE billing_orders SET state='expired' WHERE id=? AND state!='paid'",(row['id'],)); db.commit()
            raise AccountError('This checkout expired. Reopen the form to try again.',409)
        raise AccountError('Your payment is being confirmed. Please wait a moment.',409)
    cid = _customer(user['id'], user['email'])
    origin = public_origin()
    values={'mode':'subscription' if kind=='membership' else 'payment', 'customer':cid,
        'client_reference_id':row['id'], 'metadata[agora_order_id]':row['id'], 'metadata[agora_user_id]':user['id'],
        'success_url':origin+('membership' if kind=='membership' else 'donate')+'?payment=success',
        'cancel_url':origin+('membership' if kind=='membership' else 'donate')+'?payment=cancelled',
        'expires_at':row['expires_at'], 'line_items[0][quantity]':1,
        'allow_promotion_codes':'false'}
    managed = kind == 'membership' and bool(current_app.config.get('STRIPE_MANAGED_PAYMENTS'))
    values['managed_payments[enabled]'] = 'true' if managed else 'false'
    if not managed:
        values['allowed_payment_method_types[0]'] = 'card'
    if kind=='membership':
        values.update({'line_items[0][price]':current_app.config['STRIPE_PRICE_'+plan.upper().replace('-','_')],
                       'subscription_data[metadata][agora_user_id]':user['id']})
    else:
        values.update({'line_items[0][price_data][currency]':'cad', 'line_items[0][price_data][unit_amount]':amount,
            'line_items[0][price_data][product_data][name]':'Support Debate Agora',
            'line_items[0][price_data][product_data][description]':'An optional tip for using Debate Agora. No extra replies or membership.',
            'submit_type':'pay'})
    remote = stripe_request('checkout/sessions', values, key='checkout-'+row['id'])
    url=remote.get('url','')
    if urlsplit(url).scheme!='https' or urlsplit(url).hostname!='checkout.stripe.com':
        raise AccountError('Checkout is temporarily unavailable.',502)
    with WRITE_LOCK:
        db.execute("UPDATE billing_orders SET session_id=?,checkout_url=?,state=CASE WHEN state='pending' THEN 'open' ELSE state END WHERE id=?", (object_id(remote),url,row['id']))
        db.commit()
    return {'url':url}


def verify_event(raw, signature):
    key = current_app.config.get('STRIPE_WEBHOOK_SECRET','')
    if not key:
        raise AccountError('Payments are not configured.',503)
    parts = [p.split('=',1) for p in signature.split(',') if '=' in p]
    try:
        stamp = int(next(v for k,v in parts if k=='t'))
    except (ValueError,StopIteration):
        raise AccountError('Invalid signature.',400) from None
    if abs(time.time()-stamp)>300:
        raise AccountError('Invalid signature.',400)
    digest=hmac.new(key.encode(),str(stamp).encode()+b'.'+raw,hashlib.sha256).hexdigest()
    if not any(k=='v1' and re.fullmatch(r'[a-f0-9]{64}',v) and hmac.compare_digest(digest,v) for k,v in parts):
        raise AccountError('Invalid signature.',400)
    try:
        event=json.loads(raw)
        object_id(event['id']); object_id(event['data']['object']['id'])
        if not isinstance(event.get('type'), str):
            raise ValueError()
        mode=re.match(r'^(?:sk|rk)_(test|live)_',current_app.config.get('STRIPE_SECRET_KEY',''))
        if not mode or type(event.get('livemode')) is not bool or event['livemode'] != (mode[1]=='live'):
            raise ValueError()
        return event
    except (ValueError,TypeError,KeyError,AttributeError):
        raise AccountError('Invalid payment event.',400) from None


def _subscription(remote):
    cid=object_id(remote['customer'])
    row=get_db().execute('SELECT user_id FROM billing_customers WHERE customer_id=?',(cid,)).fetchone()
    if not row:
        return None
    items=remote.get('items',{}).get('data',[])
    if remote.get('items',{}).get('has_more') or len(items)!=1 or items[0].get('quantity',1)!=1:
        raise AccountError('Unexpected membership items.',400)
    price=items[0]['price']
    plans={current_app.config.get('STRIPE_PRICE_'+key.upper().replace('-','_')):key for key in PLANS}
    plan=plans.get(object_id(price))
    if not isinstance(price,dict) or not plan or price.get('currency')!='cad' or price.get('unit_amount')!=PLANS[plan]['amount'] or price.get('recurring',{}).get('interval')!='month' or price.get('recurring',{}).get('interval_count',1)!=1:
        raise AccountError('Membership price does not match the configured plan.',400)
    return row['user_id'],plan


def handle_event(event):
    db=get_db()
    if db.execute('SELECT 1 FROM billing_events WHERE id=?',(event['id'],)).fetchone():
        return
    kind=event['type']; oid=object_id(event['data']['object']['id'])
    remote=None; sub=None; invoice=None; member=None
    if kind in ('checkout.session.completed','checkout.session.async_payment_succeeded','checkout.session.expired'):
        remote=stripe_request('checkout/sessions/'+oid)
        if remote.get('mode') == 'subscription' and remote.get('payment_status') == 'paid':
            # The paid invoice is authoritative for both taxed Checkout and renewals.
            invoice = stripe_request('invoices/'+object_id(remote.get('invoice')))
            sub = stripe_request('subscriptions/'+object_id(remote.get('subscription')))
            member = _subscription(sub)
    elif kind in ('invoice.paid','invoice.payment_failed'):
        invoice=stripe_request('invoices/'+oid)
        subid=invoice.get('subscription') or ((invoice.get('parent') or {}).get('subscription_details') or {}).get('subscription')
        if subid:
            sub=stripe_request('subscriptions/'+object_id(subid)); member=_subscription(sub)
    elif kind in ('customer.subscription.updated','customer.subscription.deleted','customer.subscription.created'):
        sub=stripe_request('subscriptions/'+oid); member=_subscription(sub)
    with WRITE_LOCK:
        db.execute('BEGIN IMMEDIATE')
        try:
            if db.execute('SELECT 1 FROM billing_events WHERE id=?',(event['id'],)).fetchone():
                db.rollback(); return
            now=int(time.time())
            if remote:
                order=db.execute('SELECT * FROM billing_orders WHERE id=?',(remote.get('client_reference_id'),)).fetchone()
                customer=db.execute('SELECT user_id FROM billing_customers WHERE customer_id=?',(object_id(remote['customer']),)).fetchone()
                if order and customer and customer[0]==order['user_id']:
                    if remote.get('status')=='expired':
                        db.execute("UPDATE billing_orders SET state='expired' WHERE id=? AND state!='paid'",(order['id'],))
                    elif remote.get('payment_status')=='paid':
                        expected_mode='payment' if order['kind']=='donation' else 'subscription'
                        if remote.get('currency')!='cad' or remote.get('mode')!=expected_mode:
                            raise AccountError('Payment total does not match.',400)
                        if order['kind'] == 'membership':
                            invoice_sub = invoice.get('subscription') or ((invoice.get('parent') or {}).get('subscription_details') or {}).get('subscription')
                            if member != (order['user_id'], order['plan']) or invoice.get('status') != 'paid' or object_id(invoice_sub) != object_id(sub) or remote.get('amount_total') != invoice.get('total'):
                                raise AccountError('Membership checkout does not match its invoice.',400)
                            validate_paid_cycle(invoice, sub, order['amount'])
                        elif remote.get('amount_total')!=order['amount']:
                            raise AccountError('Payment total does not match.',400)
                        db.execute("UPDATE billing_orders SET state='paid',session_id=? WHERE id=?",(oid,order['id']))
                        if order['kind']=='donation':
                            queue_mail(db,'donation:'+oid,order['user_id'],'donation',{'amount':order['amount']})
            if sub and member:
                uid,plan=member
                db.execute('INSERT INTO billing_subscriptions(id,user_id,plan,status,cancel_at_end,updated_at) VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET plan=excluded.plan,status=excluded.status,cancel_at_end=excluded.cancel_at_end,updated_at=excluded.updated_at',
                    (object_id(sub),uid,plan,sub['status'],int(bool(sub.get('cancel_at_period_end') or sub.get('cancel_at'))),now))
                if invoice and invoice.get('status')=='paid' and invoice.get('billing_reason') in ('subscription_create','subscription_cycle'):
                    if object_id(invoice.get('customer'))!=object_id(sub['customer']):
                        raise AccountError('Invoice does not match a membership cycle.',400)
                    line=validate_paid_cycle(invoice, sub, PLANS[plan]['amount'])
                    priceid=line.get('price') or line.get('pricing',{}).get('price_details',{}).get('price')
                    if object_id(priceid)!=current_app.config['STRIPE_PRICE_'+plan.upper().replace('-','_')]:
                        raise AccountError('Invoice plan does not match.',400)
                    start,end=line['period']['start'],line['period']['end']
                    if type(start)is not int or type(end)is not int or end<=start:
                        raise AccountError('Invalid billing period.',400)
                    inserted=db.execute('INSERT OR IGNORE INTO billing_invoices VALUES (?,?,?,?,?,?,?,?,?)', (invoice['id'],sub['id'],uid,plan,invoice['amount_paid'],PLANS[plan]['replies'],start,end,now)).rowcount
                    if inserted:
                        credit(db,uid,'membership',invoice['id'],PLANS[plan]['replies'])
                        queue_mail(db,'invoice:'+invoice['id'],uid,'membership',{'plan':plan,'amount':invoice['amount_paid'],'replies':PLANS[plan]['replies'],'periodEnd':end,'managed':(sub.get('managed_payments') or {}).get('enabled') is True})
                    db.execute('UPDATE billing_subscriptions SET period_start=CASE WHEN period_end<? THEN ? ELSE period_start END,period_end=MAX(period_end,?) WHERE id=?',(end,start,end,sub['id']))
                    db.execute("UPDATE billing_orders SET state='paid' WHERE user_id=? AND kind='membership' AND state IN ('open','pending')",(uid,))
            db.execute('INSERT INTO billing_events VALUES (?,?,?)',(event['id'],kind,now))
            db.commit()
        except BaseException:
            db.rollback(); raise


def register_commerce_routes(app):
    prefix=app.config['URL_PREFIX']
    for page in ('membership','donate','spin'):
        def render(page=page):
            return render_template('commerce.html', page=page, base=scoped_path(_public_prefix()), assets=scoped_path(_public_prefix(),'app/text/'))
        app.add_url_rule(scoped_path(prefix,page), 'commerce_'+page, render)

    @app.after_request
    def private_commerce(response):
        if request.path.startswith((scoped_path(prefix,'api/membership'),scoped_path(prefix,'api/giveaway'))) or request.endpoint in ('commerce_membership','commerce_donate','commerce_spin'):
            response.headers['Cache-Control']='private, no-store'
            response.headers['Referrer-Policy']='same-origin'
        return response

    @app.get(scoped_path(prefix,'api/membership'))
    def membership_info():
        user=current_user()
        return jsonify(enabled=enabled(), donationsEnabled=donations_enabled(), managedPayments=bool(current_app.config.get('STRIPE_MANAGED_PAYMENTS')), portalAvailable=portal_enabled(), plans=[{'id':key,**value} for key,value in PLANS.items()], membership=membership_state(user['id']) if user else None)

    @app.post(scoped_path(prefix,'api/membership/checkout'))
    def checkout():
        return jsonify(create_checkout(_require_user(),payload()))

    @app.post(scoped_path(prefix,'api/membership/portal'))
    def portal():
        user=_require_user(); payload()
        if not portal_enabled():
            raise AccountError('Payments are not available yet.',503)
        _rate_limit('portal:'+user['id'],20,3600)
        row=get_db().execute('SELECT customer_id FROM billing_customers WHERE user_id=?',(user['id'],)).fetchone()
        if not row:
            raise AccountError('There is no billing account yet.',404)
        result=stripe_request('billing_portal/sessions',{'customer':row[0],'return_url':public_origin()+'membership','configuration':current_app.config['STRIPE_PORTAL_CONFIGURATION']})
        url=result.get('url','')
        if urlsplit(url).scheme!='https' or urlsplit(url).hostname!='billing.stripe.com':
            raise AccountError('Billing settings are temporarily unavailable.',502)
        return jsonify(url=url)

    @app.post(scoped_path(prefix,'api/membership/webhook'))
    def stripe_webhook():
        if request.content_length and request.content_length>1_000_000:
            raise AccountError('Event too large.',413)
        event=verify_event(request.get_data(),request.headers.get('Stripe-Signature',''))
        handle_event(event)
        return jsonify(received=True)
