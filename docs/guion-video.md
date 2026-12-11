# Guion del video (máximo 3:00)

Requisito (reglas 10.1): mostrar un cobro CoDi completo, desde que se genera el Mensaje de Cobro hasta que el
proyecto reacciona al resultado. Graba en 1080p, con el navegador a pantalla completa y el celular visible
(o la grabación de su pantalla). Habla en español, con frases cortas.

**Antes de grabar**
- Producto: "Colibrí miniatura (demo de anticipo)" ($0.02, anticipo 50%). Sirve para mostrar anticipo y resto.
- Carrito vacío, admin abierto en otra pestaña y app del banco con CoDi lista.

| Tiempo | Pantalla | Qué decir |
|---|---|---|
| 0:00–0:15 | Portada de la tienda | "Los artesanos trabajan a pedido y piden anticipo. Hoy lo cobran por transferencia y lo anotan a mano. Anticipo lo resuelve con CoDi, dentro de Shopify." |
| 0:15–0:35 | Producto → bloque de anticipo → Apartar → carrito | "Cada pieza dice cuánto apartas hoy y cuánto pagas antes del envío. El anticipo se configura con una etiqueta: porcentaje o monto fijo." |
| 0:35–0:55 | Checkout con marca → CoDi → Finalizar | "Pago con CoDi: sin tarjeta y sin comisiones." |
| 0:55–1:20 | Agradecimiento: monto, QR, cuenta regresiva | "Shopify avisa a nuestro backend en AWS, que crea el cobro con el API de pey: un QR y una notificación al banco." |
| 1:20–1:45 | Celular: app del banco → escanear → confirmar | Pagar el anticipo en vivo. |
| 1:45–2:00 | La página cambia sola a "¡Pago recibido!"; admin: pedido con anticipo | "pey manda un webhook firmado, lo verificamos y registramos el pago en Shopify al instante." |
| 2:00–2:30 | Admin → pedido → Cobros CoDi → "Cobrar resto por CoDi" → página /pay con QR → pagar → pedido pagado | "Cuando la pieza está lista, el comercio cobra el resto con un clic: link y QR para mandar por WhatsApp." |
| 2:30–2:50 | Consola o diagrama: CDK, Lambda Python, API Gateway, DynamoDB | "Todo se despliega con AWS CDK. Si un webhook se pierde, un proceso programado consulta a pey; si un cobro vence, cancela el pedido y regresa el inventario." |
| 2:50–3:00 | Portada | "Anticipo: aparta con CoDi y paga el resto cuando esté lista." |

**Consejos**
- Corta las esperas con un salto de edición, sin ocultar el cambio de estado.
- Muestra el monto real en la app del banco: prueba que el cobro es real, no simulado (regla 6.2).
- Sube el video a YouTube como "No listado" y revisa que se vea sin iniciar sesión.
