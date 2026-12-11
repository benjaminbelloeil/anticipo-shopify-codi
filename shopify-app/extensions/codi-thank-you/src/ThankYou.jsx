import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {useEffect, useState} from 'preact/hooks';

export default function extension() {
  render(<CodiPayment />, document.body);
}

const POLL_MS = 3000;

const BRAND_IMAGE = 'https://cdn.shopify.com/s/files/1/1023/3649/5891/t/1/assets/anticipo-cut-alebrije-miniatura-demo.webp';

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
      <s-grid gridTemplateColumns="1fr auto" gap="base" alignItems="center">
        <s-stack gap="small-200">
          <s-text color="subdued">Pagas hoy con CoDi</s-text>
          <s-heading>{money(charge.amount)}</s-heading>
          <s-text>Tienes {countdown} min para pagar. Si no llega el pago, el pedido se cancela solo.</s-text>
        </s-stack>
        <s-box inlineSize="96px">
          <s-image src={BRAND_IMAGE} alt="" aspectRatio="1" objectFit="contain" />
        </s-box>
      </s-grid>
      {charge.qrString && (
        <s-box border="base" borderRadius="large" padding="large-200">
          <s-stack gap="base" alignItems="center">
            <s-qr-code content={charge.qrString} size="fill" accessibilityLabel="Código QR de cobro CoDi" />
            <s-text color="subdued">Escanéalo desde la app de tu banco</s-text>
          </s-stack>
        </s-box>
      )}
      <s-ordered-list>
        <s-list-item>Abre la app de tu banco y entra a CoDi.</s-list-item>
        <s-list-item>Escanea el código y confirma el pago.</s-list-item>
        <s-list-item>Esta página se actualiza sola cuando llegue tu pago.</s-list-item>
      </s-ordered-list>
      {charge.paymentLink && (
        <s-button href={charge.paymentLink} variant="secondary">
          Pagar con link
        </s-button>
      )}
      <s-text color="subdued">Si tu celular tiene CoDi activado, también te llegó la solicitud a tu app bancaria. Pago directo de banco a banco, sin comisión.</s-text>
    </s-stack>
  );
}
