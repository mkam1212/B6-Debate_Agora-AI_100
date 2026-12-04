"""Validate a complete, fixed-price monthly invoice before granting replies."""
from .account_api import AccountError


def validate_paid_cycle(invoice, subscription, amount):
    """Amounts remain in the integration currency, including Adaptive Pricing.

    Only Stripe-calculated taxes may change the fixed price. Discounts, balance
    adjustments, prorations and partial payments need a separate reconciliation.
    The caller checks the owner, subscription and configured price ID as well.
    """
    def require(condition):
        if not condition:
            raise AccountError('Invoice does not match a membership cycle.', 400)

    lines = invoice.get('lines') or {}
    require(not lines.get('has_more') and len(lines.get('data', [])) == 1)
    line = lines['data'][0]
    require(line.get('currency') == invoice.get('currency') == 'cad')
    require(type(line.get('quantity')) is int and line['quantity'] == 1)
    require(type(line.get('amount')) is int and line['amount'] == amount)
    parent = (line.get('parent') or {}).get('subscription_item_details') or {}
    require(not line.get('proration') and not parent.get('proration'))
    if parent.get('subscription'):
        require(parent['subscription'] == subscription['id'])
    require(not any(invoice.get(k) for k in ('discounts', 'total_discount_amounts',
        'total_pretax_credit_amounts', 'shipping_cost')))
    require(not any(line.get(k) for k in ('discounts', 'discount_amounts', 'pretax_credit_amounts')))
    require(invoice.get('collection_method') == 'charge_automatically')
    require(not invoice.get('paid_out_of_band'))
    for key in ('starting_balance', 'ending_balance', 'amount_remaining'):
        require(type(invoice.get(key)) is int and invoice[key] == 0)

    managed = (subscription.get('managed_payments') or {}).get('enabled') is True
    taxes = invoice.get('total_taxes') or []
    require(isinstance(taxes, list))
    exclusive, inclusive = 0, 0
    price = subscription['items']['data'][0]['price']
    if managed:
        automatic = invoice.get('automatic_tax') or {}
        require(automatic.get('enabled') is True and automatic.get('status') == 'complete')
        require(price.get('tax_behavior') in ('exclusive', 'inclusive'))
    else:
        require(not taxes)
    for tax in taxes:
        require(isinstance(tax, dict) and type(tax.get('amount')) is int and tax['amount'] >= 0)
        require(tax.get('tax_behavior') == price.get('tax_behavior'))
        if tax['tax_behavior'] == 'exclusive':
            exclusive += tax['amount']
        else:
            inclusive += tax['amount']
    require(inclusive <= amount)
    expected = {'subtotal': amount, 'total': amount + exclusive,
                'amount_due': amount + exclusive, 'amount_paid': amount + exclusive}
    for key, value in expected.items():
        require(type(invoice.get(key)) is int and invoice[key] == value)
    if managed:
        require(invoice.get('total_excluding_tax') == amount - inclusive)
    return line
