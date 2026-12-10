from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("requests")

from boarddiff.lcsc import fetch_part


def test_fetch_offline_returns_none(tmp_path):
    with patch("boarddiff.lcsc.requests.get", side_effect=ConnectionError):
        assert fetch_part("C25804", tmp_path) is None


def test_fetch_success_parses_result(tmp_path):
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.json.return_value = {
        "code": 200,
        "result": {
            "productNameEn": "RES 10kΩ ±1% 100mW 0603",
            "productModel": "0603WAF1002T5E",
            "encapStandard": "0603",
            "stockNumber": 9567200,
            "productPriceList": [
                {"ladder": 100, "productPrice": "0.0017", "usdPrice": 0.0017}
            ],
        },
    }
    with patch("boarddiff.lcsc.requests.get", return_value=response):
        part = fetch_part("C25804", tmp_path)

    assert part is not None
    assert part.lcsc == "C25804"
    assert part.name == "RES 10kΩ ±1% 100mW 0603"
    assert part.package == "0603"
    assert part.in_stock is True
    assert part.price == pytest.approx(0.0017)


def test_fetch_missing_result_returns_none(tmp_path):
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.json.return_value = {"code": 404, "msg": "unavailable", "result": None}
    with patch("boarddiff.lcsc.requests.get", return_value=response):
        assert fetch_part("C25804", tmp_path) is None
