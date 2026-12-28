from __future__ import annotations

import json
import logging
import re
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from ..config import STORE_METADATA
from ..matcher import (
    OUT_OF_STOCK_PHRASES,
    detect_platform,
    is_non_game_product,
    is_price_valid,
    matches_game,
    parse_price_number,
)
from ..models import Currency, Platform, Region, ScrapedItem, SearchPlatform
from .base import BaseScraper, BotBlockedError, detect_bot_block


class FlipkartScraper(BaseScraper):
    """Best-effort Flipkart scraper for New/Sealed PS4 & PS5 discs."""

    store_id = "flipkart"
    store_name = STORE_METADATA["flipkart"]["name"]
    region: Region = "IN"
    currency: Currency = "INR"
    rate_limit_seconds = 0.8

    async def _scrape(
        self,
        query: str,
        platform: SearchPlatform,
        aliases: Sequence[str] = (),
        exclude_keywords: Sequence[str] = (),
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[ScrapedItem], str]:
        q_term = f"{query} {platform}" if platform != "ALL" else f"{query} playstation"
        url = f"https://www.flipkart.com/search?q={quote_plus(q_term)}"

        async with self.build_client(
            extra_headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": "https://www.flipkart.com/",
            }
        ) as client:
            await self.throttle()
            resp = await client.get(url)
            soup = BeautifulSoup(resp.text, "lxml")
            page_title = soup.title.get_text(strip=True) if soup.title else ""
            blocked = detect_bot_block(resp.status_code, resp.text, page_title)
            if blocked:
                raise BotBlockedError(blocked)
            if resp.status_code != 200:
                raise RuntimeError(f"Flipkart HTTP {resp.status_code}")

            cards = soup.select("div[data-id]")
            candidates = []
            seen_urls = set()

            for card in cards:
                link_el = card.select_one("a[href*='/p/']")
                if not link_el:
                    continue
                href = str(link_el.get("href") or "").strip()
                if not href:
                    continue
                clean_path = href.split("&lid=")[0]
                prod_url = clean_path if clean_path.startswith("http") else f"https://www.flipkart.com{clean_path}"
                if prod_url in seen_urls:
                    continue

                title_candidates = [
                    el.get("title") or el.get_text(" ", strip=True)
                    for el in card.select("a[href*='/p/']")
                ]
                raw_title = next((t.strip() for t in title_candidates if t and "₹" not in t and len(t.strip()) > 2), "")
                if not raw_title:
                    continue

                card_text = card.get_text(" ", strip=True)
                if is_non_game_product(raw_title, url=prod_url, category=card_text[:250], check_dvd=True):
                    continue

                ok, score = matches_game(
                    candidate_title=raw_title,
                    target_title=query,
                    target_platform=platform,
                    aliases=aliases,
                    exclude_keywords=exclude_keywords,
                    candidate_context=card_text[:250],
                    candidate_url=prod_url,
                    check_dvd=True,
                )
                if not ok:
                    continue

                det = detect_platform(f"{raw_title} {card_text[:200]}", default_platform=None)
                if det == "OTHER":
                    continue
                if platform == "ALL":
                    if det not in ("PS4", "PS5"):
                        continue
                    item_plat: Platform = det  # type: ignore[assignment]
                else:
                    item_plat = platform

                m_price = re.search(r"₹\s*([\d,]+)", card_text)
                price_val = parse_price_number(m_price.group(1)) if m_price else None
                if not price_val or not is_price_valid(price_val, self.store_id, verified_disc=False):
                    continue

                seen_urls.add(prod_url)
                img_el = card.select_one("img[src]")
                cover_url = str(img_el.get("src")) if img_el and str(img_el.get("src", "")).startswith("http") else None
                low_card = card_text.lower()
                card_oos = any(p in low_card for p in OUT_OF_STOCK_PHRASES) or "coming soon" in low_card
                candidates.append((score, raw_title, prod_url, price_val, not card_oos, item_plat, cover_url))

            candidates.sort(key=lambda x: (-x[0], not x[4], x[3]))
            top = candidates[:3]

            async def verify_product(cand) -> Optional[ScrapedItem]:
                _score, title, prod_url, price_val, card_in_stock, item_plat, cover_url = cand
                in_stock = card_in_stock
                stock_detail = "In Stock" if in_stock else "Out of Stock"
                verified_price = price_val
                verified_disc = False

                try:
                    await self.throttle()
                    pr = await client.get(prod_url)
                    p_blocked = detect_bot_block(pr.status_code, pr.text)
                    if p_blocked:
                        raise BotBlockedError(p_blocked)
                    if pr.status_code != 200:
                        logging.warning("flipkart PDP HTTP %s on %s", pr.status_code, prod_url)
                    else:
                        psoup = BeautifulSoup(pr.text, "lxml")
                        schema_checked = False
                        for sc in psoup.select("script[type='application/ld+json']"):
                            try:
                                parsed = json.loads(sc.text)
                            except Exception:
                                continue
                            objs = parsed if isinstance(parsed, list) else [parsed]
                            for obj in objs:
                                if not isinstance(obj, dict):
                                    continue
                                offers = obj.get("offers")
                                if isinstance(offers, dict):
                                    pv = offers.get("price")
                                    parsed_pv = parse_price_number(str(pv)) if pv is not None else None
                                    if parsed_pv:
                                        verified_price = parsed_pv
                                    avail = str(offers.get("availability") or "").lower()
                                    if "instock" in avail:
                                        in_stock = True
                                        stock_detail = "In Stock (Verified)"
                                        schema_checked = True
                                        verified_disc = True
                                    elif "outofstock" in avail or "soldout" in avail:
                                        in_stock = False
                                        stock_detail = "Out of Stock (Verified)"
                                        schema_checked = True

                        body_low = psoup.get_text(" ", strip=True).lower()
                        if any(p in body_low for p in ("books", "paperback", "hardcover", "kindle")):
                            return None
                        if any(p in body_low for p in ("sold out", "currently out of stock", "notify me", "currently unavailable")):
                            in_stock = False
                            stock_detail = "Out of Stock / Notify Me"
                        elif not schema_checked and ("add to cart" in body_low or "buy now" in body_low):
                            in_stock = True
                            stock_detail = "In Stock (Add to Cart / Buy Now)"
                except BotBlockedError:
                    raise
                except Exception as exc:
                    logging.warning("flipkart PDP verify error on %s: %s: %s", prod_url, type(exc).__name__, exc)

                price_inr = self.convert_to_inr(verified_price, self.currency, fx_rates)
                if not is_price_valid(price_inr, self.store_id, verified_disc=verified_disc):
                    return None

                return ScrapedItem(
                    title=title,
                    platform=item_plat,
                    condition="new",
                    region=self.region,
                    store=self.store_name,
                    store_id=self.store_id,
                    price_local=verified_price,
                    currency=self.currency,
                    price_inr=price_inr,
                    in_stock=in_stock,
                    stock_detail=stock_detail,
                    url=prod_url,
                    cover_url=cover_url,
                )

            results = await asyncio.gather(*(verify_product(c) for c in top))
            items = [it for it in results if it is not None]

        return items, f"Verified {len(items)} Flipkart listing(s)"
