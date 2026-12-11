"""Sincroniza docs/demo-products.csv con la tienda: crea los productos que falten, les pega la foto
y los publica en Tienda online. Se puede correr varias veces.

Requiere los scopes write_products y write_publications aprobados en la tienda. Usa el mismo token de
client credentials que el backend (lee .env; nunca imprime secretos).

Uso:  .venv/bin/python scripts/sync_products.py [--dry-run]
"""
import csv
import os
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from shared.shopify_client import ClientCredentialsToken, ShopifyClient  # noqa: E402

FIND = "query($q: String!) { products(first: 1, query: $q) { nodes { id handle mediaCount { count } } } }"
CREATE = """mutation($input: ProductSetInput!) { productSet(input: $input, synchronous: true) {
  product { id } userErrors { field message } } }"""
MEDIA = """mutation($id: ID!, $media: [CreateMediaInput!]!) { productCreateMedia(productId: $id, media: $media) {
  media { status } mediaUserErrors { field message } } }"""
PUBLICATIONS = "{ publications(first: 20) { nodes { id name } } }"
PUBLISH = """mutation($id: ID!, $input: [PublicationInput!]!) { publishablePublish(id: $id, input: $input) {
  userErrors { field message } } }"""


def load_env() -> None:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def client() -> ShopifyClient:
    shop = os.environ["SHOPIFY_SHOP"]
    return ShopifyClient(shop, ClientCredentialsToken(shop, os.environ["SHOPIFY_CLIENT_ID"], os.environ["SHOPIFY_API_SECRET"]))


def product_input(row: dict) -> dict:
    return {
        "handle": row["Handle"], "title": row["Title"], "descriptionHtml": row.get("Body (HTML)", ""),
        "vendor": row.get("Vendor") or "Anticipo Artesanías", "productType": row.get("Type") or "",
        "tags": [t.strip() for t in (row.get("Tags") or "").split(",") if t.strip()], "status": "ACTIVE",
        "productOptions": [{"name": "Title", "values": [{"name": "Default Title"}]}],
        "variants": [{"optionValues": [{"optionName": "Title", "name": "Default Title"}],
                      "price": str(Decimal(row["Variant Price"]))}],
    }


def main() -> None:
    dry = "--dry-run" in sys.argv
    load_env()
    c = client()
    rows = list(csv.DictReader((ROOT / "docs" / "demo-products.csv").open(encoding="utf-8")))
    online = next(p["id"] for p in c.graphql(PUBLICATIONS, {})["publications"]["nodes"]
                  if p["name"] in ("Online Store", "Tienda online"))
    for row in rows:
        handle = row["Handle"]
        found = c.graphql(FIND, {"q": f"handle:{handle}"})["products"]["nodes"]
        if found:
            pid, media = found[0]["id"], found[0]["mediaCount"]["count"]
        elif dry:
            print(f"{handle}: se crearía")
            continue
        else:
            res = c.graphql(CREATE, {"input": product_input(row)})["productSet"]
            if res["userErrors"]:
                print(f"{handle}: error al crear {res['userErrors']}")
                continue
            pid, media = res["product"]["id"], 0
            print(f"{handle}: creado")
        if media == 0 and row.get("Image Src"):
            if dry:
                print(f"{handle}: se pegaría la foto")
            else:
                res = c.graphql(MEDIA, {"id": pid, "media": [{"originalSource": row["Image Src"], "mediaContentType": "IMAGE",
                                                              "alt": row.get("Image Alt Text") or row["Title"]}]})
                errs = res["productCreateMedia"]["mediaUserErrors"]
                print(f"{handle}: foto {'con error ' + str(errs) if errs else 'pegada'}")
        else:
            print(f"{handle}: ya tiene {media} foto(s)")
        if not dry:
            errs = c.graphql(PUBLISH, {"id": pid, "input": [{"publicationId": online}]})["publishablePublish"]["userErrors"]
            print(f"{handle}: {'error al publicar ' + str(errs) if errs else 'publicado en Tienda online'}")


if __name__ == "__main__":
    main()
