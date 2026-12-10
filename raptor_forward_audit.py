#!/usr/bin/env python3
"""Recompute 5/20/60-session forward returns for all archived RAPTOR snapshots."""
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SNAP_DIR = ROOT / "data" / "audit" / "snapshots"
CHART_DIR = ROOT / "data" / "charts"
OUT = ROOT / "data" / "audit" / "forward_returns.json"
HORIZONS = (5, 20, 60)

events = []
for path in sorted(SNAP_DIR.glob("*.jsonl")):
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            snap = json.loads(line)
        except json.JSONDecodeError:
            continue
        for row in snap.get("signals", []):
            events.append({**row, "snapshot_date": snap["snapshot_date"],
                           "generated_at": snap["generated_at"], "edition_id": snap["edition_id"]})

# Classify the first daily observation separately from later intraday updates.
events.sort(key=lambda x: (x["snapshot_date"], x["generated_at"], x.get("ticker", "")))
seen = set()
for e in events:
    key = (e["snapshot_date"], e.get("group"), e.get("ticker"))
    e["observation_type"] = "first_daily" if key not in seen else "intraday_update"
    seen.add(key)

results = []
for e in events:
    ticker = e.get("ticker")
    chart_path = CHART_DIR / f"{ticker}.json"
    chart = {}
    if chart_path.exists():
        try:
            chart = json.loads(chart_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    dates, closes = chart.get("dates", []), chart.get("closes", [])
    entry_price = e.get("price")
    base = None
    if dates and closes and entry_price:
        # Use the latest chart session not later than the snapshot date.
        eligible = [i for i, d in enumerate(dates) if d <= e["snapshot_date"] and i < len(closes)]
        if eligible:
            base = eligible[-1]
    forward = {}
    for h in HORIZONS:
        idx = base + h if base is not None else None
        if idx is not None and idx < len(closes) and closes[idx] not in (None, 0):
            forward[str(h)] = round((float(closes[idx]) / float(entry_price) - 1) * 100, 4)
        else:
            forward[str(h)] = None
    results.append({
        "snapshot_date": e["snapshot_date"], "generated_at": e["generated_at"],
        "ticker": ticker, "group": e.get("group"), "signal": e.get("signal"),
        "observation_type": e["observation_type"], "entry_price": entry_price,
        "price_anchor_date": dates[base] if base is not None else None,
        "forward_return_pct": forward,
    })

summary = {}
for signal in sorted({r["signal"] for r in results if r.get("signal")}):
    summary[signal] = {}
    for kind in ("first_daily", "intraday_update"):
        summary[signal][kind] = {}
        for h in HORIZONS:
            vals = [r["forward_return_pct"][str(h)] for r in results
                    if r["signal"] == signal and r["observation_type"] == kind
                    and r["forward_return_pct"][str(h)] is not None]
            summary[signal][kind][str(h)] = {
                "observations": len(vals),
                "mean_return_pct": round(sum(vals) / len(vals), 4) if vals else None,
                "positive_rate_pct": round(sum(v > 0 for v in vals) / len(vals) * 100, 2) if vals else None,
            }
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps({
    "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    "method": "Snapshot price as entry; close-to-close forward returns after 5/20/60 chart sessions; no transaction costs; incomplete horizons excluded.",
    "events": results, "summary_by_signal": summary,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Forward audit: {len(results)} events; results saved to {OUT}")
