"""Authenticated read-only order lookup; never accepts a customer ID."""


def orders(db, values, account):
    if account is None:
        return {'sign_in': True, 'orders': []}
    rows = db.execute('''SELECT id,total_vnd,order_state,payment_state,shipping_state,created_at,
            shipping_fee_vnd FROM retail.orders WHERE customer_id=%s
            AND (%s::uuid IS NULL OR id=%s) ORDER BY created_at DESC,id LIMIT 5''',
            (account['id'], values.order_id, values.order_id)).fetchall()
    return {'orders': rows}
