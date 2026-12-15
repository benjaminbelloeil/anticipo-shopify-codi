import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {useEffect, useState} from 'preact/hooks';

export default function extension() {
  render(<CodiPayment />, document.body);
}

const POLL_MS = 3000;
// Mismo tamaño de QR en la página de agradecimiento, la cuenta del cliente y /pay/{id}.
const QR_SIZE = '236px';

function money(amount) {
  return new Intl.NumberFormat('es-MX', {style: 'currency', currency: 'MXN'}).format(Number(amount));
}

// Comisión típica de tarjeta en México: 3.6% + $3 MXN, más IVA (estimado).
function cardFee(amount) {
  return (Number(amount) * 0.036 + 3) * 1.16;
}

function useCharges(apiUrl, orderId) {
  const [charges, setCharges] = useState(null);
  const [polls, setPolls] = useState(0);
  useEffect(() => {
    if (!apiUrl || !orderId) return undefined;
    let stop = false;
    let timer;
    async function poll() {
      try {
        const base = apiUrl.endsWith('/') ? apiUrl : `${apiUrl}/`;
        const res = await fetch(`${base}status?order=${encodeURIComponent(orderId)}`);
        if (res.ok) setCharges((await res.json()).charges);
        setPolls((n) => n + 1);
      } catch (err) {
        // Red intermitente: se reintenta en el siguiente ciclo.
      }
      if (!stop) timer = setTimeout(poll, POLL_MS);
    }
    poll();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [apiUrl, orderId]);
  return {charges, polls};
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

function CodiPayment() {
  const apiUrl = shopify.settings.value.api_url;
  const orderId = shopify.orderConfirmation.value?.order?.id;
  const {charges, polls} = useCharges(apiUrl, orderId);

  if (!apiUrl || !orderId) return null;
  if (charges === null || (charges.length === 0 && polls < 20)) {
    // El webhook de Shopify puede tardar unos segundos en crear el cobro.
    return (
      <s-section heading="Paso final: paga con CoDi">
        <s-banner tone="info" heading="Preparando tu cobro CoDi…">
          <s-text>Tu pedido todavía no está pagado. En unos segundos aparece aquí tu código QR.</s-text>
        </s-banner>
      </s-section>
    );
  }
  if (charges.length === 0) {
    // Tras ~1 minuto sin cobro: la orden se pagó con otro método.
    return null;
  }

  const current = charges.find((c) => c.status === 'PENDING') || charges[charges.length - 1];
  const deposit = charges.find((c) => c.kind === 'DEPOSIT');
  const isDeposit = current.kind === 'DEPOSIT';

  if (current.status === 'PAID') {
    return (
      <s-section heading="¡Pago recibido!">
        <s-stack gap="base">
          <PaidState charge={current} isDeposit={isDeposit} />
          {deposit && (
            <Tracker deposit={deposit} balance={[...charges].reverse().find((c) => c.kind === 'BALANCE')}
              total={shopify.cost?.totalAmount?.value?.amount} />
          )}
        </s-stack>
      </s-section>
    );
  }
  if (current.status === 'EXPIRED') {
    return (
      <s-section heading="Pago con CoDi">
        <s-banner tone="critical" heading="El cobro venció. Tu pedido fue cancelado." />
      </s-section>
    );
  }
  if (current.status === 'ON_HOLD') {
    return (
      <s-section heading="Pago con CoDi">
        <s-banner tone="warning" heading="Recibimos un monto distinto. La tienda revisará tu pago." />
      </s-section>
    );
  }
  return (
    <s-section heading={isDeposit ? 'Paso final: paga tu anticipo con CoDi' : 'Paso final: paga tu pedido con CoDi'}>
      <s-stack gap="base">
        <s-banner tone="warning" heading="Tu pedido aún no está pagado">
          <s-text>
            {isDeposit
              ? `Paga el anticipo para que el taller empiece tu pieza.${restText(current.amount)} Si no llega el pago, el pedido se cancela solo.`
              : 'Paga ahora para confirmarlo. Si no llega el pago, el pedido se cancela solo.'}
          </s-text>
        </s-banner>
        <CodiCard charge={current} label={isDeposit ? 'Anticipo a pagar hoy' : 'Total a pagar'} />
      </s-stack>
    </s-section>
  );
}

function restText(paidNow) {
  const total = Number(shopify.cost?.totalAmount?.value?.amount ?? 0);
  const rest = total - Number(paidNow);
  return rest > 0 ? ` El resto (${money(rest)}) se paga cuando esté lista.` : '';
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

function PaidState({charge, isDeposit}) {
  return (
    <s-banner tone="success" heading={`Pagaste ${money(charge.amount)} con CoDi`}>
      <s-stack gap="small-200">
        <s-text>
          {isDeposit
            ? 'Tu anticipo llegó al taller y ya empiezan tu pieza. Te avisaremos cuando esté lista para pagar el resto.'
            : 'Tu pedido está pagado. Te avisaremos por correo cuando lo enviemos.'}
        </s-text>
        <Savings amount={charge.amount} />
      </s-stack>
    </s-banner>
  );
}

function Savings({amount}) {
  return (
    <s-text color="subdued">
      Pago directo de banco a banco: el taller recibe el 100%. Con tarjeta, este pago habría costado ≈ {money(cardFee(amount))} en comisiones.
    </s-text>
  );
}

// "Tu pieza": línea de tiempo vertical del pedido con anticipo.
function Tracker({deposit, balance, total}) {
  const depositPaid = deposit?.status === 'PAID';
  const balancePaid = balance?.status === 'PAID';
  const rest = balance ? Number(balance.amount) : total != null && deposit ? Number(total) - Number(deposit.amount) : null;
  const steps = [
    {
      title: 'Anticipo pagado',
      detail: deposit ? `${money(deposit.amount)} con CoDi` : 'Aparta tu pieza con CoDi',
      state: depositPaid ? 'done' : 'current',
    },
    {
      title: 'En el taller',
      detail: balancePaid ? 'Tu pieza está terminada' : 'El artesano está haciendo tu pieza',
      state: balancePaid ? 'done' : depositPaid ? 'current' : 'todo',
    },
    {
      title: 'Resto pagado',
      detail: balancePaid
        ? `${money(balance.amount)} con CoDi`
        : `${rest != null && rest > 0 ? `${money(rest)} · ` : ''}Te avisaremos cuando esté lista`,
      state: balancePaid ? 'done' : 'todo',
    },
  ];
  return (
    <s-box border="base" borderRadius="large" padding="large">
      <s-stack gap="base">
        <s-heading>Tu pieza</s-heading>
        <s-stack gap="none">
          {steps.map((s, i) => (
            <s-grid key={s.title} gridTemplateColumns="24px 1fr" columnGap="base">
              <s-stack gap="none" alignItems="center">
                <s-icon
                  type={s.state === 'done' ? 'check-circle-filled' : s.state === 'current' ? 'clock' : 'circle'}
                  tone={s.state === 'done' ? 'success' : s.state === 'current' ? 'info' : 'neutral'}
                  size="base"
                />
                {i < steps.length - 1 && <s-box inlineSize="2px" blockSize="34px" border="base" borderRadius="max" />}
              </s-stack>
              <s-stack gap="none" paddingBlockEnd={i < steps.length - 1 ? 'base' : ''}>
                <s-stack direction="inline" gap="small-200" alignItems="center">
                  <s-text type="strong" color={s.state === 'todo' ? 'subdued' : 'base'}>{s.title}</s-text>
                  {s.state === 'current' && <s-badge>Ahora</s-badge>}
                </s-stack>
                <s-text color="subdued">{s.detail}</s-text>
              </s-stack>
            </s-grid>
          ))}
        </s-stack>
      </s-stack>
    </s-box>
  );
}
