"""CLI:  python -m mm scan | paper | report"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .api import PolymarketAPI
from .bot import BotConfig, PaperBot, print_report
from .notify import Notifier
from .paper import PaperExchange
from .scanner import Filters, print_table, scan
from .strategy import StrategyConfig


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m mm", description="Polymarket market-making bot (alleen paper trading)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def strat_args(p):
        p.add_argument("--size", type=float, default=50, help="shares per kant (minimaal de reward min_size)")
        p.add_argument("--spread-frac", type=float, default=0.5, help="afstand tot mid als fractie van reward max_spread")
        p.add_argument("--max-pos", type=float, default=150, help="max netto positie (shares) per markt")
        p.add_argument("--min-days", type=float, default=30, help="sla markten over die binnen N dagen eindigen")
        p.add_argument("--min-mid", type=float, default=0.20, help="alleen markten met mid tussen min-mid en max-mid")
        p.add_argument("--max-mid", type=float, default=0.80)
        p.add_argument("--max-vol", type=float, default=4.0, help="max stdev dagbeweging (centen, laatste maand)")
        p.add_argument("--max-jump", type=float, default=10.0, help="max grootste dagsprong (centen, laatste maand)")
        p.add_argument("--allow-risky", action="store_true", help="datumvenster- en sportmarkten niet uitsluiten")
        p.add_argument("--join", action="store_true", help="agressief: op of net vóór de beste prijs quoten (meer fills, meer risico)")
        p.add_argument("--vol-factor", type=float, default=0.5, help="quote minstens dit deel van de recente koersuitslag van de mid (0 = uit)")

    s = sub.add_parser("scan", help="toon de beste markten voor liquidity rewards")
    strat_args(s)
    s.add_argument("--top", type=int, default=20)
    s.add_argument("--max-capital", type=float, default=None, help="max kapitaal per markt ($)")

    p = sub.add_parser("paper", help="draai de bot met nepgeld op live data")
    strat_args(p)
    p.add_argument("--bankroll", type=float, default=500)
    p.add_argument("--markets", type=int, default=3, help="aantal markten (top uit de scan)")
    p.add_argument("--slug", action="append", default=[], help="specifieke markt-slug (meerdere mogelijk)")
    p.add_argument("--interval", type=float, default=15)
    p.add_argument("--hours", type=float, default=None)
    p.add_argument("--log-dir", default="logs")
    p.add_argument("--resume", action="store_true", help="ga verder met kas/posities/markten uit logs/state.json")
    p.add_argument("--print-every", type=int, default=1, help="status printen elke N ticks (fills altijd)")
    p.add_argument("--max-loss", type=float, default=3.0, help="blokkeer een markt na zoveel dollar handelsverlies (0 = uit)")
    p.add_argument("--block-hours", type=float, default=24.0, help="hoe lang een geblokkeerde markt alleen uitstapt")
    p.add_argument("--toxic-cents", type=float, default=1.0, help="blokkeer als fills na 5 min gemiddeld meer dan X cent tegen je staan (0 = uit)")
    p.add_argument("--toxic-min-fills", type=int, default=5, help="minimaal aantal gemeten fills voor het giftigheidsoordeel")
    p.add_argument("--rotate-hours", type=float, default=24.0, help="elke N uur betere markten zoeken (0 = uit; uit bij --slug)")
    p.add_argument("--exit-mult", type=float, default=2.0, help="actief uitstappen als het verlies in een geblokkeerde markt groter wordt dan N x --max-loss (0 = uit)")
    p.add_argument("--endgame", type=float, default=0.92, help="koers boven dit (of onder 1 - dit): niet bijkopen, verliezende kant actief verkopen (0 = uit)")
    p.add_argument("--ntfy-topic", default="", help="ntfy-onderwerp voor meldingen op je telefoon (leeg = uit)")
    p.add_argument("--daily-hour", type=int, default=21, help="uur voor het dagoverzicht op je telefoon (-1 = uit)")

    nt = sub.add_parser("notify", help="testmelding naar je telefoon sturen")
    nt.add_argument("--topic", required=True)

    d = sub.add_parser("dashboard", help="web-dashboard (live) voor de bot")
    strat_args(d)
    d.add_argument("--log-dir", default="logs")
    d.add_argument("--host", default="127.0.0.1", help="0.0.0.0 = ook bereikbaar vanaf je telefoon in je wifi")
    d.add_argument("--port", type=int, default=8790)
    d.add_argument("--scan-every", type=float, default=30, help="marktscanner elke N minuten (0 = uit)")

    pb = sub.add_parser("publish", help="online versie van het dashboard naar GitHub Pages sturen")
    pb.add_argument("--log-dir", default="logs")
    pb.add_argument("--site-dir", default=".pages", help="lokale map voor de gh-pages branch")
    pb.add_argument("--remote", default=None, help="git-remote (standaard: origin van deze repo)")
    pb.add_argument("--branch", default="gh-pages")
    pb.add_argument("--every", type=float, default=10, help="elke N minuten publiceren (minimaal 6)")
    pb.add_argument("--once", action="store_true", help="één keer publiceren en stoppen")

    r = sub.add_parser("report", help="samenvatting van een paper-run")
    r.add_argument("--log-dir", default="logs")

    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    if a.cmd == "report":
        d = a.log_dir
        print_report(os.path.join(d, "state.json"), os.path.join(d, "equity.csv"), os.path.join(d, "fills.csv"))
        return 0

    if a.cmd == "notify":
        n = Notifier(a.topic)
        if not n.enabled:
            print("Ongeldig onderwerp: 8-64 tekens, alleen letters, cijfers, - en _.")
            return 1
        ok = n.send("PolyMaker test", "Meldingen werken. Je krijgt berichten bij blokkades, uitstappen, beslissingen en een dagoverzicht.",
                    priority=3, tags="white_check_mark", wait=True)
        print("Testmelding verstuurd." if ok else "Versturen mislukt (geen internet of ntfy.sh niet bereikbaar).")
        return 0 if ok else 1

    if a.cmd == "publish":
        from .publish import run

        return run(a.log_dir, a.site_dir, a.remote, a.branch, a.every * 60, a.once)

    api = PolymarketAPI()
    scfg = StrategyConfig(order_size=a.size, spread_frac=a.spread_frac, max_position=a.max_pos, join_best=a.join,
                          vol_factor=a.vol_factor)

    def filters(max_capital):
        return Filters(
            min_days_left=a.min_days, min_mid=a.min_mid, max_mid=a.max_mid, max_capital=max_capital,
            max_daily_vol_c=a.max_vol, max_daily_jump_c=a.max_jump,
            exclude_date_windows=not a.allow_risky, exclude_sports_live=not a.allow_risky,
        )

    if a.cmd == "dashboard":
        from .dashboard import serve

        serve(a.log_dir, a.host, a.port, scfg, filters(None), a.scan_every * 60)
        return 0

    if a.cmd == "scan":
        print("Markten met liquidity rewards ophalen...")
        cands = scan(api, scfg, filters(a.max_capital), want=a.top)
        print_table(cands, a.top)
        print("\n$/dag = geschatte beloning bij deze quotes, $/dag/100 = per $100 kapitaal.")
        print("Schatting is conservatief én aanname: concurrentie verandert continu.")
        return 0

    # paper
    state_path = os.path.join(a.log_dir, "state.json")
    saved = None
    if a.resume and os.path.exists(state_path):
        with open(state_path) as f:
            saved = json.load(f)
    slugs = a.slug or (saved or {}).get("markets") or []
    per_market = a.bankroll / max(1, len(slugs) or a.markets)
    markets = []
    if slugs:
        allm = {m.slug: m for m in api.reward_markets()}
        missing = [s_ for s_ in slugs if s_ not in allm]
        if missing:
            print(f"Niet (meer) gevonden of geen rewards, overgeslagen: {missing}")
        markets = [allm[s_] for s_ in slugs if s_ in allm]
        if a.slug and missing:
            return 1
    if not markets:
        print("Scannen naar markten...")
        cands = scan(api, scfg, filters(per_market), want=a.markets)
        print_table(cands, a.markets)
        markets = [c.market for c in cands[: a.markets]]
    if not markets:
        print("Geen geschikte markten gevonden.")
        return 1

    ex = PaperExchange(a.bankroll)
    if saved:
        ex.load_dict(saved)
        fills_csv = os.path.join(a.log_dir, "fills.csv")
        if ex.needs_rebuild and os.path.exists(fills_csv):  # older state: rebuild cost basis from the fill log
            import csv

            cid_of = {m.slug: m.condition_id for m in (list(allm.values()) if slugs else markets)}
            with open(fills_csv) as f:
                rows = [r for r in csv.DictReader(f) if r.get("market") in cid_of]
            ex.rebuild_cost_basis([(cid_of[r["market"]], r["side"], float(r["price"]), float(r["size"])) for r in rows])
            print(f"Kostprijs herberekend uit {len(rows)} eerdere fills.")
        print(f"Hervat: kas ${ex.cash:.2f}, markten: {[m.slug for m in markets]}")
    print(f"\nPAPER TRADING met ${ex.start_cash:.0f} nepgeld op {len(markets)} markt(en). Ctrl-C om te stoppen.\n")
    bcfg = BotConfig(interval=a.interval, hours=a.hours, log_dir=a.log_dir, print_every=a.print_every,
                     max_loss=a.max_loss, block_hours=a.block_hours, toxic_cents=a.toxic_cents,
                     toxic_min_fills=a.toxic_min_fills, rotate_hours=a.rotate_hours,
                     exit_mult=a.exit_mult, endgame=a.endgame, daily_hour=a.daily_hour,
                     target_markets=len(markets) if a.slug else a.markets)

    def rescan():  # runs in a background thread: own API session
        found = scan(PolymarketAPI(), scfg, filters(a.bankroll / max(1, a.markets)), want=2 * a.markets, verbose=False)
        return [c.market for c in found]

    PaperBot(api, markets, ex, scfg, bcfg, rescan=None if a.slug else rescan,
             last_rotation=(saved or {}).get("last_rotation"), notifier=Notifier(a.ntfy_topic)).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
