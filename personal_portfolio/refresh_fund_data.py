#!/usr/bin/env python3
"""Refresh the static fund dashboard from Eastmoney's confirmed NAV history."""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "fund_positions_initial.csv"
OUTPUT = ROOT / "fund_positions_live.json"
SHANGHAI = ZoneInfo("Asia/Shanghai")


def fetch_nav_history(code: str) -> tuple[float, str, list[dict]]:
    params = urlencode(
        {
            "fundCode": code,
            "pageIndex": "1",
            "pageSize": "60",
            "startDate": "",
            "endDate": "",
            "_": str(int(datetime.now().timestamp() * 1000)),
        }
    )
    url = "https://api.fund.eastmoney.com/f10/lsjz?" + params
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; FundPortfolioDashboard/1.0)",
            "Referer": "https://fundf10.eastmoney.com/jjjz_" + code + ".html",
            "Accept": "application/json, text/plain, */*",
        },
    )
    with urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8-sig"))
    records = ((payload.get("Data") or {}).get("LSJZList")) or []
    if not records:
        raise ValueError("The NAV source returned no confirmed NAV records")
    ordered = sorted(records, key=lambda item: item.get("FSRQ", ""))
    latest = ordered[-1]
    nav = float(latest["DWJZ"])
    nav_date = str(latest["FSRQ"])
    history = [
        {"date": str(item["FSRQ"]), "nav": float(item["DWJZ"])}
        for item in ordered
        if item.get("FSRQ") and item.get("DWJZ")
    ]
    if nav <= 0 or not nav_date or len(history) < 2:
        raise ValueError("The NAV source returned insufficient confirmed NAV history")
    return nav, nav_date, history


def main() -> int:
    now = datetime.now(SHANGHAI).isoformat(timespec="seconds")
    positions = []
    errors = []

    with INPUT.open("r", encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            code = row["code"].strip()
            units = float(row["units"])
            cost_per_unit = float(row["cost_per_unit"])
            cost_basis = float(row["cost_basis"])
            reference_nav = float(row["reference_nav"])
            reference_date = row["reference_nav_date"].strip()

            try:
                nav, nav_date, history = fetch_nav_history(code)
                status = "confirmed_nav"
                note = None
            except (HTTPError, URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as exc:
                nav, nav_date, history = reference_nav, reference_date, []
                status = "screenshot_reference"
                note = str(exc)
                errors.append({"code": code, "message": note})

            market_value = round(units * nav, 2)
            pnl = round(market_value - cost_basis, 2)
            pnl_pct = (pnl / cost_basis * 100) if cost_basis else 0.0
            positions.append(
                {
                    "instrument_type": row["instrument_type"],
                    "code": code,
                    "name": row["name"],
                    "currency": row["currency"],
                    "units": units,
                    "cost_per_unit": cost_per_unit,
                    "cost_basis": round(cost_basis, 2),
                    "nav": nav,
                    "nav_date": nav_date,
                    "nav_history": history,
                    "market_value": market_value,
                    "pnl": pnl,
                    "pnl_pct": round(pnl_pct, 2),
                    "data_status": status,
                    "data_note": note,
                }
            )

    total_cost = round(sum(position["cost_basis"] for position in positions), 2)
    total_value = round(sum(position["market_value"] for position in positions), 2)
    total_pnl = round(total_value - total_cost, 2)
    result = {
        "updated_at": now,
        "currency": "CNY",
        "source": "Eastmoney confirmed fund NAV history; screenshot snapshot used only if refresh fails",
        "status": "partial" if errors else "current",
        "validation_note": (
            "截圖顯示的資產總額與份額乘以淨值並非完全一致；此參考頁按份額乘以參考淨值計算。"
            if errors
            else None
        ),
        "errors": errors,
        "totals": {
            "cost_basis": total_cost,
            "market_value": total_value,
            "pnl": total_pnl,
            "pnl_pct": round(total_pnl / total_cost * 100, 2) if total_cost else 0.0,
        },
        "positions": positions,
    }
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Wrote " + str(OUTPUT))
    if errors:
        print("One or more NAV requests failed; dashboard marks screenshot reference values as stale.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
