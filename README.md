# Anticipo: cobros CoDi para tiendas Shopify

App para Shopify que permite cobrar con CoDi® (sin comisión por tarjeta) usando el API de pey, con soporte para **anticipos** (pagos parciales) y órdenes que se limpian solas cuando un cobro expira.

Proyecto para el bounty de Shopify de Hackatón México 2026. Independiente de cualquier otra entrega.

## Cómo funciona

1. El cliente elige **CoDi (sin comisión)** en el checkout de Shopify.
2. El webhook `orders/create` llega a API Gateway → Lambda `create_charge`, que crea el cobro con el API de pey (QR en computadora, push al banco en celular, link de pago como respaldo).
3. La extensión de la página de agradecimiento muestra el cobro y su estado en vivo.
4. pey envía su webhook → Lambda `pey_webhook` lo verifica (Standard Webhooks), elimina duplicados y marca la orden como pagada en Shopify.
5. Lambda `sweeper` (EventBridge) consulta a pey si un webhook se pierde, y cancela y reabastece órdenes con cobros vencidos.
6. **Anticipos:** productos etiquetados cobran un porcentaje al ordenar (`orderCreateManualPayment`) y el resto con un segundo cobro CoDi.

## Stack

- AWS CDK (Python) para toda la infraestructura
- AWS Lambda (Python 3.12) + API Gateway
- Amazon DynamoDB
- Shopify app (Shopify CLI) con checkout UI extension

## Estructura

```
infra/            App de CDK (app.py, stacks/)
backend/lambdas/  Una carpeta por Lambda
backend/shared/   Clientes de pey y Shopify, utilidades
backend/tests/    Pruebas unitarias
shopify-app/      Configuración de la app y extensiones de Shopify
docs/             Arquitectura, instrucciones de prueba, declaración de componentes
scripts/          Utilidades de build y despliegue
```

## Desarrollo

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest          # pruebas, sin AWS ni red
cd infra && cdk synth
```

## Despliegue

```bash
cd infra
cdk deploy \
  --parameters PeyApiKey=... \
  --parameters PeyWebhookSecret=whsec_... \
  --parameters ShopifyApiSecret=... \
  --parameters ShopifyClientId=... \
  --parameters ShopifyShop=mi-tienda.myshopify.com
```

El token de Admin API se obtiene solo con el *client credentials grant* (la app y la tienda deben estar en la misma organización) y se renueva cada 24 h. Los secretos son parámetros `NoEcho` de CloudFormation; nunca van en el código. La salida `ApiUrl` da las rutas:

| Ruta | Uso |
| --- | --- |
| `POST /shopify/orders-create` | Webhook `orders/create` de Shopify |
| `POST /pey/webhook` | Webhook de pey (configúralo en portal.pey.mx/developers) |
| `GET /status?order=<id>` | Estado del cobro para la página de agradecimiento |

## Anticipos por etiqueta de producto

| Etiqueta | Anticipo al ordenar |
| --- | --- |
| `anticipo` | Porcentaje por defecto de la tienda (`DEPOSIT_PERCENT`, 50) |
| `anticipo-30pct` | 30% del total |
| `anticipo-500` | $500 MXN fijos por pieza; el resto se cobra cuando se conoce el precio final |

Si el anticipo cubre todo el total, se cobra el total.

## Notas

- **Anticipos:** registrar un pago parcial con `orderCreateManualPayment` y `amount` requiere Shopify Plus. En otras tiendas la orden recibe la etiqueta `anticipo-pagado` y el anticipo queda registrado en DynamoDB.
- pey no envía eventos de vencimiento, así que la Lambda `sweeper` vence los cobros por su cuenta y consulta `GET /transaction/api-key` para recuperar pagos cuyo webhook se perdió. Cada cobro lleva `chargeId` en `metadata` para relacionarlo.


## Cobrar el resto de un anticipo

En la página del pedido (admin de Shopify) aparece el bloque **Cobros CoDi**. Cuando el anticipo está pagado,
el botón **Cobrar resto por CoDi** crea el cobro del saldo: se envía la solicitud al celular del cliente (si tiene
CoDi) y se genera un link de pago público (`/pay/{id}`) con el QR para compartir por WhatsApp o correo.
Al pagarse, la orden queda como pagada.

| Ruta | Uso |
|---|---|
| `GET /admin/app` | Inicio de la app dentro del admin (cobros recientes, ahorro en comisiones) |
| `GET /admin/charges`, `GET /admin/order?id=`, `POST /admin/balance` | API del comercio, con session token de Shopify |
| `GET /pay/{id}` | Página pública de pago con QR (`?format=json` para su estado) |

## Productos de demo

`docs/demo-products.csv` se importa en Productos → Importar. Incluye piezas hechas a pedido con distintas
etiquetas de anticipo y un producto de demo de $0.02 para probar con dinero real.
