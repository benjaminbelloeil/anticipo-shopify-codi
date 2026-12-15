import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {useEffect, useRef, useState} from 'preact/hooks';

export default function extension() {
  render(<BalanceCard />, document.body);
}

const API = 'https://xkos7184oe.execute-api.us-east-2.amazonaws.com/prod/admin/customer/';
const POLL_MS = 4000;
// Mismo tamaño de QR en la página de agradecimiento, la cuenta del cliente y /pay/{id}.
const QR_SIZE = '236px';

function money(amount) {
  return new Intl.NumberFormat('es-MX', {style: 'currency', currency: 'MXN'}).format(Number(amount));
}

// Comisión típica de tarjeta en México: 3.6% + $3 MXN, más IVA (estimado).
function cardFee(amount) {
  return (Number(amount) * 0.036 + 3) * 1.16;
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
  const autoStarted = useRef(false);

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

  const deposit = charges?.find((c) => c.kind === 'DEPOSIT');
  const balance = charges ? [...charges].reverse().find((c) => c.kind === 'BALANCE') : undefined;
  const depositPaid = deposit?.status === 'PAID';
  const balancePaid = balance?.status === 'PAID';
  const open = balance && balance.status === 'PENDING' && balance.expiresAt > Date.now() / 1000;

  async function start() {
    setBusy(true);
    setError('');
    try {
      // El backend es idempotente: si ya hay un cobro del resto vigente, devuelve ese mismo.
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

  // Un solo paso: si el anticipo está pagado y aún no hay cobro del resto, el QR se genera al abrir el pedido.
  useEffect(() => {
    if (charges && depositPaid && !balance && !autoStarted.current) {
      autoStarted.current = true;
      start();
    }
  }, [charges, depositPaid, balance]);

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
  if (!depositPaid) return null; // solo pedidos con anticipo pagado

  if (balancePaid) {
    return (
      <s-section heading="¡Pago recibido!">
        <s-stack gap="base">
          <s-banner tone="success" heading={`Pagaste el resto (${money(balance.amount)}) con CoDi`}>
            <s-stack gap="small-200">
              <s-text>Tu pedido está pagado. Te avisaremos cuando enviemos tu pieza.</s-text>
              <s-text color="subdued">
                Pago directo de banco a banco: el taller recibe el 100%. Con tarjeta, tus pagos habrían costado ≈ {money(cardFee(deposit.amount) + cardFee(balance.amount))} en comisiones.
              </s-text>
            </s-stack>
          </s-banner>
          <Tracker depositPaid balancePaid />
        </s-stack>
      </s-section>
    );
  }

  const total = shopify.order.value?.totalPrice?.amount ?? shopify.cost?.totalAmount?.value?.amount;
  const rest = total != null ? Number(total) - Number(deposit.amount) : null;
  return (
    <s-section heading="Paga el resto con CoDi">
      <s-stack gap="base">
        <Tracker depositPaid balancePaid={false} />
        <s-text color="subdued">
          Anticipo pagado {money(deposit.amount)}{rest != null && rest > 0 ? ` · Restante ${money(rest)}` : ''}
        </s-text>
        {open ? (
          <CodiCard charge={balance} label="Resto a pagar" />
        ) : busy ? (
          <s-box background="subdued" borderRadius="large" padding="large">
            <s-stack gap="small-200" alignItems="center">
              <s-spinner accessibilityLabel="Generando tu código QR" />
              <s-text color="subdued">Generando tu código QR…</s-text>
            </s-stack>
          </s-box>
        ) : (
          <s-stack gap="small-200">
            <s-text>{balance ? 'Tu código anterior venció.' : 'Paga el resto desde la app de tu banco, sin tarjeta y sin comisiones.'}</s-text>
            <s-button variant="primary" inlineSize="fill" onClick={start}>Generar nuevo QR</s-button>
          </s-stack>
        )}
        {error && <s-banner tone="critical" heading={error} />}
      </s-stack>
    </s-section>
  );
}

// Tarjeta de pago CoDi: idéntica en la página de agradecimiento y en la cuenta del cliente.
function CodiCard({charge, label}) {
  const countdown = useCountdown(charge.expiresAt);
  return (
    <s-box background="subdued" borderRadius="large" padding="large">
      <s-stack gap="base" alignItems="center">
        <s-stack gap="none" alignItems="center">
          <s-text color="subdued">{label}</s-text>
          <s-heading>{money(charge.amount)}</s-heading>
        </s-stack>
        {charge.qrString && (
          <s-box background="base" borderRadius="base" padding="base" inlineSize={QR_SIZE}>
            <s-qr-code content={charge.qrString} size="fill" accessibilityLabel="Código QR de cobro CoDi" />
          </s-box>
        )}
        <s-text>Abre tu app bancaria → CoDi → escanea</s-text>
        <s-text color="subdued">Esperando tu pago · vence en {countdown}</s-text>
        <s-text color="subdued">Si tu celular tiene CoDi, también te llegó la solicitud a la app de tu banco: puedes aceptarla ahí.</s-text>
        {(charge.payUrl || charge.paymentLink) && (
          <s-link href={charge.payUrl || charge.paymentLink} target="_blank">Abrir página de pago</s-link>
        )}
      </s-stack>
    </s-box>
  );
}

// "Tu pieza": avance del pedido con anticipo, con barra de progreso.
function Tracker({depositPaid, balancePaid}) {
  const steps = [
    {label: 'Anticipo pagado', state: depositPaid ? 'done' : 'current'},
    {label: 'En el taller', state: balancePaid ? 'done' : depositPaid ? 'current' : 'todo'},
    {label: 'Resto pagado', state: balancePaid ? 'done' : 'todo'},
  ];
  const done = steps.filter((s) => s.state === 'done').length;
  return (
    <s-box border="base" borderRadius="large" padding="base">
      <s-stack gap="small-200">
        <s-grid gridTemplateColumns="1fr auto" alignItems="center">
          <s-text type="strong">Tu pieza</s-text>
          <s-text color="subdued">{balancePaid ? 'Lista para enviar' : 'En proceso'} · {done}/3</s-text>
        </s-grid>
        <s-progress value={Math.max(done, depositPaid ? 1.5 : 0.5)} max={3} accessibilityLabel={`Paso ${done} de 3`} />
        <s-grid gridTemplateColumns="1fr 1fr 1fr" gap="small-200">
          {steps.map((s) => (
            <s-stack key={s.label} direction="inline" gap="small-300" alignItems="center">
              <s-icon
                type={s.state === 'done' ? 'check-circle-filled' : s.state === 'current' ? 'clock' : 'circle'}
                tone={s.state === 'done' ? 'success' : s.state === 'current' ? 'info' : 'neutral'}
                size="small"
              />
              <s-text color={s.state === 'todo' ? 'subdued' : 'base'}>{s.label}</s-text>
            </s-stack>
          ))}
        </s-grid>
      </s-stack>
    </s-box>
  );
}
