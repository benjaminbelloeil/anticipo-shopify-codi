# Declaración de componentes previos y de terceros (§10.1.5)

**Componentes propios previos: ninguno.** Todo el código propio de Anticipo (backend en `backend/`, infraestructura en `infra/`,
extensiones en `shopify-app/`, secciones y estilos del tema en `shopify-theme/`, y los scripts en `scripts/`) se escribió durante
Hackatón México 2026, a partir del 10 de diciembre de 2026. El historial de git de este repositorio lo muestra.

## Componentes de terceros

| Componente | Uso en el proyecto | Licencia o fuente |
|---|---|---|
| API de pey (CoDi) | Cobros CoDi por QR y push, webhooks de resultado, consulta de transacciones | pey |
| Shopify Admin API (GraphQL), Shopify CLI, App Bridge, `@shopify/ui-extensions` | App, webhooks, pagos manuales, productos, branding de checkout, extensiones de agradecimiento y de pedido | Shopify |
| Tema Horizon de Shopify | Base del tema. Encima van las secciones, snippets y estilos propios `aa-*` y `anticipo.css` | Tema gratuito de Shopify |
| AWS CDK (`aws-cdk-lib`, `constructs`), Lambda, API Gateway, DynamoDB, EventBridge, `boto3` (incluido en el runtime de Lambda) | Infraestructura y backend | Apache 2.0 / AWS |
| Preact y `@preact/signals` | Componentes de las extensiones de Shopify | MIT |
| `qrcode-generator` 1.4.4 (cargado de jsDelivr) | Dibuja el QR en la página pública de pago | MIT |
| Fuentes Inter e Inter Tight (Google Fonts) | Tipografía de la tienda, la página de pago y el checkout | SIL Open Font License 1.1 |
| Especificación Standard Webhooks | Verificación de firma de los webhooks de pey | Apache 2.0 (especificación) |
| Fotos de Wikimedia Commons | Imágenes de secciones del home | CC BY-SA; autores en `docs/image-credits.md` |
| Fotos de producto (8 piezas: `anticipo-p-*.jpg` y recortes `anticipo-cut-*.webp`) | Fichas, carrito, checkout y hero | **Generadas con IA** por el autor [herramienta por confirmar]; no son fotos de piezas reales |
| Claude Code (Anthropic) | Asistencia de programación, diseño y documentación | Herramienta de IA |

Dependencias de desarrollo (`pytest`, MIT) y herramientas (`git`, Node.js, Python) no forman parte del entregable.
