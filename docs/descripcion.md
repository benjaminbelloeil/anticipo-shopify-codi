# Anticipo: aparta con CoDi, paga el resto cuando esté lista

Los talleres que trabajan a pedido (Talavera, alebrijes, textiles, muebles) piden un anticipo antes de empezar.
Hoy lo cobran por transferencia, lo confirman a mano en el banco y lo anotan en una libreta. Las pasarelas de
tarjeta cobran comisión y Shopify no maneja pagos parciales de forma nativa.

**Anticipo** es una app de Shopify que cobra con **CoDi** usando el **API de pey**, con anticipos y cobro del
resto. Lo probamos en una tienda real de artesanías mexicanas (anticipo-artesanias.myshopify.com).

## Cómo usa el API de pey

1. **Generación del Mensaje de Cobro.** Cuando el cliente termina un pedido con el método "CoDi", Shopify
   envía el webhook `orders/create` a nuestro backend. Calculamos el anticipo con las etiquetas del producto
   (`anticipo` = 50%, `anticipo-30pct`, `anticipo-500` = monto fijo) y creamos el cobro con pey:
   - `POST /codi/qr`: QR que se muestra en la página de agradecimiento y en la página pública `/pay/{id}`.
   - `POST /codi/pn`: notificación push a la app bancaria del cliente, si su celular tiene CoDi.
   Cada cobro lleva en `metadata` nuestro `chargeId`, la tienda y el pedido.
2. **Reacción al resultado.** pey envía `codi.qr.payment_received` / `codi.pn.payment_received`. Verificamos la
   firma (Standard Webhooks), descartamos duplicados y, según el tipo de cobro, marcamos el pedido como pagado o
   registramos el anticipo en Shopify. La página de agradecimiento se actualiza sola.
3. **Conciliación.** Una Lambda programada consulta `GET /transaction/api-key` para recuperar pagos cuyo
   webhook se perdió. También vence los cobros sin pagar: cancela el pedido y regresa el inventario.
4. **Cobro del resto.** El cliente lo paga desde su cuenta en la tienda (bloque "Paga el resto con CoDi" en el
   pedido), o el comercio pulsa "Cobrar resto por CoDi" en el admin. Se crea un segundo cobro (QR, push y link
   público para WhatsApp) y, al pagarse, el pedido queda liquidado.

Probado con dinero real: un pago desde HSBC por QR marcó el pedido como pagado en segundos.

## Por qué importa

- **Sin comisión de tarjeta:** el pago va de banco a banco y llega completo al taller.
- **Menos fricción para pedidos a la medida:** el cliente aparta con un monto chico y paga el resto cuando la
  pieza está lista, sin transferencias manuales.
- **Funciona en cualquier tienda Shopify:** se instala como app, con bloques en el checkout, la página de
  agradecimiento y el pedido del admin.

## Tecnología

AWS CDK (Python): 6 Lambdas en Python 3.12, API Gateway, DynamoDB y EventBridge. Shopify app con extensiones
(página de agradecimiento, cuenta del cliente y admin) y un tema a la medida. Código: https://github.com/benjaminbelloeil/anticipo-shopify-codi
