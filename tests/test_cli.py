"""Start the bot through the real command line (python -m mm paper) against a fake Polymarket."""
import json
import os
import tempfile
import unittest
from unittest import mock

import mm.__main__ as cli
from mm.api import Book, Level, Market

M = Market("cid-1", "Will it rain?", "will-it-rain", "Y1", "N1", "2030-01-01T00:00:00Z", 10.0, 20, 4.0, 0.01, 5, False)


class FakeAPI:
    def reward_markets(self, *a, **k):
        return [M]

    def books(self, tokens, **k):
        return {"Y1": Book("Y1", [Level(0.49, 500)], [Level(0.51, 500)], 0.01, 5)}

    def trades(self, cid, limit=100):
        return []

    def market_status(self, cid):
        return {"closed": False, "accepting_orders": True, "winner": None}


class CliTests(unittest.TestCase):
    def test_paper_starts_ticks_and_writes_live_data(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cli, "PolymarketAPI", FakeAPI):
            rc = cli.main(["paper", "--slug", "will-it-rain", "--bankroll", "500", "--hours", "0.00001",
                           "--interval", "0.01", "--print-every", "1000", "--log-dir", d, "--ntfy-topic", ""])
            self.assertEqual(rc, 0)
            with open(os.path.join(d, "live.json")) as f:
                live = json.load(f)
            self.assertEqual([m["slug"] for m in live["markets"]], ["will-it-rain"])
            self.assertEqual(live["settings"]["max_loss"], 3.0)


if __name__ == "__main__":
    unittest.main()
