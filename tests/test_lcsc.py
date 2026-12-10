from unittest.mock import patch

from boarddiff.lcsc import fetch_part


def test_fetch_offline_returns_none(tmp_path):
    with patch("boarddiff.lcsc.requests.get", side_effect=ConnectionError):
        assert fetch_part("C25804", tmp_path) is None
