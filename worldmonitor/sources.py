"""Newswire source registry.

Each outlet carries its country of publication and funding type. That metadata
is what makes cross-source comparison mean anything: "TASS and Guardian both
report X" is a different claim from "two British papers report X". The labels
are coarse and editable — `state` means state-owned or state-funded, not a
judgement about accuracy, and `commercial` is not a claim of independence.

Verified live 2026-09-04; 14 further candidates were dropped for returning zero
parseable entries.
"""

from __future__ import annotations

from typing import NamedTuple


class Outlet(NamedTuple):
    name: str
    url: str
    country: str       # ISO-ish country of publication
    kind: str          # state | public | commercial | specialist | ngo
    region: str        # editorial centre of gravity, our region vocabulary


OUTLETS: tuple[Outlet, ...] = (
    # --- anglosphere wires and broadsheets
    Outlet("bbc-world", "https://feeds.bbci.co.uk/news/world/rss.xml", "GB", "public", "EUROPE"),
    Outlet("guardian-world", "https://www.theguardian.com/world/rss", "GB", "commercial", "EUROPE"),
    Outlet("skynews-world", "https://feeds.skynews.com/feeds/rss/world.xml", "GB", "commercial", "EUROPE"),
    Outlet("npr-world", "https://feeds.npr.org/1004/rss.xml", "US", "public", "N_AMERICA"),
    Outlet("cbc-world", "https://www.cbc.ca/webfeed/rss/rss-world", "CA", "public", "N_AMERICA"),
    Outlet("abc-au", "https://www.abc.net.au/news/feed/2942460/rss.xml", "AU", "public", "OCEANIA"),
    # --- european
    Outlet("dw-world", "https://rss.dw.com/rdf/rss-en-world", "DE", "public", "EUROPE"),
    Outlet("france24", "https://www.france24.com/en/rss", "FR", "public", "EUROPE"),
    Outlet("euronews", "https://www.euronews.com/rss?level=theme&name=news", "EU", "commercial", "EUROPE"),
    Outlet("moscowtimes", "https://www.themoscowtimes.com/rss/news", "NL", "commercial", "EUROPE"),
    Outlet("tass", "https://tass.com/rss/v2.xml", "RU", "state", "EUROPE"),
    # --- middle east
    Outlet("aljazeera", "https://www.aljazeera.com/xml/rss/all.xml", "QA", "state", "MIDDLE_EAST"),
    Outlet("jpost", "https://www.jpost.com/rss/rssfeedsfrontpage.aspx", "IL", "commercial", "MIDDLE_EAST"),
    Outlet("middleeasteye", "https://www.middleeasteye.net/rss", "GB", "commercial", "MIDDLE_EAST"),
    Outlet("anadolu", "https://www.aa.com.tr/en/rss/default?cat=world", "TR", "state", "MIDDLE_EAST"),
    # --- asia
    Outlet("scmp", "https://www.scmp.com/rss/91/feed", "HK", "commercial", "E_ASIA"),
    Outlet("globaltimes-cn", "https://www.globaltimes.cn/rss/outbrain.xml", "CN", "state", "E_ASIA"),
    Outlet("japantimes", "https://www.japantimes.co.jp/feed/", "JP", "commercial", "E_ASIA"),
    Outlet("straitstimes", "https://www.straitstimes.com/news/world/rss.xml", "SG", "commercial", "SE_ASIA"),
    Outlet("bangkokpost", "https://www.bangkokpost.com/rss/data/world.xml", "TH", "commercial", "SE_ASIA"),
    Outlet("thediplomat", "https://thediplomat.com/feed/", "US", "specialist", "E_ASIA"),
    Outlet("toi-world", "https://timesofindia.indiatimes.com/rssfeeds/296589292.cms", "IN", "commercial", "S_ASIA"),
    Outlet("thehindu", "https://www.thehindu.com/news/international/feeder/default.rss", "IN", "commercial", "S_ASIA"),
    Outlet("dawn-pk", "https://www.dawn.com/feeds/home", "PK", "commercial", "S_ASIA"),
    # --- africa and latin america
    Outlet("allafrica", "https://allafrica.com/tools/headlines/rdf/latest/headlines.rdf", "ZA", "commercial", "AFRICA"),
    Outlet("premiumtimes-ng", "https://www.premiumtimesng.com/feed", "NG", "commercial", "AFRICA"),
    Outlet("dailymaverick-za", "https://www.dailymaverick.co.za/dmrss/", "ZA", "commercial", "AFRICA"),
    Outlet("mercopress", "https://en.mercopress.com/rss/", "UY", "commercial", "S_AMERICA"),
    # --- institutional
    Outlet("un-news", "https://news.un.org/feed/subscribe/en/news/all/rss.xml", "INT", "ngo", "GLOBAL"),
    Outlet("nasa-breaking", "https://www.nasa.gov/rss/dyn/breaking_news.rss", "US", "state", "GLOBAL"),
    # --- specialist domains
    Outlet("bellingcat", "https://www.bellingcat.com/feed/", "NL", "specialist", "GLOBAL"),
    Outlet("defensenews", "https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml", "US", "specialist", "GLOBAL"),
    Outlet("krebs", "https://krebsonsecurity.com/feed/", "US", "specialist", "GLOBAL"),
    Outlet("bleepingcomputer", "https://www.bleepingcomputer.com/feed/", "US", "specialist", "GLOBAL"),
    Outlet("therecord-cyber", "https://therecord.media/feed", "US", "specialist", "GLOBAL"),
    Outlet("maritime-exec", "https://maritime-executive.com/articles.rss", "US", "specialist", "GLOBAL"),
    Outlet("gcaptain", "https://gcaptain.com/feed/", "US", "specialist", "GLOBAL"),
)

BY_NAME = {o.name: o for o in OUTLETS}


def outlet(name: str) -> Outlet | None:
    return BY_NAME.get(name)
