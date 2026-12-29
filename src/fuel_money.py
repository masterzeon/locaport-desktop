"""Local forecourt conventions and on-demand fiat reference rates."""

from datetime import UTC, date, datetime

import pycountry
import requests

if __package__:
    from . import fuel
else:
    import fuel


# Country conventions for station markets. Other markets (including CSVs)
# retain the feed's currency and unit if no local convention is known.
EURO = "AT BE BG HR CY EE FI FR DE GR IE IT LV LT LU MT NL PT SK SI ES"
CURRENCIES = {
    **dict.fromkeys(EURO.split(), "EUR"),
    "AU": "AUD",
    "CA": "CAD",
    "CH": "CHF",
    "CZ": "CZK",
    "DK": "DKK",
    "GB": "GBP",
    "HU": "HUF",
    "IS": "ISK",
    "JP": "JPY",
    "LI": "CHF",
    "MD": "MDL",
    "MX": "MXN",
    "NO": "NOK",
    "NZ": "NZD",
    "PL": "PLN",
    "RO": "RON",
    "RS": "RSD",
    "SE": "SEK",
    "TW": "TWD",
    "US": "USD",
}


def reference_rates(payload):
    ratios = {"USD": 1}
    days = {}
    for entry in payload:
        try:
            code = entry["quote"]
            if (
                entry["base"] != "USD"
                or code == "USD"
                or not pycountry.currencies.get(alpha_3=code)
                or not fuel.positive(entry["rate"])
            ):
                continue
            days[code] = date.fromisoformat(entry["date"]).isoformat()
            ratios[code] = entry["rate"]
        except (TypeError, AttributeError, KeyError, ValueError):
            continue
    return {"rates": ratios, "dates": days} if days else {}


def live_rates(payload):
    if payload.get("success") is not True or payload["base"] != "USD":
        return {}
    stamp = datetime.fromisoformat(payload["date"])
    if not stamp.tzinfo:
        return {}
    rates = {
        code: value
        for code, value in payload["rates"].items()
        if len(code) == 3
        and pycountry.currencies.get(alpha_3=code)
        and fuel.positive(value)
    }
    rates["USD"] = 1
    if len(rates) < 2:
        return {}
    return {
        "rates": rates,
        "source": "fxRatesAPI",
        "asOf": stamp.astimezone(UTC).isoformat(timespec="seconds"),
    }


class Exchange:
    """Retrieve one consistent snapshot for the current comparison only."""

    def get(self):
        for url, parse in (
            (
                "https://api.fxratesapi.com/latest?base=USD&resolution=1m",
                live_rates,
            ),
            ("https://api.frankfurter.dev/v2/rates?base=USD", reference_rates),
        ):
            try:
                data = parse(fuel.fetch(url, timeout=4, limit=1 << 20))
                if data:
                    if parse is reference_rates:
                        data["source"] = "Frankfurter"
                    return data
            except (
                requests.RequestException,
                ValueError,
                TypeError,
                AttributeError,
                KeyError,
                OverflowError,
            ):
                continue
        return {}


exchange = Exchange()


def local_price(row, country, rates):
    """Keep the reported currency if a necessary rate is missing."""
    unit = row["unit"]
    price = row["price"]
    if country in CURRENCIES and unit in ("L", "US gal", "imp gal"):
        litres = {"L": 1, "US gal": 3.785411784, "imp gal": 4.54609}
        target = "US gal" if country == "US" else "L"
        if unit != target:
            price = price * litres[target] / litres[unit]
            unit = target
    source = row["currency"]
    target = CURRENCIES.get(country, source)
    if target != source and target in rates and source in rates:
        return {
            "price": price * rates[target] / rates[source],
            "unit": unit,
            "currency": target,
            "converted": True,
        }
    return {"price": price, "unit": unit, "currency": source}
