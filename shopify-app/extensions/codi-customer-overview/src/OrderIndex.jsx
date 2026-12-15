import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {money, orderUrl, summary, useCodiOrders} from './data.js';

export default function extension() {
  render(<PiecesInProgress />, document.body);
}

// "Tus piezas en proceso": pedidos con anticipo pagado y resto pendiente, arriba de la lista de pedidos.
function PiecesInProgress() {
  const orders = useCodiOrders();
  if (!orders) return null;
  const open = orders.map((o) => ({o, s: summary(o)})).filter(({s}) => s.inProgress);
  if (open.length === 0) return null;
  return (
    <s-section heading="Tus piezas en proceso">
      <s-stack gap="base">
        <s-text color="subdued">Apartaste con CoDi. Paga el resto cuando tu pieza esté lista, sin tarjeta y sin comisiones.</s-text>
        {open.map(({o, s}) => {
          const rest = Math.max(0, s.total - s.paidTotal);
          return (
            <s-box key={o.id} border="base" borderRadius="large" padding="base">
              <s-grid gridTemplateColumns="1fr auto" gap="base" alignItems="center">
                <s-stack gap="small-200">
                  <s-stack direction="inline" gap="small-200" alignItems="center">
                    <s-text type="strong">Pedido {o.name}</s-text>
                    <s-badge>En el taller</s-badge>
                  </s-stack>
                  <s-stack direction="inline" gap="small-300" alignItems="center">
                    <s-icon type="check-circle-filled" tone="success" size="small" />
                    <s-text color="subdued">Anticipo {money(s.deposit.amount)} pagado</s-text>
                    <s-text color="subdued">·</s-text>
                    <s-icon type="clock" tone="info" size="small" />
                    <s-text color="subdued">Resto {money(rest)}</s-text>
                  </s-stack>
                </s-stack>
                <s-button variant="primary" href={orderUrl(o.id)}>Pagar el resto</s-button>
              </s-grid>
            </s-box>
          );
        })}
      </s-stack>
    </s-section>
  );
}
