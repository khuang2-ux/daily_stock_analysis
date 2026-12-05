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
import statistics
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
    {"market":"A股","group":"banks","name":"銀行 ETF 代理（512800）","symbol":"512800.SS","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"chemicals","name":"化工 ETF 代理（159870）","symbol":"159870.SZ","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"consumer","name":"消費 ETF 代理（159928）","symbol":"159928.SZ","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"index","name":"滬深300","symbol":"000300.SS","unit":"點","tz":SHANGHAI},
    {"market":"A股","group":"flow_proxy","name":"上證50ETF（申贖觀察）","symbol":"510050.SS","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"flow_proxy","name":"滬深300ETF華泰柏瑞（申贖觀察）","symbol":"510300.SS","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"flow_proxy","name":"滬深300ETF易方達（申贖觀察）","symbol":"510310.SS","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"flow_proxy","name":"滬深300ETF華夏（申贖觀察）","symbol":"510330.SS","unit":"元","tz":SHANGHAI},
    {"market":"A股","group":"flow_proxy","name":"中證500ETF南方（申贖觀察）","symbol":"510500.SS","unit":"元","tz":SHANGHAI},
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
    {"market":"美股","group":"banks","name":"銀行 ETF 代理（SPDR S&P Bank ETF）","symbol":"KBE","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"chemicals","name":"材料／化工 ETF 代理","symbol":"XLB","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"consumer","name":"非必需消費 ETF 代理","symbol":"XLY","unit":"美元","tz":NEW_YORK},
    {"market":"美股","group":"consumer","name":"必需消費 ETF 代理","symbol":"XLP","unit":"美元","tz":NEW_YORK},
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
    sectors = [x for x in items if x["market"] == market and x["group"] in {"technology","healthcare","defensive","cyclical","banks","chemicals","consumer"} and x.get("week_pct") is not None]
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

FLOW_ETFS = [
    {"code":"510050","symbol":"510050.SS","name":"上證50ETF華夏"},
    {"code":"510300","symbol":"510300.SS","name":"滬深300ETF華泰柏瑞"},
    {"code":"510310","symbol":"510310.SS","name":"滬深300ETF易方達"},
    {"code":"510330","symbol":"510330.SS","name":"滬深300ETF華夏"},
    {"code":"510500","symbol":"510500.SS","name":"中證500ETF南方"},
]
SSE_ETF_HISTORY_URL = "https://query.sse.com.cn/commonQuery.do"
SSE_ETF_SOURCE = "https://www.sse.com.cn/market/funddata/volumn/etfvolumn/"

def sentiment_label(score: int) -> str:
    if score >= 65:
        return "風險偏好升溫"
    if score >= 55:
        return "偏暖"
    if score >= 45:
        return "中性"
    if score >= 35:
        return "偏謹慎"
    return "情緒偏弱"

def build_market_sentiment(assets: list[dict]) -> dict:
    """Explainable weekly mood proxy, not a survey or direct investor flow."""
    result = []
    for market in ("A股", "美股"):
        market_items = [x for x in assets if x.get("market") == market]
        indices = [x for x in market_items if x.get("group") == "index"]
        sectors = [x for x in market_items if x.get("group") in {"technology","healthcare","defensive","cyclical","banks","chemicals","consumer"}]
        vix = next((x for x in market_items if x.get("group") == "sentiment" and x.get("symbol") == "^VIX"), None)
        week_sets = [set(p["week"] for p in x.get("history", [])) for x in indices + sectors]
        weeks = sorted(set.intersection(*week_sets)) if week_sets and all(week_sets) else []
        closes = {x["symbol"]:{p["week"]:float(p["close"]) for p in x.get("history",[])} for x in indices+sectors}
        vix_closes = {p["week"]:float(p["close"]) for p in (vix or {}).get("history",[])}
        history = []
        for i in range(1, len(weeks)):
            week, previous_week = weeks[i], weeks[i-1]
            index_changes, sector_changes = [], []
            for item in indices:
                series = closes.get(item["symbol"],{})
                before, now = series.get(previous_week), series.get(week)
                if before and now is not None:
                    index_changes.append((now/before-1)*100)
            for item in sectors:
                series = closes.get(item["symbol"],{})
                before, now = series.get(previous_week), series.get(week)
                if before and now is not None:
                    sector_changes.append((now/before-1)*100)
            if not index_changes or not sector_changes:
                continue
            avg_index = sum(index_changes)/len(index_changes)
            breadth = sum(x > 0 for x in sector_changes)/len(sector_changes)
            recent_changes=[]
            for j in range(max(1,i-3),i+1):
                prior_week,current_week=weeks[j-1],weeks[j]
                for item in indices:
                    series=closes.get(item["symbol"],{})
                    before,now=series.get(prior_week),series.get(current_week)
                    if before and now is not None:
                        recent_changes.append((now/before-1)*100)
            volatility = statistics.pstdev(recent_changes) if len(recent_changes)>1 else abs(index_changes[0])
            score = 50 + max(-20,min(20,avg_index*2.2)) + (breadth-.5)*30 - max(0,min(10,(volatility-2.5)*1.5))
            vix_value = vix_closes.get(week)
            if market == "美股" and vix_value is not None:
                score += 4 if vix_value < 15 else (-12 if vix_value >= 30 else (-6 if vix_value >= 25 else 0))
            score = round(max(0,min(100,score)))
            history.append({"week":week,"date":week,"week_status":("未完週" if week==weeks[-1] and any(x.get("week_status")=="未完週" for x in indices+sectors) else "完整週"),"score":score,"label":sentiment_label(score),
                "avg_index_week_pct":round(avg_index,2),"sector_breadth_pct":round(breadth*100,1),
                "realized_volatility_pct":round(volatility,2),"vix":round(vix_value,2) if vix_value is not None else None})
        latest = history[-1] if history else None
        result.append({"market":market,"status":"current" if latest else "資料不足",
            "score":latest["score"] if latest else None,"label":latest["label"] if latest else "暫無可判讀情緒",
            "date":latest["date"] if latest else None,"week_status":latest["week_status"] if latest else None,"components":latest,
            "history":history[-12:],
            "method":"週度指數方向、所列板塊上漲比例、指數週波動；美股另含VIX。0–100為規則代理，不是問卷調查。",
            "source":"Yahoo Finance chart data"})
    return {"source":"Yahoo Finance chart data","markets":result}

def fetch_sse_etf_history(code: str) -> list[dict]:
    params = urllib.parse.urlencode({
        "isPagination":"true",
        "sqlId":"COMMON_SSE_ZQPZ_ETFZL_ETFJBXX_JJGM_MOREN_L",
        "SEC_CODE":code,
        "pageHelp.pageSize":"10",
        "pageHelp.pageNo":"1",
    })
    url = SSE_ETF_HISTORY_URL + "?" + params
    request = urllib.request.Request(url,headers={
        "User-Agent":"Mozilla/5.0 (compatible; PortfolioFlowDashboard/1.0)",
        "Referer":"https://www.sse.com.cn/assortment/fund/list/etfinfo/basic/index.shtml?FUNDID="+code,
        "Accept":"application/json,text/plain,*/*",
    })
    with urllib.request.urlopen(request,timeout=20) as response:
        payload=json.loads(response.read().decode("utf-8-sig"))
    rows=payload.get("result")
    if not isinstance(rows,list) or not rows:
        raise ValueError("交易所未回傳ETF份額歷史")
    cleaned=[]
    for row in rows:
        trade_date=str(row.get("STAT_DATE",""))
        try:
            shares=float(row.get("TOT_VOL"))
            date.fromisoformat(trade_date)
        except (TypeError,ValueError):
            continue
        if shares < 0:
            continue
        cleaned.append({"date":trade_date,"shares_10k":shares,
            "name":str(row.get("FUND_EXPANSION_ABBR") or row.get("SEC_NAME") or "")})
    return sorted(cleaned,key=lambda x:x["date"],reverse=True)

def build_capital_flow_proxy(price_history: dict[str,list[dict]]) -> dict:
    """Estimate broad ETF net-creation proxies; cannot identify the investor behind them."""
    funds=[]
    daily={}
    errors=[]
    for fund in FLOW_ETFS:
        try:
            rows=fetch_sse_etf_history(fund["code"])
            if len(rows)<2:
                raise ValueError("少於兩個有效交易日份額")
            prices={p["date"]:float(p["close"]) for p in price_history.get(fund["symbol"],[])}
            estimates=[]
            for i,row in enumerate(rows):
                previous=rows[i+1] if i+1<len(rows) else None
                if previous is None:
                    continue
                delta=row["shares_10k"]-previous["shares_10k"]
                close=prices.get(row["date"])
                estimate=(delta*10000*close/100000000) if close is not None else None
                estimates.append({"date":row["date"],"shares_change_10k":round(delta,2),
                    "close":close,"flow_estimate_100m":round(estimate,2) if estimate is not None else None})
                if estimate is not None:
                    slot=daily.setdefault(row["date"],{"net_estimate_100m":0.0,"fund_count":0})
                    slot["net_estimate_100m"]+=estimate
                    slot["fund_count"]+=1
            latest=estimates[0] if estimates else None
            funds.append({"code":fund["code"],"name":rows[0]["name"] or fund["name"],
                "latest_date":rows[0]["date"],"shares_10k":rows[0]["shares_10k"],
                "previous_date":rows[1]["date"],"shares_change_10k":latest["shares_change_10k"] if latest else None,
                "close":latest["close"] if latest else None,
                "flow_estimate_100m":latest["flow_estimate_100m"] if latest else None,
                "history":estimates[:10],"source":SSE_ETF_SOURCE})
        except Exception as exc:
            errors.append({"code":fund["code"],"message":str(exc)[:180]})
    observed=[x for x in funds if x.get("flow_estimate_100m") is not None]
    share_date=max((x["latest_date"] for x in funds),default=None)
    history=[]
    for day,values in sorted(daily.items())[-10:]:
        history.append({"date":day,"net_estimate_100m":round(values["net_estimate_100m"],2),
            "fund_count":values["fund_count"],"complete":values["fund_count"]==len(FLOW_ETFS)})
    latest_dates={x["latest_date"] for x in funds if x.get("latest_date")}
    status="unavailable" if not funds else ("partial" if errors or len(observed)<len(FLOW_ETFS) or len(latest_dates)!=1 else "current")
    return {"status":status,"updated_at":datetime.now(SHANGHAI).isoformat(timespec="seconds"),
        "date":history[-1]["date"] if history else None,"share_date":share_date,"funds":funds,"history":history,
        "latest_net_estimate_100m":history[-1]["net_estimate_100m"] if history else None,
        "latest_count":history[-1]["fund_count"] if history else 0,
        "tracked_count":len(FLOW_ETFS),"errors":errors,
        "source":"SSE ETF total shares (after clearing) and Yahoo Finance same-day closing prices",
        "caveat":"這是五檔上交所寬基ETF的份額淨申贖估算，只代表觀察籃子；不能識別申購者是否政府或國家隊，也不等於整個A股的資金淨流入。申贖清單、份額拆分或合併、價格差異均可能影響估算。"}

def _group_weekly_returns(items: list[dict], market: str, group: str) -> dict[str,float]:
    """Mean weekly returns of the selected ETF proxies, keyed by ISO week."""
    securities=[x for x in items if x.get("market")==market and x.get("group")==group]
    by_week: dict[str,list[float]]={}
    for security in securities:
        history=sorted(security.get("history",[]),key=lambda row:row.get("week",""))
        for previous,current in zip(history,history[1:]):
            old,new=float(previous["close"]),float(current["close"])
            if old:
                by_week.setdefault(current["week"],[]).append((new/old-1)*100)
    return {week:sum(values)/len(values) for week,values in by_week.items() if values}


def build_strategy_cross_check(assets: list[dict], macro: list[dict]) -> dict:
    """Compare recent sector-proxy co-movement with technology; not a forecast."""
    sector_labels={"banks":"銀行","chemicals":"化工／材料","consumer":"消費",
        "healthcare":"醫療保健","defensive":"防禦型板塊","cyclical":"週期型板塊"}
    markets=[]
    for market in ("A股","美股"):
        tech=_group_weekly_returns(assets,market,"technology")
        rows=[]
        for group,label in sector_labels.items():
            sector=_group_weekly_returns(assets,market,group)
            weeks=sorted(set(tech)&set(sector))
            pairs=[(tech[w],sector[w]) for w in weeks][-13:]
            if len(pairs)<8:
                rows.append({"group":group,"name":label,"samples":len(pairs),"correlation_13w":None,
                    "tech_return_13w_pct":None,"sector_return_13w_pct":None,"relative_pp":None,
                    "signal":"共同週資料不足","data_status":"partial"})
                continue
            tech_series=[pair[0] for pair in pairs]
            sector_series=[pair[1] for pair in pairs]
            correlation=None if statistics.pstdev(tech_series)==0 or statistics.pstdev(sector_series)==0 else statistics.correlation(tech_series,sector_series)
            tech_total=100*(math.prod(1+value/100 for value in tech_series)-1)
            sector_total=100*(math.prod(1+value/100 for value in sector_series)-1)
            relative=sector_total-tech_total
            if correlation is None: signal="相關性無法計算"
            elif correlation<-.15: signal="近期同向性偏低，或具分散作用"
            elif correlation<.35: signal="近期關聯較低，觀察分散效果"
            elif relative>0: signal="近期與科技較同向，但相對跑贏"
            else: signal="近期與科技同向，未呈現明顯對沖"
            rows.append({"group":group,"name":label,"samples":len(pairs),
                "correlation_13w":round(correlation,3) if correlation is not None else None,
                "tech_return_13w_pct":round(tech_total,2),"sector_return_13w_pct":round(sector_total,2),
                "relative_pp":round(relative,2),"signal":signal,"data_status":"current"})
        markets.append({"market":market,"sectors":rows,
            "method":"最多使用最近13個共同週報酬觀察值；以分類ETF代理的週報酬計算Pearson相關，不代表因果、未來相關或實際基金持倉。"})
    return {"updated_at":datetime.now(SHANGHAI).isoformat(timespec="seconds"),"markets":markets,
        "limitations":["科技曝險以半導體／太陽能ETF作為產業代理，不能代替基金完整持倉交集。",
            "13週樣本偏短，相關性會隨利率、政策與市場制度改變；負相關不保證能避險。",
            "美股化工使用材料ETF代理，持倉也包含金屬、礦業、包裝等材料公司。",
            "政治／地緣事件無可靠的免費即時量化序列，需查看官方公告與公司揭露後再判斷。"]}


def main() -> int:
    generated_at = datetime.now(SHANGHAI).isoformat(timespec="seconds")
    assets, errors = [], []
    price_history = {}
    for asset in ASSETS:
        try:
            observations=yahoo_history(asset["symbol"], asset["tz"])
            assets.append(summarize(asset,observations))
            if asset["group"]=="flow_proxy":
                price_history[asset["symbol"]]=observations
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
    market_sentiment=build_market_sentiment(assets)
    capital_flow=build_capital_flow_proxy(price_history)
    strategy_cross_check=build_strategy_cross_check(assets,macro)
    result={"updated_at":generated_at,"status":"partial" if errors or macro_errors else "current",
            "source_policy":"市場行情：Yahoo Finance；宏觀序列：FRED。單一來源與代理指標均會明示。",
            "assets":assets,"macro":macro,"sentiment_and_scenarios":sentiment,
            "market_sentiment":market_sentiment,"capital_flow":capital_flow,"strategy_cross_check":strategy_cross_check,
            "cross_check":{"sp500":fred_check},"errors":errors,"macro_errors":macro_errors}
    OUTPUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Wrote "+str(OUTPUT))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
