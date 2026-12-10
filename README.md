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
pip install -r requirements.txt
cd infra && cdk synth
cdk deploy
```

Variables y secretos (API key de pey, secreto de webhook, credenciales de Shopify) se pasan como parámetros de CDK o Secrets Manager. Nunca en el código.
