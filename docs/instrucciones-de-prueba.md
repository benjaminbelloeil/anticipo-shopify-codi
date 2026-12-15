# Instrucciones de prueba

Tiempo estimado: 10 minutos. Necesitas una app bancaria con CoDi (cualquier banco mexicano) para pagar con
dinero real. Los productos de prueba cuestan $0.01 y $0.02 MXN.

## 1. Entrar a la tienda

1. Abre https://anticipo-artesanias.myshopify.com
2. Contraseña de la tienda: la que se indica en la entrega del Portal (es una tienda de desarrollo de Shopify;
   todas piden contraseña).

## 2. Pago completo con CoDi (≈3 min)

1. Ve a **Piezas** y baja a **Productos de prueba**. Abre **Tortuga miniatura (demo de pago completo)**, $0.01.
2. Pulsa **Apartar con CoDi**, luego **Pagar con CoDi** en el carrito.
3. En el checkout llena correo, nombre, dirección y un teléfono de 10 dígitos. Elige **CoDi** y finaliza.
4. En la página de agradecimiento aparece "Falta un paso: paga con CoDi", con el monto, el QR y la cuenta
   regresiva. Si tu teléfono está registrado en CoDi, también te llega la solicitud a tu app bancaria.
5. Escanea el QR desde tu banco y confirma.
6. En segundos la página cambia a **"¡Pago recibido!"**. El pedido queda **Pagado** en Shopify.

## 3. Anticipo y cobro del resto (≈5 min)

1. Abre **Colibrí miniatura (demo de anticipo)**, $0.02 con 50% de anticipo. La página muestra "Hoy, con CoDi
   $0.01 · Antes del envío $0.01".
2. Cómpralo igual que en el paso 2 y paga el anticipo de $0.01 con el QR.
3. La página de agradecimiento confirma el anticipo. En el admin, el pedido muestra el anticipo registrado y el
   saldo pendiente.
4. **El cliente paga el resto:** en la tienda, entra a tu cuenta (icono de persona → **Pedidos**) con el mismo
   correo del pedido y abre el pedido. En el bloque **Paga el resto con CoDi** pulsa **Pagar el resto con CoDi**,
   escanea el QR y paga $0.01. El bloque cambia a "¡Pago recibido!" y el pedido queda **Pagado**.
5. **O el comercio lo cobra** (requiere acceso de staff): en el admin abre el pedido, en el bloque **Cobros CoDi**
   pulsa **Cobrar resto por CoDi**. Se genera un link público (`/pay/{id}`) con el QR del saldo para mandarlo
   por WhatsApp.

## 4. Vencimiento (opcional)

Haz un pedido con CoDi y no lo pagues. Cuando el cobro vence (30 min), el sistema cancela el pedido, regresa el
inventario y avisa al cliente por correo.

## 5. Revisar el código y la infraestructura

- Repositorio: https://github.com/benjaminbelloeil/anticipo-shopify-codi
- `infra/`: stack de AWS CDK (Python) con Lambda, API Gateway, DynamoDB y EventBridge.
- `backend/lambdas/`: `create_charge` (webhook de Shopify → cobro en pey), `pey_webhook` (resultado),
  `sweeper` (conciliación y vencimientos), `status`, `pay` y `admin`.
- `backend/tests/`: 69 pruebas unitarias. Corre `python -m pytest` (no necesitan AWS ni red).
- `shopify-app/`: app de Shopify con las extensiones de agradecimiento, cuenta del cliente y admin.

## Notas

- Los cobros son reales (montos de centavos): se pagan con dinero de tu banco.
- Si la notificación push no llega, es porque el teléfono no está registrado en CoDi con su banco; el QR
  funciona siempre.
