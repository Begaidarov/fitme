"""Optional headless-browser render for product pages drawn by JavaScript.

Plain Playwright Chromium (Apache-2.0) with no stealth plugins, no fingerprint
changes and no proxies: a site that refuses a browser gets the "blocked" status.
Off unless IMPORT_BROWSER_ENABLED=true and `playwright` + its Chromium are installed.

Every request the page makes goes through `guard`: only public http(s) hosts
(the same SSRF check as plain requests); images, media and fonts are not loaded.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.services.product_web import UnsafeUrlError, check_public_url

log = logging.getLogger(__name__)

NAV_TIMEOUT_MS = 20_000
SETTLE_TIMEOUT_MS = 5_000
SKIP_TYPES = {"image", "media", "font"}
MAX_PARALLEL = 2


def available() -> bool:
    try:
        import playwright.async_api  # noqa: F401
    except ImportError:
        return False
    return True


async def is_allowed(url: str, cache: dict[str, bool]) -> bool:
    if url.startswith(("data:", "blob:", "about:")):
        return True
    host_key = url.split("/", 3)[2] if url.count("/") >= 2 else url
    if host_key not in cache:
        try:
            await check_public_url(url)
            cache[host_key] = True
        except UnsafeUrlError:
            cache[host_key] = False
    return cache[host_key]


def make_guard(cache: dict[str, bool]) -> Callable[[Any], Awaitable[None]]:
    async def guard(route: Any) -> None:
        request = route.request
        if request.resource_type in SKIP_TYPES or not await is_allowed(request.url, cache):
            await route.abort()
        else:
            await route.continue_()

    return guard


class PlaywrightRenderer:
    def __init__(self, user_agent: str) -> None:
        self.user_agent = user_agent
        self._sem = asyncio.Semaphore(MAX_PARALLEL)

    async def render(self, url: str) -> tuple[int, str, str] | None:
        """(HTTP status, final URL, rendered HTML), or None if the browser failed."""
        from playwright.async_api import Error as PlaywrightError
        from playwright.async_api import async_playwright

        async with self._sem, async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, args=["--disable-dev-shm-usage"])
            try:
                context = await browser.new_context(
                    user_agent=self.user_agent, locale="ru-RU", service_workers="block"
                )
                await context.route("**/*", make_guard({}))
                if hasattr(context, "route_web_socket"):
                    await context.route_web_socket("**/*", lambda ws: ws.close())
                page = await context.new_page()
                response = await page.goto(url, wait_until="domcontentloaded",
                                           timeout=NAV_TIMEOUT_MS)
                try:
                    await page.wait_for_load_state("networkidle", timeout=SETTLE_TIMEOUT_MS)
                except PlaywrightError:
                    pass  # long-polling pages never go idle; what has rendered is enough
                html = await page.content()
                return (response.status if response else 0, page.url, html)
            except PlaywrightError as exc:
                log.info("browser render failed", extra={"data": {"error": type(exc).__name__}})
                return None
            finally:
                await browser.close()


def make_browser(enabled: bool, user_agent: str) -> PlaywrightRenderer | None:
    if not enabled:
        return None
    if not available():
        log.warning("IMPORT_BROWSER_ENABLED is set but playwright is not installed")
        return None
    return PlaywrightRenderer(user_agent)
