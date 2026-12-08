import json
from datetime import datetime, timezone

from database import fetch_all, fetch_one, get_db

_COMPANY_STORIES = [
    ("Earnings beat expectations", "reported quarterly results above analyst expectations"),
    ("Product investment expands", "announced a new investment program focused on product development"),
    ("Supply chain outlook improves", "reported improved supply availability across key operations"),
    ("Leadership outlines growth plan", "outlined a long-term operating plan at an investor briefing"),
    ("Quarterly outlook is cautious", "issued a cautious outlook while reviewing near-term operating costs"),
    ("Regulatory review announced", "said it is responding to a newly announced regulatory review"),
    ("Capital spending increases", "announced higher planned capital spending for the coming year"),
    ("Shareholder update released", "provided an update on its capital allocation priorities"),
]
_MACRO_STORIES = [
    ("Inflation reading cools", "A fictional economic update described easing price pressures in several sectors."),
    ("Rate outlook remains steady", "A fictional policy briefing pointed to a steady near-term interest-rate outlook."),
    ("Global trade uncertainty rises", "A fictional geopolitical bulletin described renewed uncertainty for global trade."),
    ("Consumer activity strengthens", "A fictional economic survey reported firmer consumer activity."),
    ("Bond market awaits data", "A fictional market briefing said bond investors are watching upcoming economic data."),
    ("Energy outlook shifts", "A fictional industry report described changing expectations for energy demand."),
    ("Market volatility eases", "A fictional market summary noted calmer conditions across several asset classes."),
    ("Economic outlook turns mixed", "A fictional economic assessment described diverging signals across industries."),
]
_SENTIMENTS = ("positive", "positive", "positive", "neutral", "negative", "negative", "neutral", "positive")
_IMPACTS = ("low", "medium", "high")


def generate_daily_news(day):
    assets = fetch_all("SELECT symbol, name, category, industry FROM assets WHERE active=1 ORDER BY symbol")
    if not assets:
        return []
    company_asset = assets[(day * 3) % len(assets)]
    company_index = day % len(_COMPANY_STORIES)
    headline, detail = _COMPANY_STORIES[company_index]
    sentiment = _SENTIMENTS[company_index]
    impact = _IMPACTS[(day + 1) % len(_IMPACTS)]
    compatible_macro_indices = [
        index for index in range(len(_MACRO_STORIES))
        if _SENTIMENTS[(index + 2) % len(_SENTIMENTS)] == sentiment
    ]
    macro_index = compatible_macro_indices[(day * 3) % len(compatible_macro_indices)]
    macro_headline, macro_body = _MACRO_STORIES[macro_index]
    macro_sentiment = sentiment
    now = datetime.now(timezone.utc).isoformat()
    stories = [
        {
            "headline": f"{company_asset['name']}: {headline}",
            "body": (f"SIMULATED NEWS — In this fictional market scenario, {company_asset['name']} "
                     f"({company_asset['symbol']}) {detail}. This scenario is not a real-world report."),
            "sentiment": sentiment,
            "impact_level": impact,
            "category": company_asset["industry"],
            "symbols": [company_asset["symbol"]],
            "event_key": f"sim-day-{day}-company",
        },
        {
            "headline": f"Market briefing: {macro_headline}",
            "body": f"SIMULATED NEWS — {macro_body} This scenario is fictional and not a real-world report.",
            "sentiment": macro_sentiment,
            "impact_level": "medium",
            "category": "Economy",
            "symbols": [a["symbol"] for a in assets],
            "event_key": f"sim-day-{day}-macro",
        },
    ]
    with get_db() as db:
        for story in stories:
            db.execute(
                """INSERT OR IGNORE INTO news
                   (headline, body, timestamp, sentiment, impact_level, category, affected_symbols, event_key)
                   VALUES(?, ?, ?, ?, ?, ?, ?, ?)""",
                (story["headline"], story["body"], now, story["sentiment"], story["impact_level"],
                 story["category"], json.dumps(story["symbols"]), story["event_key"]),
            )
    return stories


def ensure_daily_news(day):
    existing = fetch_one("SELECT id FROM news WHERE event_key=?", (f"sim-day-{day}-company",))
    if not existing:
        generate_daily_news(day)


def list_news(limit=50, category=None, sentiment=None, query=None, company=None):
    conditions = []
    parameters = []
    if category:
        conditions.append("category=?")
        parameters.append(category)
    if sentiment in ("positive", "negative", "neutral"):
        conditions.append("sentiment=?")
        parameters.append(sentiment)
    if company:
        conditions.append("affected_symbols LIKE ?")
        parameters.append(f'%"{company.upper()}"%')
    if query:
        conditions.append("(headline LIKE ? OR body LIKE ? OR affected_symbols LIKE ?)")
        search = f"%{query}%"
        parameters.extend((search, search, search))
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    parameters.append(limit)
    rows = fetch_all(
        f"SELECT * FROM news {where} ORDER BY timestamp DESC, id DESC LIMIT ?",
        parameters,
    )
    for row in rows:
        row["affected_symbols"] = json.loads(row["affected_symbols"])
        row["label"] = "SIMULATED NEWS"
    return rows


def news_impacts():
    rows = fetch_all(
        """SELECT sentiment, impact_level, affected_symbols FROM news
           WHERE timestamp>=? ORDER BY timestamp DESC""",
        (datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat(),),
    )
    for row in rows:
        row["affected_symbols"] = json.loads(row["affected_symbols"])
    return rows