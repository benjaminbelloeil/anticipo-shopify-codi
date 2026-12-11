# Personalización del tema (Horizon)

Archivos propios que se suben encima del tema Horizon de la tienda de demo:

- `assets/anticipo.css`: estilos (plan de diseño al inicio del archivo).
- `sections/aa-header.liquid`, `aa-footer.liquid`, `aa-home.liquid`, `aa-product.liquid`, `aa-collection.liquid`.
- `snippets/aa-card.liquid`, `aa-deposit.liquid` (anticipo leído de las etiquetas, igual que el backend).
- `templates/*.json` y `sections/*-group.json` apuntan a esas secciones.
- `layout/theme.liquid` de Horizon necesita, antes de `</head>`, las fuentes Inter / Inter Tight y `{{ 'anticipo.css' | stylesheet_tag }}`.

Las imágenes de portada (`anticipo-*.jpg`) y de productos (`anticipo-p-*.jpg`) son de Wikimedia Commons; ver `docs/image-credits.md`.

Subir: `shopify theme push --store anticipo-artesanias.myshopify.com --live --only <archivos>` desde una copia del tema (`shopify theme pull`).
