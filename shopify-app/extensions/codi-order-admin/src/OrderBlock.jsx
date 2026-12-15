import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {useEffect, useState} from 'preact/hooks';
import {API_URL} from './config.js';

export default function extension() {
  render(<OrderBlock />, document.body);
}

const KIND = {FULL: 'Pago completo', DEPOSIT: 'Anticipo', BALANCE: 'Resto'};
const STATUS = {
  PAID: {label: 'Pagado', tone: 'success'},
  PENDING: {label: 'Esperando pago', tone: 'warning'},
  EXPIRED: {label: 'Vencido', tone: 'critical'},
  ON_HOLD: {label: 'Revisar monto', tone: 'critical'},
};

function money(amount) {
  return new Intl.NumberFormat('es-MX', {style: 'currency', currency: 'MXN'}).format(Number(amount));
}

async function api(path, options = {}) {
  const token = await shopify.auth.idToken();
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {...(options.headers || {}), Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `Error ${res.status}`);
  return body;
}

// Nombre, teléfono y producto del pedido para el mensaje de WhatsApp (API directa del admin).
async function orderContact(orderId) {
  const query = `query($id: ID!) { order(id: $id) { phone customer { firstName phone }
    billingAddress { firstName phone } shippingAddress { phone } lineItems(first: 1) { nodes { title } } } }`;
  const res = await fetch('shopify:admin/api/graphql.json', {
    method: 'POST',
    body: JSON.stringify({query, variables: {id: orderId}}),
  });
  const o = (await res.json())?.data?.order;
  if (!o) return {};
  const raw = o.phone || o.customer?.phone || o.billingAddress?.phone || o.shippingAddress?.phone || '';
  const digits = raw.replace(/\D/g, '');
  return {
    name: o.customer?.firstName || o.billingAddress?.firstName || '',
    phone: digits.length >= 10 ? `52${digits.slice(-10)}` : '',
    product: o.lineItems?.nodes?.[0]?.title || '',
  };
}

function whatsappUrl(contact, charge) {
  const hola = contact.name ? `Hola ${contact.name}` : 'Hola';
  const pieza = contact.product ? `tu pieza «${contact.product}»` : 'tu pieza';
  const text = `${hola}, ${pieza} ya está lista 🎉 Paga el resto (${money(charge.amount)}) con CoDi aquí: ${charge.payUrl}`;
  return `https://wa.me/${contact.phone || ''}?text=${encodeURIComponent(text)}`;
}

function OrderBlock() {
  const orderId = shopify.data.selected?.[0]?.id;
  const [charges, setCharges] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [contact, setContact] = useState({});

  useEffect(() => {
    if (!orderId) return;
    orderContact(orderId).then(setContact).catch(() => setContact({}));
  }, [orderId]);

  async function load() {
    try {
      const data = await api(`admin/order?id=${encodeURIComponent(orderId)}`);
      setCharges(data.charges);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    if (!orderId) return undefined;
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [orderId]);

  async function chargeBalance() {
    setBusy(true);
    setError('');
    try {
      await api('admin/balance', {method: 'POST', body: JSON.stringify({orderId})});
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (charges === null) {
    return (
      <s-admin-block heading="Cobros CoDi">
        <s-text>{error || 'Cargando…'}</s-text>
      </s-admin-block>
    );
  }
  if (charges.length === 0) {
    return (
      <s-admin-block heading="Cobros CoDi">
        <s-text color="subdued">Este pedido no se pagó con CoDi.</s-text>
      </s-admin-block>
    );
  }

  const deposit = charges.find((c) => c.kind === 'DEPOSIT');
  const balances = charges.filter((c) => c.kind === 'BALANCE');
  const openBalance = balances.find((c) => c.status === 'PENDING');
  const paidBalance = balances.find((c) => c.status === 'PAID');
  const canChargeBalance = deposit?.status === 'PAID' && !openBalance && !paidBalance;

  return (
    <s-admin-block heading="Cobros CoDi">
      <s-stack direction="block" gap="base">
        {charges.map((c) => (
          <s-stack key={c.id} direction="inline" gap="base" justifyContent="space-between" alignItems="center">
            <s-text>
              {KIND[c.kind] || c.kind}: <s-text type="strong">{money(c.amount)}</s-text>
            </s-text>
            <s-badge tone={STATUS[c.status]?.tone}>{STATUS[c.status]?.label || c.status}</s-badge>
          </s-stack>
        ))}

        {openBalance && (
          <s-banner tone="info" heading="Cobro del resto enviado">
            <s-stack direction="block" gap="small-200">
              <s-text>
                Si el cliente tiene CoDi en su celular, ya le llegó la solicitud. Si no, mándale este link para
                que escanee el QR:
              </s-text>
              <s-link href={openBalance.payUrl} target="_blank">{openBalance.payUrl}</s-link>
            </s-stack>
          </s-banner>
        )}

        {openBalance && openBalance.payUrl && (
          <s-button variant="primary" href={whatsappUrl(contact, openBalance)} target="_blank">
            {contact.phone ? 'Enviar por WhatsApp' : 'Enviar por WhatsApp (elige el chat)'}
          </s-button>
        )}

        {paidBalance && (
          <s-banner tone="success" heading="Pedido pagado completo con CoDi">
            <s-text>No hay saldo pendiente, así que no hay cobro que enviar por WhatsApp.</s-text>
          </s-banner>
        )}

        {canChargeBalance && (
          <s-stack direction="block" gap="small-200">
            <s-button variant="primary" onClick={chargeBalance} loading={busy}>
              Cobrar resto por CoDi
            </s-button>
            <s-text color="subdued">
              Crea el cobro del resto (QR, notificación al banco del cliente y link). Después aparece el botón
              "Enviar por WhatsApp" con el mensaje listo.
            </s-text>
          </s-stack>
        )}

        {deposit && deposit.status !== 'PAID' && (
          <s-text color="subdued">El resto se podrá cobrar cuando el anticipo esté pagado.</s-text>
        )}

        {error && <s-banner tone="critical" heading={error} />}
      </s-stack>
    </s-admin-block>
  );
}
