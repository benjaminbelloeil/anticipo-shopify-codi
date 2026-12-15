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
    billingAddress { firstName phone } shippingAddress { phone } lineItems(first: 1) { nodes { title } }
    totalPriceSet { shopMoney { amount } } } }`;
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
    total: o.totalPriceSet?.shopMoney?.amount ?? null,
  };
}

function whatsappText(contact, charge) {
  const hola = contact.name ? `Hola ${contact.name}` : 'Hola';
  const pieza = contact.product ? `tu pieza «${contact.product}»` : 'tu pieza';
  // Sin emojis: WhatsApp de escritorio rompe los caracteres fuera del plano básico al abrir wa.me.
  return `${hola}, ${pieza} de Anticipo Artesanías ya está lista. Paga el resto (${money(charge.amount)}) con CoDi desde la app de tu banco aquí: ${charge.payUrl}`;
}

function whatsappUrl(contact, charge) {
  return `https://wa.me/${contact.phone || ''}?text=${encodeURIComponent(whatsappText(contact, charge))}`;
}

// Comisión típica de tarjeta en México: 3.6% + $3 MXN, más IVA (estimado).
function cardFee(amount) {
  return (Number(amount) * 0.036 + 3) * 1.16;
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
  const paid = charges.filter((c) => c.status === 'PAID');
  const paidTotal = paid.reduce((sum, c) => sum + Number(c.amount), 0);
  const orderTotal = contact.total != null ? Number(contact.total) : null;
  const pending = orderTotal != null ? Math.max(0, orderTotal - paidTotal) : null;
  const saved = paid.reduce((sum, c) => sum + cardFee(c.amount), 0);
  const header = paidBalance || (!deposit && paid.length)
    ? {label: 'Pagado completo', tone: 'success'}
    : deposit?.status === 'PAID'
      ? {label: openBalance ? 'Resto enviado' : 'Anticipo pagado · resto pendiente', tone: 'warning'}
      : {label: 'Esperando pago', tone: 'info'};

  return (
    <s-admin-block heading="Cobros CoDi">
      <s-stack direction="block" gap="base">
        <s-stack direction="inline" gap="small-200" alignItems="center">
          <s-badge tone={header.tone}>{header.label}</s-badge>
          {saved > 0 && <s-text color="subdued">Ahorro vs tarjeta ≈ {money(saved)}</s-text>}
        </s-stack>

        <s-box background="subdued" borderRadius="base" padding="base">
          <s-grid gridTemplateColumns="1fr 1fr 1fr" gap="base">
            <s-stack direction="block" gap="small-100">
              <s-text color="subdued">Total</s-text>
              <s-text type="strong">{orderTotal != null ? money(orderTotal) : '—'}</s-text>
            </s-stack>
            <s-stack direction="block" gap="small-100">
              <s-text color="subdued">Pagado con CoDi</s-text>
              <s-text type="strong">{money(paidTotal)}</s-text>
            </s-stack>
            <s-stack direction="block" gap="small-100">
              <s-text color="subdued">Pendiente</s-text>
              <s-text type="strong">{pending != null ? money(pending) : '—'}</s-text>
            </s-stack>
          </s-grid>
        </s-box>

        <s-stack direction="block" gap="small-200">
          {charges.map((c) => (
            <s-stack key={c.id} direction="inline" gap="base" justifyContent="space-between" alignItems="center">
              <s-text>
                {KIND[c.kind] || c.kind} · <s-text type="strong">{money(c.amount)}</s-text>
              </s-text>
              <s-badge tone={STATUS[c.status]?.tone}>{STATUS[c.status]?.label || c.status}</s-badge>
            </s-stack>
          ))}
        </s-stack>

        {openBalance && openBalance.payUrl && (
          <s-box border="base" borderRadius="base" padding="base">
            <s-stack direction="block" gap="base">
              <s-stack direction="block" gap="small-100">
                <s-text type="strong">Manda el cobro del resto al cliente</s-text>
                <s-text color="subdued">
                  Si su celular tiene CoDi, ya le llegó la solicitud a su banco. Mándale también el link por WhatsApp.
                </s-text>
              </s-stack>
              <s-box background="subdued" borderRadius="base" padding="base">
                <s-text color="subdued">{whatsappText(contact, openBalance)}</s-text>
              </s-box>
              <s-stack direction="inline" gap="small-200">
                <s-button variant="primary" href={whatsappUrl(contact, openBalance)} target="_blank">
                  {contact.phone ? 'Enviar por WhatsApp' : 'Enviar por WhatsApp (elige el chat)'}
                </s-button>
                <s-button href={openBalance.payUrl} target="_blank">Ver página de pago</s-button>
              </s-stack>
              <s-text-field label="Link de pago (para copiar)" value={openBalance.payUrl} readOnly />
            </s-stack>
          </s-box>
        )}

        {paidBalance && (
          <s-banner tone="success" heading="Pedido pagado completo con CoDi">
            <s-text>No hay saldo pendiente. El taller recibió el 100% de banco a banco.</s-text>
          </s-banner>
        )}

        {canChargeBalance && (
          <s-box border="base" borderRadius="base" padding="base">
            <s-stack direction="block" gap="small-200">
              <s-text type="strong">¿La pieza ya está lista?</s-text>
              <s-text color="subdued">
                Crea el cobro del resto: QR, notificación al banco del cliente y un link para mandarle por WhatsApp.
              </s-text>
              <s-button variant="primary" onClick={chargeBalance} loading={busy}>
                Cobrar resto por CoDi
              </s-button>
            </s-stack>
          </s-box>
        )}

        {deposit && deposit.status !== 'PAID' && (
          <s-text color="subdued">El resto se podrá cobrar cuando el anticipo esté pagado.</s-text>
        )}

        {error && <s-banner tone="critical" heading={error} />}
      </s-stack>
    </s-admin-block>
  );
}
