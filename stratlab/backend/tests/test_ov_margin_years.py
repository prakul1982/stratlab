"""ov252: a part's margin year by year, over real past years as the company pages show them (each year its own margin, India and US): the line is the
companies' operating profit over their revenue in that year, worked out again here."""
import pytest

from app.theme_engine.contracts import FigureValue, Period
from app.theme_engine.model.aggregates import margin_series

CEMENT = {     # ₹ crore and %, as on the companies' pages; two of them changed their year end (Dec 2021, then fifteen months to Mar 2023)
    "ACC": [("Dec 2021", 16152, 18.6), ("Mar 2023 15m", 22210, 8.7), ("Mar 2024", 19959, 15.3), ("Mar 2025", 21762, 14.1), ("Mar 2026", 25962, 11.4)],
    "AMBUJACEM": [("Dec 2021", 28965, 21.4), ("Mar 2023 15m", 38937, 13.2), ("Mar 2024", 33160, 19.3), ("Mar 2025", 35336, 16.9), ("Mar 2026", 40656, 16.2)],
    "SHREECEM": [("Mar 2022", 15010, 24.7), ("Mar 2023", 17852, 16.6), ("Mar 2024", 20404, 22.1), ("Mar 2025", 19283, 20.4), ("Mar 2026", 20943, 22.1)],
    "EICHERMOT": [("Mar 2022", 10298, 21.1), ("Mar 2023", 14442, 23.9), ("Mar 2024", 16536, 26.2), ("Mar 2025", 18870, 25.0), ("Mar 2026", 23408, 24.7)],
    "TVSMOTOR": [("Mar 2022", 24355, 11.3), ("Mar 2023", 31974, 12.6), ("Mar 2024", 38779, 14.0), ("Mar 2025", 44089, 14.9), ("Mar 2026", 56070, 14.9)]}
CHIPS = {      # $ million and %; years that end in January, August, October and December
    "NVDA": [("Jan 2022", 26914, 41.7), ("Jan 2023", 26974, 21.4), ("Jan 2024", 60922, 56.6), ("Jan 2025", 130497, 63.8), ("Jan 2026", 215938, 61.7)],
    "AMD": [("Dec 2021", 16434, 24.7), ("Dec 2022", 23601, 23.0), ("Dec 2023", 22680, 17.0), ("Dec 2024", 25785, 19.3), ("Dec 2025", 34639, 19.3)],
    "INTC": [("Dec 2021", 79024, 39.5), ("Dec 2022", 63054, 24.4), ("Dec 2023", 54228, 17.9), ("Dec 2024", 53101, -0.6), ("Dec 2025", 52853, 18.0)],
    "TXN": [("Dec 2021", 18344, 54.0), ("Dec 2022", 20028, 55.5), ("Dec 2023", 17519, 48.9), ("Dec 2024", 15641, 45.0), ("Dec 2025", 17682, 45.4)],
    "NEM": [("Dec 2021", 12222, 29.3), ("Dec 2022", 11915, 20.0), ("Dec 2023", 11812, 3.5), ("Dec 2024", 18682, 38.0), ("Dec 2025", 22669, 59.5)]}


@pytest.mark.parametrize("rows", [CEMENT, CHIPS])
def test_each_year_has_its_own_margin(rows):
    fv = lambda key, y, v: FigureValue(key=key, value=v, period=Period(label=y))        # noqa: E731
    s = margin_series("theme", "ebitda", {k: [fv("sales", y, a) for y, a, _ in v] for k, v in rows.items()},
                      {k: [fv("ebitda", y, m) for y, _, m in v] for k, v in rows.items()})
    assert s.n == 5 and len(s.points) == 5
    for i, p in enumerate(s.points):
        year = [v[i] for v in rows.values()]
        assert p.value == pytest.approx(sum(a * m for _, a, m in year) / sum(a for _, a, _ in year), abs=0.051), p.label
    assert len({p.value for p in s.points}) == 5                                        # never the newest margin repeated
