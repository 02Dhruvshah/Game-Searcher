from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict

import httpx

from .config import FALLBACK_FX_RATES, FX_TTL_HOURS
from .db import PriceDatabase


class CurrencyConverter:
    """Fetches and caches daily GBP, EUR, and SGD -> INR rates with safe fallback."""

    TRACKED_CURRENCIES = ("GBP", "EUR", "SGD")

    def __init__(self, db: PriceDatabase) -> None:
        self.db = db
        self._mem_rates: Dict[str, float] = dict(FALLBACK_FX_RATES)

    def _is_fresh(self, updated_at_iso: str) -> bool:
        try:
            dt = datetime.fromisoformat(updated_at_iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return datetime.now(timezone.utc) - dt < timedelta(hours=FX_TTL_HOURS)
        except Exception:
            return False

    async def get_rates(self, force_refresh: bool = False) -> Dict[str, float]:
        rates = dict(FALLBACK_FX_RATES)
        need_fetch = force_refresh

        for cur in self.TRACKED_CURRENCIES:
            cached = self.db.get_fx_rate(cur)
            if cached:
                rate, _src, updated_at = cached
                rates[cur] = rate
                if not self._is_fresh(updated_at):
                    need_fetch = True
            else:
                need_fetch = True

        if need_fetch:
            fetched = await self._fetch_live_rates()
            for cur, rate in fetched.items():
                if rate > 0:
                    rates[cur] = round(rate, 4)
                    self.db.save_fx_rate(cur, rates[cur], "live-api")

        self._mem_rates = rates
        return rates

    async def _fetch_live_rates(self) -> Dict[str, float]:
        """Try open.er-api.com first, then api.frankfurter.dev, falling back gracefully."""
        urls = [
            ("er-api", "https://open.er-api.com/v6/latest/INR"),
            ("frankfurter", "https://api.frankfurter.dev/v1/latest?base=INR&symbols=GBP,EUR,SGD"),
        ]
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            for _kind, url in urls:
                try:
                    resp = await client.get(url)
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    rates_obj = data.get("rates") or {}
                    out: Dict[str, float] = {}
                    for cur in self.TRACKED_CURRENCIES:
                        per_inr = rates_obj.get(cur)
                        if per_inr and float(per_inr) > 0:
                            out[cur] = round(1.0 / float(per_inr), 4)
                    if all(c in out for c in self.TRACKED_CURRENCIES):
                        return out
                except Exception:
                    continue
        return {}

    def to_inr(self, amount: float, currency: str, rates: Dict[str, float] | None = None) -> float:
        cur = currency.upper()
        if cur == "INR":
            return round(float(amount), 2)
        active = rates or self._mem_rates
        rate = active.get(cur, FALLBACK_FX_RATES.get(cur, 1.0))
        return round(float(amount) * float(rate), 2)
