# Anticipo: aparta con CoDi, paga el resto cuando esté lista

## El problema

Las tiendas que trabajan a pedido (artesanías, muebles, ropa a la medida, pasteles, joyería) piden un anticipo
antes de empezar. Hoy lo cobran por transferencia: el cliente manda una captura, el negocio la revisa en su banco
y la anota a mano. Cobrar con tarjeta cuesta alrededor de 3.6% + $3 MXN + IVA por pago, y Shopify no maneja
pagos parciales de forma nativa: o se cobra todo al comprar o se cobra fuera de la tienda.

## La solución

**Anticipo** es una app de Shopify que cobra con **CoDi** usando el **API de pey**: el cliente aparta su pieza con
un anticipo y paga el resto cuando está lista, desde la app de su banco, sin tarjeta y sin comisión. El dinero
va de banco a banco y el pedido se actualiza solo en Shopify.

## Qué la hace distinta

- **Anticipo + resto con CoDi.** Una etiqueta en el producto define el anticipo: `anticipo` (50%),
  `anticipo-30pct` o `anticipo-500` (monto fijo). Sin etiqueta, se cobra el total.
- **El resto, sin clics.** El cliente abre su pedido en su cuenta y el QR del resto ya está ahí. La tienda
  también puede cobrarlo desde el admin, con un link público para mandar por WhatsApp.
- **"Tu pieza".** El cliente ve el avance de su pedido: anticipo pagado, en el taller, resto pagado.
- **Ahorro visible.** Al pagar, el cliente ve que el taller recibe el 100% y cuánto habría costado la
  comisión con tarjeta. En la app, la tienda ve sus cobros y la comisión de tarjeta que se ahorró.

## Cómo usa el API de pey

1. **Mensaje de Cobro.** Al crearse un pedido con CoDi, el webhook `orders/create` llega a AWS y creamos el
   cobro con `POST /codi/qr` (QR en pantalla) y `POST /codi/pn` (notificación a la app bancaria del cliente).
2. **Reacción al resultado.** pey manda `codi.qr.payment_received` / `codi.pn.payment_received`. Verificamos la
   firma (Standard Webhooks), descartamos duplicados y registramos el pago en Shopify: anticipo (Parcialmente
   pagado) o pago completo (Pagado). La página del cliente cambia sola a "¡Pago recibido!".
3. **Conciliación.** Una Lambda programada consulta `GET /transaction/api-key` para recuperar pagos cuyo webhook
   se perdió, reintenta el registro en Shopify y vence los cobros sin pagar: cancela el pedido y regresa el
   inventario.

Probado con dinero real: pagos desde HSBC por QR registraron el anticipo y el resto en Shopify en segundos.

## Tecnología

AWS CDK (Python): 7 Lambdas en Python 3.12, API Gateway, DynamoDB y EventBridge. App de Shopify con
extensiones en la página de agradecimiento, la cuenta del cliente y el pedido del admin, más un tema a la
medida. Incluye los webhooks obligatorios de privacidad de Shopify y 69 pruebas unitarias.

## Para cualquier tienda en 5 minutos

Instalar la app, activar el método de pago manual "CoDi" y poner la etiqueta `anticipo` a los productos hechos
a pedido. No hay que programar nada.

Código: https://github.com/benjaminbelloeil/anticipo-shopify-codi
