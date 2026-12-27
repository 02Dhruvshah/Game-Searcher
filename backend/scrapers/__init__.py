from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Type

from .amazon_in import AmazonInScraper
from .base import BaseScraper
from .cashconverters_uk import CashConvertersUKScraper
from .cex import CeXIndiaScraper, CeXIrelandScraper, CeXUKScraper
from .consolegarage import ConsoleGarageScraper
from .dacby import DacbyScraper
from .flipkart import FlipkartScraper
from .gameloot import GameLootScraper
from .gamenation import GameNationScraper
from .gex import GEXScraper
from .hgworld import HGWorldScraper
from .mx2games import Mx2GamesScraper
from .qisahn import QisahnSGScraper
from .shopify_base import (
    RarewavesUKScraper,
    ShopitreeSGScraper,
    TheGameCollectionUKScraper,
    ToyOrGameSGScraper,
)
from .tradezone import TradezoneSGScraper

SCRAPER_CLASSES: Dict[str, Type[BaseScraper]] = {
    "cex_in": CeXIndiaScraper,
    "gameloot": GameLootScraper,
    "gamenation": GameNationScraper,
    "dacby": DacbyScraper,
    "hgworld": HGWorldScraper,
    "consolegarage": ConsoleGarageScraper,
    "gex": GEXScraper,
    "cex_uk": CeXUKScraper,
    "rarewaves_uk": RarewavesUKScraper,
    "thegamecollection_uk": TheGameCollectionUKScraper,
    "cashconverters_uk": CashConvertersUKScraper,
    "cex_ie": CeXIrelandScraper,
    "tradezone_sg": TradezoneSGScraper,
    "toyorgame_sg": ToyOrGameSGScraper,
    "shopitree_sg": ShopitreeSGScraper,
    "qisahn_sg": QisahnSGScraper,
    "amazon_in": AmazonInScraper,
    "flipkart": FlipkartScraper,
    "mx2games": Mx2GamesScraper,
}


def build_scrapers(store_ids: Optional[Sequence[str]] = None) -> List[BaseScraper]:
    """Instantiate enabled scraper plugins."""
    selected = list(store_ids) if store_ids else list(SCRAPER_CLASSES.keys())
    return [SCRAPER_CLASSES[sid]() for sid in selected if sid in SCRAPER_CLASSES]


__all__ = [
    "BaseScraper",
    "SCRAPER_CLASSES",
    "build_scrapers",
    "CeXIndiaScraper",
    "CeXUKScraper",
    "CeXIrelandScraper",
    "GameLootScraper",
    "GameNationScraper",
    "DacbyScraper",
    "HGWorldScraper",
    "ConsoleGarageScraper",
    "GEXScraper",
    "RarewavesUKScraper",
    "TheGameCollectionUKScraper",
    "CashConvertersUKScraper",
    "TradezoneSGScraper",
    "ToyOrGameSGScraper",
    "ShopitreeSGScraper",
    "QisahnSGScraper",
    "AmazonInScraper",
    "FlipkartScraper",
    "Mx2GamesScraper",
]
