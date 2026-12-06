"""The bundled Lovelace card is registered and served."""

import json
from pathlib import Path

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.pill_refill.const import CARD_FILENAME, CARD_URL_BASE, DOMAIN

COMPONENT = Path(__file__).parent.parent / "custom_components" / "pill_refill"


async def test_card_registered_and_served(hass: HomeAssistant, hass_client) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    version = json.loads((COMPONENT / "manifest.json").read_text())["version"]
    assert f"{CARD_URL_BASE}/{CARD_FILENAME}?v={version}" in hass.data[DATA_EXTRA_MODULE_URL].urls
    client = await hass_client()
    resp = await client.get(f"{CARD_URL_BASE}/{CARD_FILENAME}")
    assert resp.status == 200
    text = await resp.text()
    assert text == (COMPONENT / "www" / CARD_FILENAME).read_text()
    assert f'const VERSION = "{version}"' in text
