"""Match daily expressway prices only to unambiguous, directional fuel pins."""

import csv
import re
import unicodedata
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

if __package__:
    from . import fuel, stations
else:
    import fuel
    import stations


class HighwayPrices(HTMLParser):
    grades = {"レギュラー": "Regular", "ハイオク": "Premium", "軽油": "Diesel"}

    def __init__(self, points):
        super().__init__()
        self.points = points
        self.rows = []
        self.in_row = False
        self.road = ""
        self.field = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "tr":
            self.in_row = True
            self.prices = {}
            self.area = self.brand = self.day = ""
        if tag == "h2" or (self.in_row and tag in ("th", "p")):
            self.field = tag
            self.text = ""
        if self.in_row and tag == "img" and not self.brand:
            self.brand = attrs.get("alt", "")

    def handle_data(self, data):
        if self.field:
            self.text += data

    def handle_endtag(self, tag):
        if self.field == tag:
            self.field = None
            text = unicodedata.normalize("NFKC", self.text).strip()
            if tag == "h2":
                self.road = text
            elif tag == "th":
                self.area = text.replace(" ", "")
            elif match := re.fullmatch(
                r"(レギュラー|ハイオク|軽油)([0-9]+)円", text
            ):
                self.prices[self.grades[match[1]]] = match[2]
            elif match := re.search(r"(\d{4}/\d{1,2}/\d{1,2})現在", text):
                self.day = match[1]
        if tag != "tr" or not self.in_row:
            return
        self.in_row = False
        if self.area not in self.points or not self.day:
            return
        point = self.points[self.area]
        for grade, price in self.prices.items():
            try:
                self.rows.append(
                    stations.report(
                        name=f"{self.brand} {self.area}",
                        address=self.road,
                        region="",
                        lat=point["lat"],
                        lng=point["lng"],
                        price=price,
                        currency="JPY",
                        unit="L",
                        grade=grade,
                        observed=datetime.strptime(self.day, "%Y/%m/%d")
                        .date()
                        .isoformat(),
                    )
                )
            except stations.BAD_ROW:
                continue


def highway_reports(html):
    path = Path(__file__).parent / "static" / "japan-pumps.csv"
    with path.open(encoding="utf-8", newline="") as file:
        parser = HighwayPrices(
            {row["area"]: row for row in csv.DictReader(file)}
        )
    parser.feed(html)
    parser.close()
    return parser.rows


highways = fuel.Feed(
    "https://highwaygs.jp/search/", highway_reports, 6 * 60 * 60, text=True
)
