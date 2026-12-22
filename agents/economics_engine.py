# Economic logic only — NO hardcoded tickers
# Tickers are discovered dynamically via search

COMMODITY_LOGIC = {
    "Crude Oil":  {"producers": "oil and gas upstream companies",  "consumers": "airlines, shipping, petrochemical companies"},
    "Coal":       {"producers": "coal mining companies",           "consumers": "electricity-intensive manufacturers"},
    "CPO":        {"producers": "palm oil plantation companies",   "consumers": "consumer goods and food manufacturers who use palm oil as raw material"},
    "Nickel":     {"producers": "nickel mining companies",        "consumers": "EV battery and stainless steel manufacturers"},
    "Natural Gas": {"producers": "gas upstream companies",        "consumers": "fertilizer and utility companies"},
    "Gold":       {"producers": "gold mining companies",          "consumers": "jewelry manufacturers"},
    "Copper":     {"producers": "copper and base-metal mining companies", "consumers": "cable, electronics, and construction manufacturers"},
}

SECTOR_LOGIC = {
    "toll_road": "Toll road operators earn from toll fees only — NOT affected by fuel costs. Higher commodity logistics traffic is bullish.",
    "aviation":  "Airlines are directly fuel-sensitive — rising oil = rising avtur costs = margin compression = bearish.",
    "banking":   "Rate hike = short-term bullish for banks (wider NIM). Long-term risk if loan growth slows.",
    "property":  "Rate hike = bearish. Higher mortgage rates reduce demand.",
    "consumer_goods": "Rupiah depreciation increases raw material import costs (wheat, sugar, milk) -> margin compression if unable to pass through prices.",
    "pharmaceutical": "90%+ active pharmaceutical ingredients (API) imported in USD -> Rupiah weakness directly compresses gross margin.",
}

RUPIAH_LOGIC = {
    "weaken": [
        "Exporters (earn USD, convert to more IDR): BULLISH (Coal, CPO, Metals)",
        "Importers (pay USD, cost increases in IDR): BEARISH",
        "Companies with USD-denominated debt: BEARISH (debt burden rises in IDR)",
        "Pharmaceuticals (90%+ API imported in USD): BEARISH (gross margin compression)",
        "Poultry & Animal Feed (imported corn/soybean meal): BEARISH (higher feed production costs)",
        "Domestic purchasing power for imported goods: DECREASES — NOT increases",
    ],
    "strengthen": [
        "Exporters (earn USD, convert to less IDR): BEARISH",
        "Importers: BULLISH (imported goods cheaper in IDR)",
        "Companies with USD debt: BULLISH (debt burden decreases)",
        "Consumer & Pharmaceutical: BULLISH (lower imported raw material costs)",
    ]
}


from agents.web_agent import search_multiple

def get_affected_stocks(
    commodity: str,
    direction: str,
    current_date: str,
    search_days: int = 2,
) -> str:
    """Dynamically search for IDX stocks affected by this commodity move."""
    dir_word_id = "naik" if direction == "up" else "turun"
    dir_word_en = "rise" if direction == "up" else "fall"

    print(f"  [economics] searching affected stocks: {commodity} {dir_word_en}")

    queries = {
        "id": f"saham IDX BEI terdampak harga {commodity} {dir_word_id} {current_date}",
        "en": f"IDX Indonesia stocks affected {commodity} price {dir_word_en} {current_date}"
    }
    results = search_multiple(queries, days=search_days)
    return f"{results['id']}\n{results['en']}"


def build_economics_context(
    commodity_changes: dict,
    rupiah_change: float = None,
    rate_direction: str = None,
    current_date: str = "",
    search_days: int = 2,
) -> str:
    """
    Build pre-computed economic impact context with dynamic stock discovery.
    LLM receives: correct economic direction + search-discovered affected stocks.
    """
    lines = ["\n## Pre-Computed Economic Impacts\n"]
    lines.append("INSTRUCTION: Use the economic logic below as ground truth.")
    lines.append("Use the search results to identify WHICH specific IDX stocks are affected.")
    lines.append("Do NOT override the economic direction stated here.\n")

    for commodity, pct_change in commodity_changes.items():
        if pct_change is None:
            lines.append(f"### {commodity}: commodity {commodity} data unavailable\n")
            continue
        if commodity not in COMMODITY_LOGIC or abs(pct_change) < 0.1:
            continue

        logic = COMMODITY_LOGIC[commodity]
        direction = "up" if pct_change > 0 else "down"
        sign = "+" if pct_change > 0 else ""

        lines.append(f"### {commodity} {sign}{pct_change:.2f}%:")

        if pct_change > 0:
            lines.append(f"  → {logic['producers']}: BULLISH (revenue increases)")
            lines.append(f"  → {logic['consumers']}: BEARISH (input costs rise, margins compress)")
            if commodity in ["Crude Oil", "Brent Crude"] and pct_change >= 2.0:
                lines.append("  → Macro Net Importer Warning: Crude spike >=2% elevates fiscal deficit & inflation concerns -> Banking & Consumer sectors face indirect margin caution.")
        else:
            lines.append(f"  → {logic['producers']}: BEARISH (revenue decreases)")
            lines.append(f"  → {logic['consumers']}: BULLISH (input costs fall, margins improve)")

        affected = get_affected_stocks(commodity, direction, current_date, search_days=search_days)
        lines.append(f"  Search results for affected IDX stocks:\n{affected[:500]}\n")

    if rupiah_change is not None and abs(rupiah_change) > 0.05:
        direction = "weaken" if rupiah_change < 0 else "strengthen"
        lines.append(f"\n### Rupiah {'weakened' if rupiah_change < 0 else 'strengthened'} {abs(rupiah_change):.2f}%:")
        for point in RUPIAH_LOGIC[direction]:
            lines.append(f"  → {point}")

    if rate_direction:
        rd = rate_direction.lower()
        lines.append(f"\n### Interest Rate {rate_direction.title()}:")
        if rd in ["hike", "raise", "increase"]:
            lines.append("  → Banks: BULLISH short-term (wider NIM)")
            lines.append("  → Property: BEARISH (higher mortgage costs)")
            lines.append("  → Infrastructure: BEARISH (higher project financing costs)")
            lines.append("  → Rupiah: BULLISH (rate hike attracts foreign inflows)")
        elif rd in ["cut", "lower", "decrease"]:
            lines.append("  → Banks: BEARISH short-term (NIM compression)")
            lines.append("  → Property: BULLISH (cheaper mortgages stimulating demand)")
            lines.append("  → Infrastructure: BULLISH (lower capital expenditure financing costs)")
            lines.append("  → Rupiah: CAUTION (narrower yield spread against USD)")
        else:  # hold / maintain / pause / neutral
            lines.append("  → Banks: NEUTRAL/STABLE (predictable NIM & deposit costs)")
            lines.append("  → Property: NEUTRAL (stable mortgage rates)")
            lines.append("  → Macro: STABLE (policy continuity supporting economic certainty)")

    lines.append("\n### Sector Behavior Rules:")
    for sector, rule in SECTOR_LOGIC.items():
        lines.append(f"  → {sector}: {rule}")

    return "\n".join(lines)
