#!/usr/bin/env bash
# Despliega el stack con los valores de .env (no se imprimen ni se guardan en el repo).
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then echo "Falta .env (copia .env.example)"; exit 1; fi
set -a; . ./.env; set +a
for v in PEY_API_KEY SHOPIFY_CLIENT_ID SHOPIFY_API_SECRET SHOPIFY_SHOP; do
  if [ -z "${!v:-}" ]; then echo "Falta $v en .env"; exit 1; fi
done
# En el primer deploy aún no existe el webhook de pey; se usa un valor temporal.
PEY_WEBHOOK_SECRET="${PEY_WEBHOOK_SECRET:-whsec_cGVuZGllbnRl}"
cd infra
cdk deploy --require-approval never \
  --parameters PeyApiKey="$PEY_API_KEY" \
  --parameters PeyWebhookSecret="$PEY_WEBHOOK_SECRET" \
  --parameters ShopifyClientId="$SHOPIFY_CLIENT_ID" \
  --parameters ShopifyApiSecret="$SHOPIFY_API_SECRET" \
  --parameters ShopifyShop="$SHOPIFY_SHOP"
