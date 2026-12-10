"""Runs the integration inside a real Home Assistant against a fake Bonpreu. Needs Home Assistant installed:

podman run --rm -v .:/repo --entrypoint python3 ghcr.io/home-assistant/home-assistant:stable /repo/tests/test_home_assistant.py
"""
import asyncio
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
CONFIG = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(HERE.parent / "custom_components", CONFIG / "custom_components")
(CONFIG / "configuration.yaml").write_text("frontend:\nhttp:\n  server_port: 8129\n")
sys.path[:0] = [str(HERE), str(CONFIG)]

from homeassistant import bootstrap  # noqa: E402
from homeassistant.runner import RuntimeConfig  # noqa: E402

from fake_bonpreu import FakeBonpreu  # noqa: E402


async def main():
    shop = FakeBonpreu()
    await shop.start()
    hass = await bootstrap.async_setup_hass(RuntimeConfig(config_dir=str(CONFIG), skip_pip=True))
    from custom_components.bonpreu_esclat import const
    from ha import accounts, card, failures, receipts, sign_in
    shop.point(const)
    await hass.async_start()
    try:
        # each step carries on from the one before
        entry = await sign_in.run(hass, shop)
        downloads = await receipts.run(hass, shop, entry)
        await card.run(hass, shop, entry)
        await receipts.run_after_reload(hass, shop, entry, downloads)
        await failures.run(hass, shop, entry)
        await accounts.run(hass, shop, entry)
        print("home assistant ok")
    finally:
        await hass.async_stop(force=True)
        await shop.stop()


asyncio.run(main())
