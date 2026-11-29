import unittest
from unittest.mock import patch

from agents.economics_engine import build_economics_context
from data_sources.market_data import (
    fetch_ihsg_snapshot,
    fetch_usdidr_snapshot,
    fetch_yfinance_commodity,
    format_commodity_snapshot,
    format_ihsg_snapshot,
)


class Phase1NoFabricatedDataTests(unittest.TestCase):
    @patch("data_sources.market_data.requests.get", side_effect=Exception("Network error"))
    @patch("data_sources.market_data.yf.Ticker", side_effect=Exception("yfinance down"))
    @patch("agents.web_agent.search_web", side_effect=Exception("Search down"))
    def test_fetch_usdidr_snapshot_all_fail_returns_none(self, mock_web, mock_yf, mock_req):
        res = fetch_usdidr_snapshot()
        self.assertIsNone(res.get("usdidr"))
        self.assertIsNone(res.get("usdidr_change_pct"))
        self.assertEqual(res.get("rupiah_signal"), "Unavailable")
        self.assertIn("error", res)

    @patch("data_sources.market_data.requests.get", side_effect=Exception("Network error"))
    @patch("data_sources.market_data.yf.Ticker", side_effect=Exception("yfinance down"))
    def test_fetch_yfinance_commodity_failure_returns_none(self, mock_yf, mock_req):
        res = fetch_yfinance_commodity("Crude Oil", "CL=F")
        self.assertIsNone(res.get("price"))
        self.assertIsNone(res.get("change_pct"))
        self.assertIsNone(res.get("previous_close"))
        self.assertEqual(res.get("signal"), "Unavailable")
        self.assertIn("error", res)

    def test_format_commodity_snapshot_with_none_values(self):
        # price is None
        formatted_none = format_commodity_snapshot({"name": "Crude Oil", "price": None})
        self.assertEqual(formatted_none, "- **Crude Oil**: unavailable")

        # change_pct is None
        formatted_no_change = format_commodity_snapshot({"name": "Brent Crude", "price": 85.5, "change_pct": None})
        self.assertIn("change unavailable", formatted_no_change)
        self.assertNotIn("0.00%", formatted_no_change)

    def test_format_ihsg_snapshot_with_none_values(self):
        # error / missing close
        formatted_err = format_ihsg_snapshot({"error": "IHSG data unavailable", "ihsg_close": None})
        self.assertIn("IHSG data unavailable", formatted_err)

        # change_pct is None
        formatted_no_change = format_ihsg_snapshot({
            "ihsg_close": 7500.0,
            "ihsg_change_pct": None,
            "ihsg_open": 7480.0,
            "ihsg_high": 7510.0,
            "ihsg_low": 7470.0,
        })
        self.assertIn("change unavailable", formatted_no_change)
        self.assertNotIn("0.00%", formatted_no_change)

        # web fallback confidence flag
        formatted_fallback = format_ihsg_snapshot({
            "ihsg_close": 7500.0,
            "ihsg_change_pct": 0.5,
            "source": "web_fallback",
            "confidence": "low",
        })
        self.assertIn("web_fallback - low confidence", formatted_fallback)

    @patch("data_sources.market_data.requests.get", side_effect=Exception("Yahoo down"))
    @patch("data_sources.market_data.yf.Ticker", side_effect=Exception("yfinance down"))
    @patch("agents.web_agent.search_web", return_value="IHSG hari ini ditutup di level 7.350 menguat 0.45%")
    def test_fetch_ihsg_snapshot_web_fallback_flagged(self, mock_web, mock_yf, mock_req):
        res = fetch_ihsg_snapshot()
        self.assertEqual(res.get("source"), "web_fallback")
        self.assertEqual(res.get("confidence"), "low")
        self.assertEqual(res.get("ihsg_close"), 7350.0)
        self.assertEqual(res.get("ihsg_signal"), "Bullish")

    def test_build_economics_context_handles_none_change(self):
        context = build_economics_context(
            commodity_changes={"Crude Oil": None, "Natural Gas": 2.5},
            current_date="8 Oktober 2026",
            search_days=1,
        )
        self.assertIn("Crude Oil: commodity Crude Oil data unavailable", context)
        self.assertNotIn("Crude Oil +0.00%", context)

    @patch("data_sources.market_data.requests.get", side_effect=Exception("Yahoo down"))
    @patch("data_sources.market_data.yf.Ticker", side_effect=Exception("yfinance down"))
    @patch("agents.web_agent.search_web", return_value="Harga saham ABCD berada di level 450 menguat 28.5% hari ini. Sementara IHSG berada di level 99999.")
    def test_fetch_ihsg_snapshot_web_fallback_rejects_out_of_bounds_and_non_ihsg(self, mock_web, mock_yf, mock_req):
        res = fetch_ihsg_snapshot()
        self.assertIsNone(res.get("ihsg_close"))
        self.assertEqual(res.get("source"), "unavailable")

    @patch("data_sources.market_data.requests.get", side_effect=Exception("Yahoo down"))
    @patch("data_sources.market_data.yf.Ticker", side_effect=Exception("yfinance down"))
    @patch("agents.web_agent.search_web", return_value="Transaksi saham hari ini mencapai Rp 500 miliar. Kurs rupiah tercatat Rp 450 per saham.")
    def test_fetch_usdidr_snapshot_web_fallback_rejects_miliar_and_out_of_bounds(self, mock_web, mock_yf, mock_req):
        res = fetch_usdidr_snapshot()
        self.assertIsNone(res.get("usdidr"))
        self.assertEqual(res.get("source"), "unavailable")

    @patch("data_sources.market_data.requests.get")
    def test_fetch_yfinance_commodity_uses_1day_close_not_chart_previous_close(self, mock_get):
        from unittest.mock import MagicMock
        from datetime import datetime
        from core.time import JAKARTA_TZ

        ts_20 = int(datetime(2026, 10, 20, 11, 0, tzinfo=JAKARTA_TZ).timestamp())
        ts_21 = int(datetime(2026, 10, 21, 11, 0, tzinfo=JAKARTA_TZ).timestamp())
        ts_22 = int(datetime(2026, 10, 22, 11, 0, tzinfo=JAKARTA_TZ).timestamp())
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        # chartPreviousClose=80.0 is 5 days stale; true 1-day close-to-close on 2026-10-21 is 100.0 -> 102.0 (+2.0%)
        mock_resp.json.return_value = {
            "chart": {
                "result": [
                    {
                        "meta": {"regularMarketPrice": 105.0, "chartPreviousClose": 80.0},
                        "timestamp": [ts_20, ts_21, ts_22],
                        "indicators": {"quote": [{"close": [100.0, 102.0, 105.0]}]},
                    }
                ]
            }
        }
        mock_get.return_value = mock_resp

        res_target = fetch_yfinance_commodity("Crude Oil (WTI)", "CL=F", target_date="2026-10-21")
        self.assertEqual(res_target["price"], 102.0)
        self.assertEqual(res_target["previous_close"], 100.0)
        self.assertEqual(res_target["change_pct"], 2.0)
        self.assertEqual(res_target["candle_date"], "2026-10-21")

        # Live fetch (target_date=None) also uses 102.0 -> 105.0 (+2.94%), NOT 80.0 -> 105.0 (+31.25%)
        res_live = fetch_yfinance_commodity("Crude Oil (WTI)", "CL=F")
        self.assertEqual(res_live["price"], 105.0)
        self.assertEqual(res_live["previous_close"], 102.0)
        self.assertAlmostEqual(res_live["change_pct"], 2.94, places=2)

    @patch("data_sources.market_data.yf.Ticker")
    @patch("data_sources.market_data.requests.get")
    def test_fetch_usdidr_snapshot_respects_target_date_strictly(self, mock_get, mock_ticker):
        from unittest.mock import MagicMock
        from datetime import datetime
        from core.time import JAKARTA_TZ

        ts_21 = int(datetime(2026, 10, 21, 9, 0, tzinfo=JAKARTA_TZ).timestamp())
        ts_22 = int(datetime(2026, 10, 22, 9, 0, tzinfo=JAKARTA_TZ).timestamp())
        ts_23 = int(datetime(2026, 10, 23, 9, 0, tzinfo=JAKARTA_TZ).timestamp())
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "chart": {
                "result": [
                    {
                        "timestamp": [ts_21, ts_22, ts_23],
                        "indicators": {"quote": [{"close": [17943.0, 18050.0, 18100.0]}]},
                    }
                ]
            }
        }
        mock_get.return_value = mock_resp

        res_22 = fetch_usdidr_snapshot(target_date="2026-10-22")
        self.assertEqual(res_22["usdidr"], 18050.0)
        self.assertEqual(res_22["usdidr_prev"], 17943.0)
        self.assertEqual(res_22["candle_date"], "2026-10-22")

        # Missing future target_date must NOT return ts_23 candle or web_fallback
        mock_ticker.side_effect = Exception("yfinance unavailable")
        res_missing = fetch_usdidr_snapshot(target_date="2026-10-29")
        self.assertIsNone(res_missing.get("usdidr"))
        self.assertEqual(res_missing.get("source"), "unavailable")


if __name__ == "__main__":
    unittest.main()
