import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {useEffect, useState} from 'preact/hooks';

export default function extension() {
  render(<BalanceCard />, document.body);
}

const API = 'https://xkos7184oe.execute-api.us-east-2.amazonaws.com/prod/admin/customer/';
const POLL_MS = 4000;

function money(amount) {
  return new Intl.NumberFormat('es-MX', {style: 'currency', currency: 'MXN'}).format(Number(amount));
}

async function call(path, options = {}) {
  const token = await shopify.sessionToken.get();
  const res = await fetch(`${API}${path}`, {
    ...options,
    headers: {...(options.headers || {}), Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `Error ${res.status}`);
  return body;
}

function useCountdown(expiresAt) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const left = Math.max(0, Math.floor((expiresAt || 0) - now / 1000));
  return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
}

function BalanceCard() {
  const orderId = shopify.order.value?.id;
  const [charges, setCharges] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState('');

  useEffect(() => {
    if (!orderId) return undefined;
    let stop = false;
    let timer;
    async function poll() {
      try {
        const body = await call(`order?id=${encodeURIComponent(orderId)}`);
        setCharges(body.charges || []);
        setLoadError('');
      } catch (err) {
        setLoadError(err.message || 'error');
      }
      if (!stop) timer = setTimeout(poll, POLL_MS);
    }
    poll();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [orderId]);

  if (!charges) {
    return loadError ? (
      <s-section heading="Pago con CoDi">
        <s-banner tone="warning" heading="No pudimos cargar tu cobro CoDi">
          <s-text>Recarga la página en unos segundos. Si sigue igual, escríbenos y te mandamos el link de pago.</s-text>
          <s-text color="subdued">Detalles: {loadError}</s-text>
        </s-banner>
      </s-section>
    ) : null;
  }
  const deposit = charges.find((c) => c.kind === 'DEPOSIT');
  if (!deposit || deposit.status !== 'PAID') return null; // solo pedidos con anticipo pagado
  const balance = [...charges].reverse().find((c) => c.kind === 'BALANCE');

  async function start() {
    setBusy(true);
    setError('');
    try {
      const body = await call('balance', {method: 'POST', body: JSON.stringify({orderId})});
      setCharges((cs) => [...(cs || []).filter((c) => c.id !== body.charge.id), body.charge]);
    } catch (err) {
      setError(/no es tuyo|no autorizado|sesión/i.test(err.message)
        ? 'No pudimos verificar tu cuenta. Recarga la página e inténtalo de nuevo.'
        : /ya está pagado|saldo pendiente/i.test(err.message) ? err.message
        : 'No pudimos crear el cobro en este momento. Inténtalo de nuevo en unos segundos.');
    }
    setBusy(false);
  }

  if (balance && balance.status === 'PAID') {
    return (
      <s-banner tone="success" heading="¡Pago recibido!">
        <s-text>Pagaste el resto ({money(balance.amount)}) con CoDi. Te avisaremos cuando enviemos tu pieza.</s-text>
      </s-banner>
    );
  }

  const open = balance && balance.status === 'PENDING' && balance.expiresAt > Date.now() / 1000;
  const total = shopify.order.value?.totalPrice?.amount ?? shopify.cost?.totalAmount?.value?.amount;
  const rest = total != null ? Number(total) - Number(deposit.amount) : null;
  return (
    <s-section heading="Paga el resto con CoDi">
      <s-stack gap="base">
        <s-text color="subdued">
          Anticipo pagado {money(deposit.amount)}{rest != null && rest > 0 ? ` · Restante ${money(rest)}` : ''}
        </s-text>
        {open ? <PendingBalance charge={balance} /> : (
          <s-stack gap="small-200">
            <s-text>Tu pieza ya está en el taller. Paga el resto desde la app de tu banco, sin tarjeta y sin comisiones.</s-text>
            <s-button variant="primary" inlineSize="fill" loading={busy} onClick={start}>Pagar el resto con CoDi</s-button>
          </s-stack>
        )}
        {error && <s-banner tone="critical" heading={error} />}
      </s-stack>
    </s-section>
  );
}

function PendingBalance({charge}) {
  const countdown = useCountdown(charge.expiresAt);
  return (
    <s-box background="subdued" borderRadius="large" padding="large">
      <s-stack gap="base" alignItems="center">
        <s-stack gap="none" alignItems="center">
          <s-text color="subdued">Pagas ahora con CoDi</s-text>
          <s-heading>{money(charge.amount)}</s-heading>
        </s-stack>
        {charge.qrString && (
          <s-box background="base" borderRadius="base" padding="base" inlineSize="200px">
            <s-qr-code content={charge.qrString} size="fill" accessibilityLabel="Código QR de cobro CoDi" />
          </s-box>
        )}
        <s-text color="subdued">Abre tu app bancaria → CoDi → escanea</s-text>
        <s-text color="subdued">Esperando tu pago · vence en {countdown}</s-text>
        {charge.payUrl && <s-link href={charge.payUrl} target="_blank">Abrir página de pago</s-link>}
      </s-stack>
    </s-box>
  );
}
