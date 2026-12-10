"""Downloads the product list of the online shop, which is public."""
from __future__ import annotations

import asyncio

import aiohttp

from . import const
from .catalog import parse_sitemap
from .errors import ApiError

TIMEOUT = aiohttp.ClientTimeout(total=60)


async def fetch_catalog(session) -> list[list[str]]:
    """[[slug, product id, image url], ...]"""
    try:
        async with session.get(const.SITEMAP, timeout=TIMEOUT) as r:
            r.raise_for_status()
            text = await r.text()
    except (aiohttp.ClientError, TimeoutError) as e:
        raise ApiError(f"shop: {type(e).__name__}") from e
    return await asyncio.get_running_loop().run_in_executor(None, parse_sitemap, text)
