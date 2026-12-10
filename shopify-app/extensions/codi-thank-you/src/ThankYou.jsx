import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {useEffect, useState} from 'preact/hooks';

export default function extension() {
  render(<CodiPayment />, document.body);
}

const POLL_MS = 3000;

function money(amount) {
  return new Intl.NumberFormat('es-MX', {style: 'currency', currency: 'MXN'}).format(Number(amount));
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
  const left = Math.max(0, Math.floor(expiresAt - now / 1000));
  return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
}

function CodiPayment() {
  const apiUrl = shopify.settings.value.api_url;
  const orderId = shopify.orderConfirmation.value?.order?.id;
  const {charges, polls} = useCharges(apiUrl, orderId);

  if (!apiUrl || !orderId) return null;
  if (charges === null || (charges.length === 0 && polls < 20)) {
    // El webhook de Shopify puede tardar unos segundos en crear el cobro.
    return <s-banner tone="info" heading="Preparando tu cobro CoDi…" />;
  }
  if (charges.length === 0) {
    // Tras ~1 minuto sin cobro: la orden se pagó con otro método.
    return null;
  }

  const current = charges.find((c) => c.status === 'PENDING') || charges[charges.length - 1];
  const deposit = charges.find((c) => c.kind === 'DEPOSIT');
  const heading =
    current.status === 'PAID'
      ? '¡Pago recibido!'
      : current.status === 'PENDING'
        ? 'Falta un paso: paga con CoDi'
        : 'Estado de tu pago CoDi';
  return (
    <s-section heading={heading}>
      <s-stack gap="base">
        {deposit && <DepositSummary deposit={deposit} />}
        <ChargeView charge={current} />
      </s-stack>
    </s-section>
  );
}

function DepositSummary({deposit}) {
  const paid = deposit.status === 'PAID';
  return (
    <s-text>
      {paid
        ? `Anticipo pagado: ${money(deposit.amount)}. El resto se cobra antes del envío.`
        : `Anticipo a pagar hoy: ${money(deposit.amount)}. El resto se cobra antes del envío.`}
    </s-text>
  );
}

function ChargeView({charge}) {
  const countdown = useCountdown(charge.expiresAt);
  if (charge.status === 'PAID') {
    return (
      <s-banner tone="success" heading={`Pagaste ${money(charge.amount)} con CoDi`}>
        <s-text>Tu pedido ya está confirmado. Te avisaremos por correo cuando lo enviemos.</s-text>
      </s-banner>
    );
  }
  if (charge.status === 'EXPIRED') {
    return <s-banner tone="critical" heading="El cobro venció. Tu pedido fue cancelado." />;
  }
  if (charge.status === 'ON_HOLD') {
    return <s-banner tone="warning" heading="Recibimos un monto distinto. La tienda revisará tu pago." />;
  }
  return (
    <s-stack gap="base">
      <s-banner tone="warning" heading={`Tu pedido está apartado hasta que pagues ${money(charge.amount)}`}>
        <s-text>Tienes {countdown} min para pagar. Si no se recibe el pago, el pedido se cancela solo.</s-text>
      </s-banner>
      <s-text>
        1. Abre la app de tu banco y entra a CoDi. 2. Escanea este código. 3. Confirma el pago: esta página se
        actualiza sola. Si tu celular tiene CoDi activado, también te llegó la solicitud a tu app bancaria.
      </s-text>
      {charge.qrString && (
        <s-qr-code content={charge.qrString} accessibilityLabel="Código QR de cobro CoDi" />
      )}
      {charge.paymentLink && (
        <s-button href={charge.paymentLink} variant="secondary">
          Pagar con link
        </s-button>
      )}
      <s-text color="subdued">Esperando tu pago… · pago directo de banco a banco, sin comisión</s-text>
    </s-stack>
  );
}
