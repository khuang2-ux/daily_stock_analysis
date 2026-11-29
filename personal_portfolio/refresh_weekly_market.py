#!/usr/bin/env python3
"""Refresh weekly cross-market indicators for the personal portfolio dashboard.

Market prices come from Yahoo Finance chart data. Macro series come from FRED.
The directional outlook is a transparent proxy rule, not a calibrated forecast.
"""
from __future__ import annotations

import csv
import io
import json
import math
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "weekly_market_data.json"
SHANGHAI = ZoneInfo("Asia/Shanghai")
NEW_YORK = ZoneInfo("America/New_York")

ASSETS = [
    {"market":"A股","group":"index","name":"上證綜合","symbol":"000001.SS","unit":"點","tz":SHANGHAI},
    {"market":"A股","group":"index","name":"深證成指","symbol":"399001.SZ","unit":"點","tz":SHANGHAI},
    {"market":"A股","group":"index","name":"創業板指","symbol":"399006.SZ","unit":"點","tz":SHANGHAI},
    {"market":"A股","group":"technology","name":"半導體 ETF 代理","symbol":"512480.SS","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"technology","name":"光伏 ETF 代理","symbol":"515790.SS","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"healthcare","name":"醫療 ETF 代理","symbol":"512170.SS","unit":"元","tz":SHANGHAI},
    {"market":"美股","group":"index","name":"標普 500","symbol":"^GSPC","unit":"點","tz":NEW_YORK},
    {"market":"美股","group":"index","name":"那斯達克綜合","symbol":"^IXIC","unit":"點","tz":NEW_YORK},
    {"market":"美股","group":"index","name":"道瓊工業","symbol":"^DJI","unit":"點","tz":NEW_YORK},
    {"market":"美股","group":"technology","name":"半導體 ETF 代理","symbol":"SOXX","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"technology","name":"太陽能 ETF 代理","symbol":"TAN","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"healthcare","name":"醫療保健 ETF","symbol":"XLV","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"defensive","name":"必需消費 ETF","symbol":"XLP","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"defensive","name":"公用事業 ETF","symbol":"XLU","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"cyclical","name":"金融 ETF","symbol":"XLF","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"cyclical","name":"能源 ETF","symbol":"XLE","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"cyclical","name":"原物料 ETF","symbol":"XLB","unit":"美元","tz":NEW_YORK},
    {"market":"跨市場","group":"reference","name":"黃金 ETF 代理","symbol":"GLD","unit":"美元","tz":NEW_YORK},
    {"market":"跨市場","group":"reference","name":"美國公債 ETF 代理","symbol":"TLT","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"sentiment","name":"VIX 波動率指數","symbol":"^VIX","unit":"點","tz":NEW_YORK},
]
FRED_SERIES = {
    "DGS10": {"name":"美國 10 年期公債殖利率","unit":"%","frequency":"每日"},
    "DTWEXBGS": {"name":"美元廣義指數","unit":"指數","frequency":"每日"},
    "CPIAUCSL": {"name":"美國 CPI","unit":"指數","frequency":"每月"},
}

def get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0 weekly-market-dashboard/1.0"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))

def yahoo_history(symbol: str, tz: ZoneInfo) -> list[dict]:
    end = int(datetime.now(timezone.utc).timestamp()) + 86400
    start = end - 190 * 86400
    encoded = urllib.parse.quote(symbol, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?period1={start}&period2={end}&interval=1d"
    payload = get_json(url)
    result = payload["chart"]["result"][0]
    closes = result["indicators"]["quote"][0]["close"]
    observations = []
    for stamp, close in zip(result["timestamp"], closes):
        if close is None or not math.isfinite(float(close)):
            continue
        session_date = datetime.fromtimestamp(stamp, timezone.utc).astimezone(tz).date()
        iso = session_date.isocalendar()
        observations.append({"date":session_date.isoformat(),"week":f"{iso.year}-W{iso.week:02d}","close":float(close)})
    return observations

def summarize(asset: dict, observations: list[dict]) -> dict:
    weeks = {}
    for row in observations:
        weeks[row["week"]] = row
    ordered = [weeks[k] for k in sorted(weeks)]
    if len(ordered) < 2:
        raise ValueError("insufficient weekly observations")
    previous, latest = ordered[-2], ordered[-1]
    change = latest["close"] - previous["close"]
    pct = change / previous["close"] * 100 if previous["close"] else None
    four = ordered[-5]["close"] if len(ordered) >= 5 else ordered[0]["close"]
    thirteen = ordered[-14]["close"] if len(ordered) >= 14 else ordered[0]["close"]
    today = datetime.now(asset["tz"]).date()
    complete = latest["date"] == (today - timedelta(days=(today.weekday()-4)%7)).isoformat() or today.weekday() >= 5
    return {
        "market":asset["market"],"group":asset["group"],"name":asset["name"],
        "symbol":asset["symbol"],"unit":asset["unit"],"week":latest["week"],
        "start_date":previous["date"],"date":latest["date"],"close":latest["close"],
        "change":change,"week_pct":pct,
        "four_week_pct":(latest["close"]/four-1)*100 if four else None,
        "thirteen_week_pct":(latest["close"]/thirteen-1)*100 if thirteen else None,
        "week_status":"完整週" if complete else "未完週",
        "source":"Yahoo Finance chart",
        "history":[{"week":row["week"],"date":row["date"],"close":row["close"]} for row in ordered[-14:]],
    }

def fred_series(series_id: str) -> list[dict]:
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + urllib.parse.quote(series_id)
    req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0 weekly-market-dashboard/1.0"})
    with urllib.request.urlopen(req, timeout=20) as response:
        text = response.read().decode("utf-8-sig")
    rows = []
    for row in csv.DictReader(io.StringIO(text)):
        raw = row.get(series_id)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        rows.append({"date":row["observation_date"],"value":value})
    return rows

def outlook(market: str, items: list[dict], vix: dict | None = None) -> dict:
    indices = [x for x in items if x["market"] == market and x["group"] == "index" and x.get("week_pct") is not None]
    sectors = [x for x in items if x["market"] == market and x["group"] in {"technology","healthcare","defensive","cyclical"} and x.get("week_pct") is not None]
    if not indices or not sectors:
        return {"market":market,"status":"資料不足","bias":"暫不判斷","confidence":"低","basis":"指數或板塊代理資料不足"}
    breadth = sum(x["week_pct"] > 0 for x in sectors) / len(sectors)
    avg_index = sum(x["week_pct"] for x in indices) / len(indices)
    avg_four = sum(x.get("four_week_pct") or 0 for x in indices) / len(indices)
    score = 50 + (breadth - 0.5) * 50 + max(-10,min(10,avg_index)) * 1.5
    if market == "美股" and vix and vix.get("close") is not None:
        score += 5 if vix["close"] < 20 else (-10 if vix["close"] >= 30 else 0)
    score = round(max(0,min(100,score)))
    bias = "偏強情境" if score >= 60 and avg_four > 0 else ("偏弱情境" if score <= 40 and avg_four < 0 else "震盪情境")
    agreement = sum((x["week_pct"] > 0) == (avg_index > 0) for x in indices)
    confidence = "中" if agreement == len(indices) and (breadth >= .67 or breadth <= .33) else "低"
    return {
        "market":market,"status":"代理指標情境，不是經回測校準的預測",
        "bias":bias,"confidence":confidence,"score":score,
        "breadth_up_ratio":round(breadth,3),"avg_index_week_pct":round(avg_index,2),
        "avg_index_four_week_pct":round(avg_four,2),
        "basis":"近週與近四週指數方向、已列板塊代理上漲比例"+("、VIX" if market=="美股" else ""),
        "invalidation":"若指數週趨勢反轉，或板塊廣度與指數方向分歧，重新判讀。",
    }

def main() -> int:
    generated_at = datetime.now(SHANGHAI).isoformat(timespec="seconds")
    assets, errors = [], []
    for asset in ASSETS:
        try:
            assets.append(summarize(asset, yahoo_history(asset["symbol"], asset["tz"])))
        except Exception as exc:
            errors.append({"symbol":asset["symbol"],"message":str(exc)[:180]})
    macro, macro_errors = [], []
    fred_raw = {}
    for series_id, meta in FRED_SERIES.items():
        try:
            rows = fred_series(series_id)
            fred_raw[series_id] = rows
            if len(rows) < 2:
                raise ValueError("insufficient observations")
            latest, previous = rows[-1], rows[-2]
            macro.append({"id":series_id,"name":meta["name"],"unit":meta["unit"],"frequency":meta["frequency"],
                "date":latest["date"],"value":latest["value"],"previous_date":previous["date"],
                "change":latest["value"]-previous["value"],"source":"FRED"})
        except Exception as exc:
            macro_errors.append({"series":series_id,"message":str(exc)[:180]})
    fred_check = {"status":"unavailable"}
    sp = next((x for x in assets if x["symbol"]=="^GSPC"),None)
    try:
        fred_rows=fred_series("SP500")
        grouped={}
        for row in fred_rows:
            parsed=date.fromisoformat(row["date"])
            iso=parsed.isocalendar()
            grouped[f"{iso.year}-W{iso.week:02d}"]=row
        ordered_fred=[grouped[key] for key in sorted(grouped)]
        if len(ordered_fred)>1:
            current_week=sp.get("week") if sp else None
            current=grouped.get(current_week) if current_week else ordered_fred[-1]
            previous_index=ordered_fred.index(current)-1 if current in ordered_fred else len(ordered_fred)-2
            previous=ordered_fred[previous_index] if previous_index>=0 else None
            if current and previous and sp:
                fred_week=(current["value"]/previous["value"]-1)*100
                difference=abs((sp["week_pct"] or 0)-fred_week)
                fred_check={"status":"一致" if difference<=0.5 else "來源差異",
                    "yahoo_week_pct":round(sp["week_pct"] or 0,2),"fred_week_pct":round(fred_week,2),
                    "difference_pp":round(difference,2),"week":current_week,
                    "source":"Yahoo Finance vs FRED SP500, same ISO week"}
            else:
                fred_check={"status":"週期未對齊","source":"FRED SP500"}
    except Exception as exc:
        macro_errors.append({"series":"SP500","message":str(exc)[:180]})
    vix=next((x for x in assets if x["symbol"]=="^VIX"),None)
    sentiment=[outlook("A股",assets),outlook("美股",assets,vix)]
    result={"updated_at":generated_at,"status":"partial" if errors or macro_errors else "current",
            "source_policy":"市場行情：Yahoo Finance；宏觀序列：FRED。單一來源與代理指標均會明示。",
            "assets":assets,"macro":macro,"sentiment_and_scenarios":sentiment,
            "cross_check":{"sp500":fred_check},"errors":errors,"macro_errors":macro_errors}
    OUTPUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Wrote "+str(OUTPUT))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
