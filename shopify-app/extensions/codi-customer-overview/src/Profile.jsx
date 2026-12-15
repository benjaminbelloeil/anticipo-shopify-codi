import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {money, summary, useCodiOrders} from './data.js';

export default function extension() {
  render(<CodiProfile />, document.body);
}

// "Tus pagos con CoDi": resumen en el perfil del cliente.
function CodiProfile() {
  const orders = useCodiOrders();
  if (!orders || orders.length === 0) return null;
  const all = orders.map(summary);
  const paid = all.reduce((s, x) => s + x.paidTotal, 0);
  const saved = all.reduce((s, x) => s + x.saved, 0);
  const inProgress = all.filter((x) => x.inProgress).length;
  return (
    <s-section heading="Tus pagos con CoDi">
      <s-stack gap="base">
        <s-grid gridTemplateColumns="1fr 1fr 1fr" gap="base">
          <Stat label="Pagado con CoDi" value={money(paid)} />
          <Stat label="Comisiones de tarjeta evitadas" value={`≈ ${money(saved)}`} />
          <Stat label="Piezas en el taller" value={String(inProgress)} />
        </s-grid>
        <s-box background="subdued" borderRadius="large" padding="base">
          <s-stack gap="small-200">
            <s-text type="strong">Cómo funciona CoDi</s-text>
            <s-text color="subdued">
              Pagas desde la app de tu banco escaneando un QR o aceptando la solicitud que te llega. El dinero va de
              banco a banco, sin tarjeta, y el taller recibe el 100%. CoDi es el sistema de cobros del Banco de México.
            </s-text>
          </s-stack>
        </s-box>
      </s-stack>
    </s-section>
  );
}

function Stat({label, value}) {
  return (
    <s-box border="base" borderRadius="large" padding="base">
      <s-stack gap="small-100">
        <s-text color="subdued">{label}</s-text>
        <s-heading>{value}</s-heading>
      </s-stack>
    </s-box>
  );
}
