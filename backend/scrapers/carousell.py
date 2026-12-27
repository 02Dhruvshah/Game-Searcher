from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import detect_platform, is_carousell_excluded, is_price_valid, matches_game, parse_price_number
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class CarousellSGScraper(BaseScraper):
    """
    Public-only Carousell Singapore scraper with conservative rate limiting.
    Excludes Reserved / Sold / Pending / WTB / Rental listings.
    Never attempts to solve or bypass Cloudflare verification gates.
    """

    store_id = "carousell_sg"
    store_name = STORE_METADATA.get("carousell_sg", {}).get("name", "Carousell SG")
    region: Region = "SG"
    currency: Currency = "SGD"
    rate_limit_seconds = 3.0
    timeout_seconds = 15.0

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        search_q = quote(f"{query} {platform}" if platform != "ALL" else f"{query} playstation")
        url = f"https://www.carousell.sg/search/{search_q}"

        async with self.build_client(
            extra_headers={
                "Referer": "https://www.carousell.sg/",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            }
        ) as client:
            await self.throttle()
            resp = await client.get(url)
            soup = BeautifulSoup(resp.text, "lxml")
            page_title = soup.title.get_text(strip=True) if soup.title else ""
            blocked = detect_bot_block(resp.status_code, resp.text, page_title)
            if blocked:
                raise BotBlockedError(
                    f"Carousell SG public search gated by Cloudflare ({blocked}); skipped gracefully"
                )
            if resp.status_code != 200:
                raise RuntimeError(f"Carousell SG HTTP {resp.status_code}")

            items = self._parse_html(
                soup=soup,
                query=query,
                platform=platform,
                aliases=aliases,
                exclude_keywords=exclude_keywords,
                fx_rates=fx_rates,
            )

        return items, f"Found {len(items)} active Carousell SG listing(s)"

    def _parse_html(
        self,
        soup: BeautifulSoup,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str],
        exclude_keywords: Sequence[str],
        fx_rates: Optional[Dict[str, float]],
    ) -> List[ScrapedItem]:
        items: List[ScrapedItem] = []
        seen_urls = set()

        next_script = soup.select_one("script#__NEXT_DATA__")
        if next_script and next_script.text:
            try:
                nd = json.loads(next_script.text)
                self._extract_from_json(
                    nd, items, seen_urls, query, platform, aliases, exclude_keywords, fx_rates
                )
                if items:
                    return items
            except Exception:
                pass

        for a in soup.select("a[href*='/p/']"):
            href = str(a.get("href") or "").strip()
            if not href:
                continue
            full_url = href if href.startswith("http") else f"https://www.carousell.sg{href}"
            if full_url in seen_urls:
                continue

            card = a.find_parent(["div", "article", "li"]) or a
            card_text = card.get_text(" ", strip=True)
            if not card_text or is_carousell_excluded(card_text):
                continue

            title_el = card.select_one("p[title], h3, h4, [data-testid*='title']")
            raw_title = (
                title_el.get("title")
                if title_el and title_el.get("title")
                else (title_el.get_text(" ", strip=True) if title_el else a.get_text(" ", strip=True))
            )
            raw_title = str(raw_title or "").strip()
            if not raw_title or is_carousell_excluded(raw_title):
                continue

            ok, _score = matches_game(
                candidate_title=raw_title,
                target_title=query,
                target_platform=platform,
                aliases=aliases,
                exclude_keywords=exclude_keywords,
                candidate_context=card_text,
            )
            if not ok:
                continue

            det = detect_platform(f"{raw_title} {card_text}", default_platform=None)
            if platform == "ALL":
                if det not in ("PS4", "PS5"):
                    continue
                item_plat: Platform = det  # type: ignore[assignment]
            else:
                item_plat = platform

            m_price = re.search(r"S\$\s*([\d,]+(?:\.\d{1,2})?)", card_text)
            price_val = parse_price_number(m_price.group(1)) if m_price else None
            if not price_val:
                continue
            price_inr = self.convert_to_inr(price_val, self.currency, fx_rates)
            if not is_price_valid(price_inr, self.store_id):
                continue

            seen_urls.add(full_url)
            items.append(
                ScrapedItem(
                    title=raw_title,
                    platform=item_plat,
                    condition="used",
                    region=self.region,
                    store=self.store_name,
                    store_id=self.store_id,
                    price_local=price_val,
                    currency=self.currency,
                    price_inr=price_inr,
                    in_stock=True,
                    stock_detail="Available (Public P2P Listing)",
                    url=full_url,
                )
            )
        return items

    def _extract_from_json(
        self,
        node: object,
        items: List[ScrapedItem],
        seen_urls: set,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str],
        exclude_keywords: Sequence[str],
        fx_rates: Optional[Dict[str, float]],
    ) -> None:
        if isinstance(node, dict):
            title = node.get("title") or node.get("listingTitle")
            price = node.get("price") or node.get("priceAmount")
            listing_id = node.get("id") or node.get("listingId")
            status = str(node.get("status") or "").lower()
            if title and price and listing_id:
                status_blob = f"{title} {status} {node.get('condition', '')}"
                if not is_carousell_excluded(status_blob) and status not in ("reserved", "sold", "deleted"):
                    ok, _ = matches_game(
                        candidate_title=str(title),
                        target_title=query,
                        target_platform=platform,
                        aliases=aliases,
                        exclude_keywords=exclude_keywords,
                    )
                    pv = parse_price_number(str(price))
                    if ok and pv:
                        det = detect_platform(str(title), default_platform=None)
                        item_plat: Platform = det if det in ("PS4", "PS5") else ("PS4" if platform == "ALL" else platform)  # type: ignore[assignment]
                        price_inr = self.convert_to_inr(pv, self.currency, fx_rates)
                        url = f"https://www.carousell.sg/p/{listing_id}/"
                        if is_price_valid(price_inr, self.store_id) and url not in seen_urls:
                            seen_urls.add(url)
                            items.append(
                                ScrapedItem(
                                    title=str(title),
                                    platform=item_plat,
                                    condition="used",
                                    region=self.region,
                                    store=self.store_name,
                                    store_id=self.store_id,
                                    price_local=pv,
                                    currency=self.currency,
                                    price_inr=price_inr,
                                    in_stock=True,
                                    stock_detail="Available (Public P2P Listing)",
                                    url=url,
                                )
                            )
            for v in node.values():
                self._extract_from_json(v, items, seen_urls, query, platform, aliases, exclude_keywords, fx_rates)
        elif isinstance(node, list):
            for elem in node:
                self._extract_from_json(elem, items, seen_urls, query, platform, aliases, exclude_keywords, fx_rates)
