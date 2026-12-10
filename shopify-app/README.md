# App de Shopify

- `shopify.app.toml`: scopes, webhook `orders/create` y URLs. Reemplaza `REPLACE_WITH_API_URL` con la salida `ApiUrl` de `cdk deploy` (sin `https://` ni `/` final duplicados).
- `extensions/codi-thank-you`: bloque de la página de agradecimiento. Muestra el QR CoDi, el monto, el anticipo y el estado en vivo (consulta `GET /status` cada 3 s).

## Pasos

```bash
cd shopify-app
npm install
shopify app config link      # crea la app en tu organización y llena client_id
shopify app deploy           # sube la config y la extensión
```

Después, en el admin de la tienda: Configuración → Checkout → Personalizar → página de agradecimiento → agregar el bloque **Pago con CoDi** y pegar la URL de la API en su configuración.

La extensión necesita acceso a red: actívalo en el Dev Dashboard (Apps → Anticipo CoDi → configuración de la API → acceso a red en checkout UI extensions).
