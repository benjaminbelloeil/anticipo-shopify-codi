# Anticipo: cobros CoDi para tiendas Shopify

Anticipo es una app de Shopify que cobra con CoDi® usando la API de pey, sin tarjeta y sin comisiones. Su función principal son los **anticipos**: el cliente aparta una pieza hecha a pedido pagando una parte hoy desde la app de su banco, y paga el resto antes del envío.

Proyecto para el bounty de Shopify de Hackatón México 2026.

- **Demo en vivo:** https://anticipo-artesanias.myshopify.com (la contraseña de la tienda va en la entrega del portal)
- **Backend en producción:** AWS us-east-2, `https://xkos7184oe.execute-api.us-east-2.amazonaws.com/prod/`
- **Productos de prueba con dinero real:** Tortuga miniatura, $0.01 de pago completo; Colibrí miniatura, $0.02 con 50% de anticipo

![Home de la tienda](docs/screenshots/hero-desktop.jpg)

## Qué hace

| Función | Detalle |
|---|---|
| Pago con CoDi en el checkout | Método de pago "CoDi". Al finalizar, el cliente ve el QR en la página de agradecimiento y recibe un push en su celular si tiene CoDi |
| Anticipos por producto | Una etiqueta en el producto define cuánto se cobra hoy: porcentaje o monto fijo |
| Cobro del resto | El cliente lo paga desde su cuenta (bloque **Paga el resto con CoDi** en el pedido), o la tienda pulsa **Cobrar resto por CoDi** en el admin: genera un QR, un push y un link de pago público |
| Registro del pago en Shopify | `orderCreateManualPayment` por el monto exacto: el pedido queda Parcialmente pagado o Pagado |
| Expiración automática | Si el cobro vence sin pago, el pedido se cancela y el inventario regresa. pey no envía evento de vencimiento, así que lo hace el `sweeper` |
| Recuperación de webhooks | El `sweeper` consulta a pey las transacciones por si un webhook se pierde |
| App en el admin | Inicio con cobros recientes y comisiones ahorradas, y bloque de cobros en cada pedido |
| Tienda y checkout con marca | Tema propio, página de pago `/pay/{id}` y checkout con logo, colores y tipografía de la tienda |

## Arquitectura

```mermaid
flowchart LR
  C[Cliente] -->|compra con CoDi| S[Checkout de Shopify]
  S -->|webhook orders/create| G[API Gateway]
  G --> L1[Lambda create_charge]
  L1 -->|POST /codi/qr y /codi/pn| P[API de pey]
  L1 --> D[(DynamoDB)]
  C -->|escanea el QR| B[App bancaria] --> P
  P -->|webhook firmado| L2[Lambda pey_webhook]
  L2 --> D
  L2 -->|orderCreateManualPayment| SA[Shopify Admin API]
  E[EventBridge cada minuto] --> L3[Lambda sweeper]
  L3 -->|vence, cancela y reabastece| SA
  T[Página de agradecimiento] -->|GET /status| L4[Lambda status]
  A[Admin: Cobrar resto] -->|POST /admin/balance| L5[Lambda admin] --> P
  CU[Cuenta del cliente: Paga el resto] -->|POST /admin/customer/balance| L5
```

1. El cliente elige **CoDi** en el checkout de Shopify y finaliza el pedido.
2. El webhook `orders/create` llega a API Gateway → Lambda `create_charge`. Esta calcula el monto (total o anticipo) y crea el cobro con pey (`/codi/qr` y `/codi/pn`), con `chargeId` en la metadata.
3. La extensión de la página de agradecimiento muestra el QR, el monto y la cuenta regresiva, y consulta `GET /status`.
4. pey envía su webhook → Lambda `pey_webhook` verifica la firma (Standard Webhooks), elimina duplicados y registra el pago en Shopify.
5. Lambda `sweeper` (EventBridge, cada minuto) recupera pagos cuyo webhook se perdió y cancela los pedidos con cobros vencidos.
6. Para cobrar el resto, el cliente usa el bloque de su pedido en su cuenta (o la tienda, el bloque del pedido en el admin). Se crea un segundo cobro y, al pagarse, el pedido queda Pagado.

## Anticipos por etiqueta de producto

| Etiqueta | Se cobra al ordenar | Ejemplo en la demo |
|---|---|---|
| `anticipo` | Porcentaje por defecto (`DEPOSIT_PERCENT`, 50%) | Plato de Talavera, $1,800 → $900 hoy |
| `anticipo-30pct` | 30% del total | Juego de tazas, $2,400 → $720 hoy |
| `anticipo-1000` (cualquier monto) | Monto fijo en MXN | Alebrije jaguar, $3,500 → $1,000 hoy |
| sin etiqueta | Total | Rebozo, $1,500 |

Si el anticipo cubre todo el total, se cobra el total.

## Stack

- **AWS CDK (Python):** toda la infraestructura en `infra/`.
- **AWS Lambda (Python 3.12, ARM64) + API Gateway REST.**
- **Amazon DynamoDB:** cobros con TTL de 90 días después del vencimiento.
- **Shopify:** app con Shopify CLI, extensiones en la página de agradecimiento (checkout UI), la cuenta del cliente y el pedido del admin, webhooks de privacidad, branding de checkout y tema basado en Horizon.

## Rutas

| Ruta | Uso |
|---|---|
| `POST /shopify/orders-create` | Webhook `orders/create` de Shopify (HMAC verificado) |
| `POST /shopify/compliance` | Webhooks obligatorios de privacidad: `customers/data_request`, `customers/redact`, `shop/redact` (HMAC verificado) |
| `POST /pey/webhook` | Webhook de pey (firma Standard Webhooks) |
| `GET /status?order=<id>` | Estado del cobro para la página de agradecimiento |
| `GET /pay/{id}` | Página pública de pago con QR (`?format=json` para su estado) |
| `GET /admin/app` | Inicio de la app dentro del admin |
| `GET /admin/charges`, `GET /admin/order?id=`, `POST /admin/balance` | API del comercio, con session token de Shopify |
| `GET /admin/customer/order?id=`, `POST /admin/customer/balance` | API del cliente (cuenta de cliente), con session token |

## Estructura

```
infra/            App de CDK (app.py, stacks/)
backend/lambdas/  Una carpeta por Lambda: create_charge, pey_webhook, status, sweeper, admin, pay
backend/shared/   Clientes de pey y Shopify, servicio de cobros, plantillas HTML
backend/tests/    Pruebas unitarias (sin AWS ni red)
shopify-app/      Configuración de la app y extensiones (codi-thank-you, codi-order-admin)
shopify-theme/    Secciones, snippets, estilos e imágenes propios sobre el tema Horizon
scripts/          deploy.sh, sync_products.py, checkout_branding.py
docs/             Productos de demo, declaración de componentes, créditos de imágenes, capturas
```

## Desarrollo y pruebas

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest          # 69 pruebas, sin AWS ni red
cd infra && cdk synth
```

## Instalar en tu tienda en 5 minutos

1. Instala la app Anticipo CoDi en tu tienda y acepta los permisos.
2. En **Configuración → Pagos → Métodos de pago manuales**, crea el método **CoDi**.
3. Pon la etiqueta `anticipo` (50%), `anticipo-30pct` o `anticipo-500` a los productos hechos a pedido. Los que no la tengan se cobran completos con CoDi.
4. Listo: el QR aparece en la página de agradecimiento y el resto se paga desde la cuenta del cliente. No hay que programar nada.

## Privacidad

Anticipo no guarda datos personales del cliente: por cada cobro guarda el id y el nombre del pedido, los montos, el estado y el QR de pey. El teléfono solo se usa para la notificación push y no se guarda. Los webhooks obligatorios de Shopify (`customers/data_request`, `customers/redact`, `shop/redact`) responden con firma HMAC verificada y borran los cobros cuando se pide.

## Despliegue

1. Copia `.env.example` a `.env` y llena las llaves de pey y de la app de Shopify. `.env` nunca se sube al repo.
2. Backend: `AWS_REGION=us-east-2 ./scripts/deploy.sh`. Crea el entorno, hace `cdk bootstrap` y despliega. Los secretos se pasan como parámetros `NoEcho` de CloudFormation.
3. App de Shopify: `cd shopify-app && shopify app deploy`. Después acepta los permisos en Admin → Apps.
4. Productos de demo: `python scripts/sync_products.py` sube `docs/demo-products.csv` con imágenes y los publica. También se puede importar el CSV en Productos → Importar.
5. Branding del checkout (Shopify Plus): `python scripts/checkout_branding.py`.
6. En pey, configura el webhook apuntando a `<ApiUrl>pey/webhook`.

El token de Admin API se obtiene con el *client credentials grant*: la app y la tienda deben estar en la misma organización. Se renueva cada 24 h.

## Notas

- Registrar un pago parcial con `orderCreateManualPayment` y `amount` requiere Shopify Plus. En otras tiendas el pedido recibe la etiqueta `anticipo-pagado` y el anticipo queda registrado en DynamoDB.
- El push de CoDi solo llega si el teléfono del cliente está registrado en CoDi en Banxico. Si no, el QR funciona igual y el error no detiene el cobro.
- Los pagos con método manual muestran la página de agradecimiento antes del pago. Por eso esa página dice "Falta un paso: paga con CoDi" con cuenta regresiva.

## Lado del taller (admin de Shopify)

En cada pedido, el bloque **Cobros CoDi** muestra el estado, lo pagado y lo pendiente, el ahorro contra la comisión de tarjeta y, cuando la pieza está lista, el cobro del resto con un botón para mandarlo por WhatsApp.

| Resto pendiente: enviar por WhatsApp | Pedido pagado completo |
|---|---|
| ![Bloque Cobros CoDi con WhatsApp](docs/screenshots/ux-admin-resto.png) | ![Bloque Cobros CoDi pagado](docs/screenshots/ux-admin-pagado.png) |

## Capturas

| Carrito con anticipo | Página de pago CoDi |
|---|---|
| ![Carrito](docs/screenshots/cart-desktop.jpg) | ![Página de pago](docs/screenshots/pay-page.jpg) |

## Documentos de la entrega

- [Descripción](docs/descripcion.md)
- [Instrucciones de prueba](docs/instrucciones-de-prueba.md)
- [Guion del video](docs/guion-video.md)

## Componentes de terceros y licencia

Ver [docs/component-declaration.md](docs/component-declaration.md) y [docs/image-credits.md](docs/image-credits.md). Código bajo licencia MIT.
