"""Entity extraction.

GDELT's actor fields are CAMEO role codes as often as they are entities — the
most common value in our store is UNKNOWN, followed by POLICE and GOVERNMENT.
So actors are kept but tagged as such, and the reliable axis is countries,
matched from a lexicon of names, demonyms and capitals against event titles.

Kinds: country | actor | outlet. Everything is uppercased and canonicalised so
"Iranian", "Tehran" and "IRAN" collapse to one queryable entity.
"""

from __future__ import annotations

import json
import re
from typing import Iterable, Iterator

# canonical -> surface forms (name, demonym, capital, common aliases)
COUNTRY_LEXICON: dict[str, tuple[str, ...]] = {
    "UNITED STATES": ("united states", "u.s.", "usa", "american", "americans", "washington", "white house", "pentagon"),
    "RUSSIA": ("russia", "russian", "russians", "moscow", "kremlin"),
    "CHINA": ("china", "chinese", "beijing"),
    "UKRAINE": ("ukraine", "ukrainian", "ukrainians", "kyiv", "kiev"),
    "ISRAEL": ("israel", "israeli", "israelis", "jerusalem", "tel aviv"),
    "PALESTINE": ("palestine", "palestinian", "palestinians", "gaza", "west bank", "hamas", "ramallah"),
    "IRAN": ("iran", "iranian", "iranians", "tehran"),
    "IRAQ": ("iraq", "iraqi", "baghdad"),
    "SYRIA": ("syria", "syrian", "damascus"),
    "LEBANON": ("lebanon", "lebanese", "beirut", "hezbollah"),
    "YEMEN": ("yemen", "yemeni", "houthi", "houthis", "sanaa"),
    "SAUDI ARABIA": ("saudi arabia", "saudi", "saudis", "riyadh"),
    "TURKEY": ("turkey", "turkish", "ankara", "istanbul", "turkiye"),
    "EGYPT": ("egypt", "egyptian", "cairo"),
    "QATAR": ("qatar", "qatari", "doha"),
    "UNITED ARAB EMIRATES": ("united arab emirates", "uae", "emirati", "abu dhabi", "dubai"),
    "JORDAN": ("jordan", "jordanian", "amman"),
    "UNITED KINGDOM": ("united kingdom", "britain", "british", "london", "downing street", "uk government"),
    "FRANCE": ("france", "french", "paris"),
    "GERMANY": ("germany", "german", "berlin"),
    "ITALY": ("italy", "italian", "rome"),
    "SPAIN": ("spain", "spanish", "madrid"),
    "POLAND": ("poland", "polish", "warsaw"),
    "SWEDEN": ("sweden", "swedish", "stockholm"),
    "NORWAY": ("norway", "norwegian", "oslo"),
    "NETHERLANDS": ("netherlands", "dutch", "amsterdam", "the hague"),
    "BELGIUM": ("belgium", "belgian", "brussels"),
    "SWITZERLAND": ("switzerland", "swiss", "geneva", "bern"),
    "GREECE": ("greece", "greek", "athens"),
    "SERBIA": ("serbia", "serbian", "belgrade"),
    "HUNGARY": ("hungary", "hungarian", "budapest"),
    "ROMANIA": ("romania", "romanian", "bucharest"),
    "BELARUS": ("belarus", "belarusian", "minsk"),
    "GEORGIA": ("georgia", "georgian", "tbilisi"),
    "ARMENIA": ("armenia", "armenian", "yerevan"),
    "AZERBAIJAN": ("azerbaijan", "azerbaijani", "baku"),
    "KAZAKHSTAN": ("kazakhstan", "kazakh", "astana"),
    "UZBEKISTAN": ("uzbekistan", "uzbek", "tashkent"),
    "AFGHANISTAN": ("afghanistan", "afghan", "kabul", "taliban"),
    "PAKISTAN": ("pakistan", "pakistani", "islamabad", "karachi"),
    "INDIA": ("india", "indian", "new delhi", "delhi", "mumbai"),
    "BANGLADESH": ("bangladesh", "bangladeshi", "dhaka"),
    "SRI LANKA": ("sri lanka", "sri lankan", "colombo"),
    "NEPAL": ("nepal", "nepali", "kathmandu"),
    "MYANMAR": ("myanmar", "burma", "burmese", "naypyidaw", "yangon"),
    "THAILAND": ("thailand", "thai", "bangkok"),
    "VIETNAM": ("vietnam", "vietnamese", "hanoi"),
    "CAMBODIA": ("cambodia", "cambodian", "phnom penh"),
    "PHILIPPINES": ("philippines", "filipino", "manila"),
    "INDONESIA": ("indonesia", "indonesian", "jakarta"),
    "MALAYSIA": ("malaysia", "malaysian", "kuala lumpur"),
    "SINGAPORE": ("singapore", "singaporean"),
    "JAPAN": ("japan", "japanese", "tokyo"),
    "SOUTH KOREA": ("south korea", "seoul", "south korean"),
    "NORTH KOREA": ("north korea", "pyongyang", "north korean", "dprk"),
    "TAIWAN": ("taiwan", "taiwanese", "taipei"),
    "AUSTRALIA": ("australia", "australian", "canberra", "sydney"),
    "NEW ZEALAND": ("new zealand", "wellington", "auckland"),
    "CANADA": ("canada", "canadian", "ottawa", "toronto"),
    "MEXICO": ("mexico", "mexican", "mexico city"),
    "BRAZIL": ("brazil", "brazilian", "brasilia", "sao paulo"),
    "ARGENTINA": ("argentina", "argentine", "buenos aires"),
    "CHILE": ("chile", "chilean", "santiago"),
    "COLOMBIA": ("colombia", "colombian", "bogota"),
    "VENEZUELA": ("venezuela", "venezuelan", "caracas"),
    "PERU": ("peru", "peruvian", "lima"),
    "BOLIVIA": ("bolivia", "bolivian", "la paz"),
    "CUBA": ("cuba", "cuban", "havana"),
    "HAITI": ("haiti", "haitian", "port-au-prince"),
    "NIGERIA": ("nigeria", "nigerian", "abuja", "lagos"),
    "SOUTH AFRICA": ("south africa", "south african", "pretoria", "johannesburg", "cape town"),
    "KENYA": ("kenya", "kenyan", "nairobi"),
    "ETHIOPIA": ("ethiopia", "ethiopian", "addis ababa"),
    "SOMALIA": ("somalia", "somali", "mogadishu", "al-shabaab"),
    "SUDAN": ("sudan", "sudanese", "khartoum", "darfur"),
    "SOUTH SUDAN": ("south sudan", "juba"),
    "LIBYA": ("libya", "libyan", "tripoli"),
    "ALGERIA": ("algeria", "algerian", "algiers"),
    "MOROCCO": ("morocco", "moroccan", "rabat"),
    "TUNISIA": ("tunisia", "tunisian", "tunis"),
    "MALI": ("mali", "malian", "bamako"),
    "NIGER": ("niger", "nigerien", "niamey"),
    "CHAD": ("chad", "chadian", "n'djamena"),
    "DR CONGO": ("dr congo", "drc", "democratic republic of congo", "kinshasa", "congolese"),
    "GHANA": ("ghana", "ghanaian", "accra"),
    "ZIMBABWE": ("zimbabwe", "zimbabwean", "harare"),
    "MOZAMBIQUE": ("mozambique", "mozambican", "maputo"),
    "UGANDA": ("uganda", "ugandan", "kampala"),
    "RWANDA": ("rwanda", "rwandan", "kigali"),
    "EUROPEAN UNION": ("european union", "eu commission", "brussels summit"),
    "NATO": ("nato", "north atlantic treaty"),
    "UNITED NATIONS": ("united nations", "un security council", "unhcr", "unicef", "who "),
}

# Precompiled word-boundary matchers, longest surface first so "south korea"
# wins over "korea" and "south sudan" over "sudan".
_PATTERNS: list[tuple[str, re.Pattern]] = sorted(
    ((canon, re.compile(r"(?<![a-z])" + re.escape(surface) + r"(?![a-z])", re.I))
     for canon, surfaces in COUNTRY_LEXICON.items() for surface in surfaces),
    key=lambda kv: -len(kv[1].pattern),
)

# GDELT actor slots that are CAMEO roles rather than named entities.
_ROLE_NOISE = {
    "UNKNOWN", "POLICE", "GOVERNMENT", "PRESIDENT", "COMPANY", "SCHOOL",
    "MILITARY", "CITIZEN", "OFFICIALS", "AUTHORITIES", "COMPANIES", "MEDIA",
    "COURT", "LAWMAKER", "LEGISLATOR", "PROTESTER", "REBEL", "MAN", "WOMAN",
    "STUDENT", "WORKER", "RESIDENT", "OFFICIAL", "JOURNALIST", "DRIVER",
}


def countries_in(text: str) -> set[str]:
    """Canonical countries mentioned in free text.

    Matches are claimed longest-surface-first and consumed spans are recorded,
    so "South Sudan" does not also register SUDAN, and "South Korea" does not
    register KOREA-adjacent neighbours. A genuine mention of both still yields
    both, because they occupy different spans.
    """
    found: set[str] = set()
    claimed: list[tuple[int, int]] = []
    for canon, pattern in _PATTERNS:
        for m in pattern.finditer(text):
            if any(m.start() >= a and m.end() <= b for a, b in claimed):
                continue          # inside a longer name already matched
            claimed.append((m.start(), m.end()))
            found.add(canon)
    return found


def extract(uid: str, source: str, title: str, country: str | None,
            raw: dict) -> Iterator[tuple[str, str, str]]:
    """Yield (uid, entity, kind) triples for one event."""
    seen: set[tuple[str, str]] = set()

    def emit(entity: str, kind: str):
        key = (entity, kind)
        if entity and key not in seen:
            seen.add(key)
            return (uid, entity, kind)
        return None

    for canon in countries_in(title):
        row = emit(canon, "country")
        if row:
            yield row

    if source == "gdelt":
        for slot in ("actor1", "actor2"):
            name = (raw.get(slot) or "").strip().upper()
            if not name or name in _ROLE_NOISE or len(name) < 3:
                continue
            row = emit(name, "actor")
            if row:
                yield row
    elif source == "rss":
        feed = raw.get("feed")
        if feed:
            row = emit(str(feed), "outlet")
            if row:
                yield row


def extract_rows(rows: Iterable[tuple]) -> Iterator[tuple[str, str, str]]:
    """rows: (uid, source, title, country, raw_json)."""
    for uid, source, title, country, raw_json in rows:
        try:
            raw = json.loads(raw_json) if raw_json else {}
        except (ValueError, TypeError):
            raw = {}
        yield from extract(uid, source, title, country, raw)
