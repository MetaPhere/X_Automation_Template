"""
trends.py - Fetch trending topics via Google Trends (pytrends).

Strategy:
  1. Try regional trending daily searches -> score against niche keywords.
  2. If no relevant trends found, try global trending searches.
  3. Try related queries on seed topics.
  4. Return None to trigger evergreen fallback if all attempts fail.

pytrends is notoriously fragile (429 rate limits, IP blocks, connection errors).
All exceptions are caught; None is returned to trigger the evergreen fallback.
"""

import logging
import random
import time
from typing import Optional

logger = logging.getLogger(__name__)

# Default finance keyword scoring list — override via config if needed
FINANCE_KEYWORDS = [
    "money", "finance", "invest", "stock", "market", "crypto", "bitcoin",
    "bank", "loan", "debt", "mortgage", "income", "tax", "salary", "budget",
    "saving", "retire", "fund", "credit", "interest", "rate", "inflation",
    "recession", "economy", "wealth", "profit", "dividend", "etf", "bond",
    "trading", "forex", "gold", "silver", "commodity", "portfolio",
    "property", "real estate", "remittance", "expat",
]


def _score_relevance(text: str) -> int:
    text_lower = text.lower()
    return sum(1 for kw in FINANCE_KEYWORDS if kw in text_lower)


def _try_trending_searches(geo: str, retries: int = 2) -> Optional[str]:
    try:
        from pytrends.request import TrendReq
    except ImportError:
        logger.error("pytrends not installed.")
        return None

    geo_label = f"geo={geo!r}" if geo else "global"
    pn_map = {
        "AE": "united_arab_emirates",
        "US": "united_states",
        "IN": "india",
        "GB": "united_kingdom",
    }
    pn = pn_map.get(geo, "united_states")

    for attempt in range(retries + 1):
        try:
            pytrends = TrendReq(hl="en-US", tz=-240, timeout=(10, 30))
            trending_df = pytrends.trending_searches(pn=pn)

            titles = trending_df[0].tolist()
            scored = [(t, _score_relevance(t)) for t in titles]
            finance_trends = [(t, s) for t, s in scored if s >= 1]

            if finance_trends:
                best = max(finance_trends, key=lambda x: x[1])
                logger.info(f"[Trends {geo_label}] Found: '{best[0]}' (score={best[1]})")
                return best[0]

            logger.info(f"[Trends {geo_label}] No relevant trending topics found.")
            return None

        except Exception as exc:
            logger.warning(f"[Trends {geo_label}] Attempt {attempt + 1} failed: {exc}")
            if attempt < retries:
                backoff = 5 * (attempt + 1)
                logger.info(f"Retrying in {backoff}s...")
                time.sleep(backoff)

    logger.warning(f"[Trends {geo_label}] All attempts exhausted.")
    return None


def _try_related_queries(seed_topics: list, geo: str = "AE", retries: int = 1) -> Optional[str]:
    try:
        from pytrends.request import TrendReq
    except ImportError:
        return None

    seeds_to_try = random.sample(seed_topics, min(3, len(seed_topics)))

    for attempt in range(retries + 1):
        try:
            pytrends = TrendReq(hl="en-US", tz=-240, timeout=(10, 30))

            for seed in seeds_to_try:
                try:
                    pytrends.build_payload([seed], timeframe="now 1-d", geo=geo)
                    related = pytrends.related_queries()

                    if related and seed in related:
                        top_df = related[seed].get("top")
                        if top_df is not None and not top_df.empty:
                            query = top_df.iloc[0]["query"]
                            logger.info(f"[Related queries] Found: '{query}' (seed: '{seed}')")
                            return query

                    time.sleep(2)

                except Exception as seed_exc:
                    logger.debug(f"Related query failed for seed '{seed}': {seed_exc}")
                    continue

            return None

        except Exception as exc:
            logger.warning(f"[Related queries] Attempt {attempt + 1} failed: {exc}")
            if attempt < retries:
                time.sleep(5)

    return None


def fetch_finance_trend(seed_topics: list, geo: str = "AE") -> Optional[str]:
    """
    Main entry point. Attempts to fetch a trending topic.

    Priority order:
      1. Regional trending searches
      2. Global daily trending searches
      3. Related queries on seed topics
      4. Returns None -> caller uses evergreen fallback
    """
    logger.info(f"Fetching trending topic (geo={geo} first, then global)...")

    topic = _try_trending_searches(geo=geo)
    if topic:
        return topic

    time.sleep(3)

    topic = _try_trending_searches(geo="")
    if topic:
        return topic

    time.sleep(3)

    topic = _try_related_queries(seed_topics, geo=geo)
    if topic:
        return topic

    logger.info("No trending topics found. Evergreen fallback will be used.")
    return None
