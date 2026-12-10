"""Configuración leída del entorno de la Lambda."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    table_name: str
    pey_api_key: str
    pey_webhook_secret: str
    pey_base_url: str
    shopify_api_secret: str
    shopify_shop: str
    shopify_client_id: str
    charge_expiration_seconds: int
    deposit_tag: str
    deposit_percent: int


def load() -> Settings:
    env = os.environ
    return Settings(
        table_name=env.get("TABLE_NAME", ""),
        pey_api_key=env.get("PEY_API_KEY", ""),
        pey_webhook_secret=env.get("PEY_WEBHOOK_SECRET", ""),
        pey_base_url=env.get("PEY_BASE_URL", "https://api.pey.mx"),
        shopify_api_secret=env.get("SHOPIFY_API_SECRET", ""),  # client secret de la app
        shopify_shop=env.get("SHOPIFY_SHOP", ""),
        shopify_client_id=env.get("SHOPIFY_CLIENT_ID", ""),
        # pey exige al menos 360 s de vigencia.
        charge_expiration_seconds=max(360, int(env.get("CHARGE_EXPIRATION_SECONDS", "1800"))),
        deposit_tag=env.get("DEPOSIT_TAG", "anticipo"),
        deposit_percent=int(env.get("DEPOSIT_PERCENT", "50")),
    )
