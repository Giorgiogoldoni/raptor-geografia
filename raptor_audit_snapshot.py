#!/usr/bin/env python3
"""Append an immutable RAPTOR signal snapshot for every successful engine run."""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "geografia.json"
OUT = ROOT / "data" / "audit" / "snapshots"
if not SOURCE.exists():
    raise SystemExit("geografia.json non trovato")

data = json.loads(SOURCE.read_text(encoding="utf-8"))
generated = data.get("updated_at") or datetime.now(ZoneInfo("Europe/Rome")).isoformat()
try:
    dt = datetime.fromisoformat(generated)
except ValueError:
    dt = datetime.now(ZoneInfo("Europe/Rome"))
edition_id = generated
rows = []
def walk(value, group=""):
    if isinstance(value, dict):
        if value.get("ticker") and ("buy_level" in value or "signal" in value):
            rows.append({
                "group": group,
                "ticker": value.get("ticker"),
                "name": value.get("name"),
                "signal": value.get("buy_level", value.get("signal")),
                "level_ts": value.get("level_ts"),
                "price": value.get("price"),
                "score": value.get("score"),
                "trend": value.get("trend"),
                "regime": value.get("regime", {}).get("code") if isinstance(value.get("regime"), dict) else value.get("regime"),
                "rsi": value.get("rsi"),
                "adx": value.get("adx"),
                "kama": value.get("kama"),
                "k_pct": value.get("k_pct"),
                "er": value.get("er"),
                "perf7": value.get("perf7"),
                "perf30": value.get("perf30"),
                "stress_score": value.get("stress_score"),
                "stress_flags": value.get("stress_flags", []),
            })
        for key, child in value.items():
            if isinstance(child, (dict, list)):
                walk(child, f"{group}/{key}".strip("/"))
    elif isinstance(value, list):
        for child in value:
            walk(child, group)

for key in ("paesi", "new_area", "global", "summary"):
    if key in data:
        walk(data[key], key)
# Deduplicate ticker/group pairs if nested summaries repeat them.
unique = {}
for row in rows:
    unique[(row["group"], row["ticker"])] = row
rows = sorted(unique.values(), key=lambda x: (x["group"], x["ticker"] or ""))
snapshot = {
    "schema_version": 1,
    "engine": "RAPTOR GEOGRAFIA v6",
    "edition_id": edition_id,
    "generated_at": generated,
    "snapshot_date": dt.date().isoformat(),
    "vix": data.get("vix"),
    "vix_regime": data.get("vix_regime"),
    "universe_count": len(rows),
    "signals": rows,
}
OUT.mkdir(parents=True, exist_ok=True)
path = OUT / f"{dt.date().isoformat()}.jsonl"
existing = set()
if path.exists():
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            existing.add(json.loads(line).get("edition_id"))
        except json.JSONDecodeError:
            continue
if edition_id not in existing:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n")
print(f"RAPTOR audit: {len(rows)} ETF, {path}, edition {edition_id}")
