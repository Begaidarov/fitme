"""Site rules: robots.txt, bot-protection pages and per-marketplace notes.

A refusal is answered with a status, never worked around: no captcha solving,
no fingerprint spoofing, no proxies.
"""

import logging
import re
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from redis.asyncio import Redis

from app.services.product_web import get_public

log = logging.getLogger(__name__)

ROBOTS_TTL = 6 * 3600
ROBOTS_MAX = 512_000
AGENT = "FitMe"

# Markers of bot-protection / challenge pages (checked only when no product data was found).
BLOCK_MARKERS = re.compile(
    r"captcha|/punish|x5secdata|bm-verify|risk/challenge|servicepipe|cf-chl|challenge-platform|"
    r"datadome|px-captcha|_incapsula_|verify you are human|are you a robot|access denied|"
    r"robot check|request unsuccessful",
    re.I,
)

# Official / partner routes for sites that refuse automated requests (shown in the message).
OFFICIAL_ROUTES = {
    "amazon.": "Amazon Product Advertising API (нужен аккаунт Amazon Associates)",
    "aliexpress.": "AliExpress Open Platform (партнёрский ключ приложения)",
    "alibaba.com": "Alibaba Open Platform",
    "1688.com": "1688 Open Platform (бизнес-аккаунт)",
    "taobao.com": "Taobao Open Platform",
    "tmall.com": "Taobao Open Platform",
    "ozon.": "Ozon Seller API (только для своих товаров)",
    "farfetch.com": "партнёрская платформа Farfetch",
    "zalando.": "партнёрский API Zalando",
}


def official_route(host: str) -> str | None:
    return next((v for k, v in OFFICIAL_ROUTES.items() if k in host), None)


LOGIN_RE = re.compile(r"/(?:login|signin|sign-in|sign_in|passport|auth)(?:[./?#]|$)", re.I)


# "/", "/us/en/", "/authentication/home": a shop's start page, not a product.
HOME_RE = re.compile(r"^(?:/[a-z]{2}(?:[-_][a-z]{2})?){0,2}/?$|/home/?$", re.I)


def looks_blocked(status: int, body: str, final_url: str = "") -> bool:
    if status in (401, 403, 429, 498, 503):  # 498: the Wildberries bot check
        return True
    return bool(BLOCK_MARKERS.search(final_url) or BLOCK_MARKERS.search(body[:200_000]))


def looks_like_login(requested_url: str, final_url: str) -> bool:
    """The shop sent us to a sign-in page instead of the product."""
    return final_url != requested_url and bool(LOGIN_RE.search(urlsplit(final_url).path))


def looks_like_home(requested_url: str, final_url: str) -> bool:
    """The shop sent us to its start page instead of the product."""
    return bool(HOME_RE.search(urlsplit(final_url).path)) and not HOME_RE.search(
        urlsplit(requested_url).path
    )


async def robots_allows(client: httpx.AsyncClient, url: str, redis: Redis | None) -> bool:
    """False only when robots.txt explicitly closes this path. Unreadable robots.txt allows.

    401/403 on robots.txt is usually the bot protection itself, not a rule, so it allows
    too; the page request then gets the real answer.
    """
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    key = f"import:robots:{parts.netloc.lower()}"
    text: str | None = None
    if redis is not None:
        cached = await redis.get(key)
        if cached is not None:
            text = cached.decode() if isinstance(cached, bytes) else str(cached)
    if text is None:
        text = ""
        try:
            r = await get_public(client, f"{origin}/robots.txt")
            if r is not None and r.status_code == 200 and "html" not in r.headers.get(
                "content-type", ""
            ):
                text = r.text[:ROBOTS_MAX]
        except httpx.HTTPError as exc:
            log.info("robots.txt unavailable", extra={"data": {"error": type(exc).__name__}})
        if redis is not None:
            await redis.set(key, text, ex=ROBOTS_TTL)
    if not text.strip():
        return True
    rp = RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(AGENT, url)
