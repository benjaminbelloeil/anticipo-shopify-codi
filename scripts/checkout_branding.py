"""Aplica la marca de Anticipo Artesanías al checkout de Shopify (Checkout Branding API).

Requiere los scopes write_checkout_branding_settings y write_files aprobados en la tienda.
Usa el token de client credentials del backend (lee .env; nunca imprime secretos). Idempotente.

Uso:  .venv/bin/python scripts/checkout_branding.py
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from sync_products import client, load_env  # noqa: E402

LOGO_URL = "https://cdn.shopify.com/s/files/1/1023/3649/5891/t/1/assets/anticipo-logo-checkout.png?v=1"
LOGO_ALT = "Anticipo Artesanías"
FAVICON_URL = "https://cdn.shopify.com/s/files/1/1023/3649/5891/t/1/assets/anticipo-favicon-512.png?v=1"

COBALT, NIGHT, INK, SOFT = "#1E3A8A", "#172E6E", "#111111", "#F5F5F7"

DESIGN = {
    "colors": {"schemes": {
        "scheme1": {
            "base": {"background": "#FFFFFF", "text": INK, "accent": COBALT},
            "primaryButton": {"background": COBALT, "text": "#FFFFFF", "accent": COBALT,
                              "hover": {"background": NIGHT, "text": "#FFFFFF", "accent": NIGHT}},
            "control": {"background": "#FFFFFF", "border": "#D2D2D7",
                        "selected": {"background": "#EEF1F8", "border": COBALT, "accent": COBALT}},
        },
        "scheme2": {
            "base": {"background": SOFT, "text": INK, "accent": COBALT},
            "primaryButton": {"background": COBALT, "text": "#FFFFFF", "accent": COBALT,
                              "hover": {"background": NIGHT, "text": "#FFFFFF", "accent": NIGHT}},
        },
    }},
    "typography": {
        "primary": {"shopifyFontGroup": {"name": "Inter"}},
        "secondary": {"shopifyFontGroup": {"name": "Inter"}},
    },
    "cornerRadius": {"base": 12, "large": 16, "small": 8},
}


def customizations(media_id: str, favicon_id: str) -> dict:
    return {
        "favicon": {"mediaImageId": favicon_id},
        "header": {"alignment": "START", "colorScheme": "COLOR_SCHEME1", "divided": True,
                   "logo": {"image": {"mediaImageId": media_id}, "maxWidth": 240}},
        "main": {"colorScheme": "COLOR_SCHEME1"},
        "orderSummary": {"colorScheme": "COLOR_SCHEME2"},
        "primaryButton": {"cornerRadius": "LARGE", "blockPadding": "LOOSE", "typography": {"weight": "BOLD"}},
        "control": {"cornerRadius": "BASE"},
        "headingLevel1": {"typography": {"weight": "BOLD"}},
    }


FIND_FILE = """query($q: String!) { files(first: 1, query: $q) { nodes { id fileStatus } } }"""
CREATE_FILE = """mutation($files: [FileCreateInput!]!) { fileCreate(files: $files) { files { id fileStatus } userErrors { field message } } }"""
FILE_STATUS = """query($id: ID!) { node(id: $id) { ... on MediaImage { fileStatus } } }"""
PROFILES = """{ checkoutProfiles(first: 10) { nodes { id name isPublished } } }"""
UPSERT = """mutation($id: ID!, $input: CheckoutBrandingInput!) { checkoutBrandingUpsert(checkoutProfileId: $id, checkoutBrandingInput: $input) {
  userErrors { field message code } } }"""
READ = """query($id: ID!) { checkoutBranding(checkoutProfileId: $id) {
  designSystem { cornerRadius { base large small } typography { primary { name } secondary { name } }
    colors { schemes { scheme1 { base { background text accent } primaryButton { background text } } scheme2 { base { background } } } } }
  customizations { favicon { image { url } } header { alignment logo { image { url } maxWidth } } orderSummary { colorScheme } primaryButton { cornerRadius } } } }"""


def logo_media_id(c, url: str = LOGO_URL, prefix: str = "anticipo-logo-checkout") -> str:
    found = c.graphql(FIND_FILE, {"q": f"filename:{prefix}* media_type:IMAGE"})["files"]["nodes"]
    if found:
        return found[0]["id"]
    res = c.graphql(CREATE_FILE, {"files": [{"originalSource": url, "alt": LOGO_ALT, "contentType": "IMAGE"}]})["fileCreate"]
    if res["userErrors"]:
        raise SystemExit(f"fileCreate: {res['userErrors']}")
    fid = res["files"][0]["id"]
    for _ in range(20):
        status = (c.graphql(FILE_STATUS, {"id": fid})["node"] or {}).get("fileStatus")
        if status == "READY":
            break
        if status == "FAILED":
            raise SystemExit("El logo no se pudo procesar.")
        time.sleep(2)
    return fid


def main() -> None:
    load_env()
    c = client()
    profiles = c.graphql(PROFILES, {})["checkoutProfiles"]["nodes"]
    profile = next((p for p in profiles if p["isPublished"]), profiles[0])
    media_id = logo_media_id(c)
    favicon_id = logo_media_id(c, FAVICON_URL, "anticipo-favicon-512")
    res = c.graphql(UPSERT, {"id": profile["id"], "input": {"designSystem": DESIGN, "customizations": customizations(media_id, favicon_id)}})
    errs = res["checkoutBrandingUpsert"]["userErrors"]
    print("checkoutBrandingUpsert:", "OK" if not errs else errs)
    print(json.dumps(c.graphql(READ, {"id": profile["id"]})["checkoutBranding"], indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
