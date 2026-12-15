import {useEffect, useState} from 'preact/hooks';

const API = 'https://xkos7184oe.execute-api.us-east-2.amazonaws.com/prod/admin/customer/';

export function money(amount) {
  return new Intl.NumberFormat('es-MX', {style: 'currency', currency: 'MXN'}).format(Number(amount));
}

// Comisión típica de tarjeta en México: 3.6% + $3 MXN, más IVA (estimado).
export function cardFee(amount) {
  return (Number(amount) * 0.036 + 3) * 1.16;
}

async function customerOrders() {
  const query = `query { customer { orders(first: 15, sortKey: PROCESSED_AT, reverse: true) {
    nodes { id name totalPrice { amount } } } } }`;
  const res = await fetch('shopify://customer-account/api/2026-10/graphql.json', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({query}),
  });
  const body = await res.json();
  return body?.data?.customer?.orders?.nodes || [];
}

async function chargesFor(orderId) {
  const token = await shopify.sessionToken.get();
  const res = await fetch(`${API}order?id=${encodeURIComponent(orderId)}`, {
    headers: {Authorization: `Bearer ${token}`},
  });
  if (!res.ok) return [];
  return (await res.json()).charges || [];
}

// Pedidos del cliente con sus cobros CoDi. Solo lectura: no crea cobros.
export function useCodiOrders() {
  const [orders, setOrders] = useState(null);
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const list = await customerOrders();
        const withCharges = await Promise.all(list.map(async (o) => ({...o, charges: await chargesFor(o.id)})));
        if (alive) setOrders(withCharges.filter((o) => o.charges.length > 0));
      } catch (err) {
        if (alive) setOrders([]);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);
  return orders;
}

export function orderUrl(orderId) {
  return `shopify:customer-account/orders/${String(orderId).split('/').pop()}`;
}

export function summary(order) {
  const deposit = order.charges.find((c) => c.kind === 'DEPOSIT');
  const balance = [...order.charges].reverse().find((c) => c.kind === 'BALANCE');
  const paid = order.charges.filter((c) => c.status === 'PAID');
  return {
    deposit,
    balance,
    paidTotal: paid.reduce((s, c) => s + Number(c.amount), 0),
    saved: paid.reduce((s, c) => s + cardFee(c.amount), 0),
    inProgress: deposit?.status === 'PAID' && balance?.status !== 'PAID',
    total: Number(order.totalPrice?.amount ?? 0),
  };
}
