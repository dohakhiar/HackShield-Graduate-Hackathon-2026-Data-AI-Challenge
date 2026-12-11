"""Document extraction across quote layouts seen in the evaluation splits."""
import pytest

from vericlaim.agents.document_agent import AMOUNT_RE, DATE_RE, _iso, _parse_amount
from vericlaim.text_utils import areas_in


@pytest.mark.parametrize("line,expected", [
    ("Montant total TTC: 1850 EUR", 1850.0),
    ("Total TTC : 2 340,50 EUR", 2340.5),
    ("Amount due: EUR 2,340.50", 2340.5),
    ("Grand total: 2340.50 EUR", 2340.5),
])
def test_amount_formats(line, expected):
    assert _parse_amount(AMOUNT_RE.search(line).group(2)) == expected


@pytest.mark.parametrize("line", [
    "Date du devis: 2026-11-18", "Date : 18/11/2026", "Issued on Nov 18, 2026", "Emis le 18 novembre 2026",
])
def test_date_formats(line):
    assert _iso(DATE_RE.search(line).group(2)) == "2026-11-18"


@pytest.mark.parametrize("text,area", [
    ("A truck reversed into my tailgate.", "rear"),
    ("LH front door + LH fender", "side"),
    ("Front impact at low speed.", "front"),
])
def test_vehicle_areas(text, area):
    assert area in areas_in(text)


def test_back_as_adverb_is_not_a_vehicle_area():
    assert "rear" not in areas_in("Car was a total wreck when I came back.")
