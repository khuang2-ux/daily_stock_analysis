#!/usr/bin/env python3
"""Summarize public YouTube videos and available captions for the dashboard."""
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parent
TZ=ZoneInfo("Asia/Shanghai")
MODEL=os.getenv("GEMINI_MODEL","gemini-2.5-flash")
def api(url, params=None, headers=None, body=None):
    if params: url += ("&" if "?" in url else "?")+urlencode(params)
    headers=headers or {"User-Agent":"PortfolioCreatorDigest/1.0","Content-Type":"application/json"}
    req=Request(url,data=body,headers=headers,method="POST" if body else "GET")
    with urlopen(req,timeout=90) as r: return json.loads(r.read().decode("utf-8"))
def yt(resource,key,**params):
    params["key"]=key
    return api("https://www.googleapis.com/youtube/v3/"+resource,params)
def gemini(prompt,key):
    url=f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    body=json.dumps({"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"responseMimeType":"application/json","temperature":0.2}}).encode()
    data=api(url,headers={"Content-Type":"application/json","x-goog-api-key":key},body=body)
    return json.loads("".join(p.get("text","") for p in data["candidates"][0]["content"]["parts"]))
def get_transcript(video_id):
    from youtube_transcript_api import YouTubeTranscriptApi
    rows=YouTubeTranscriptApi().fetch(video_id,languages=["zh-Hans","zh","zh-CN","zh-Hant","zh-TW","en"])
    return " ".join(x.text for x in rows)[:24000]
def main():
    out=ROOT/"creator_digest.json"
    channels=json.loads((ROOT/"youtube_channels.json").read_text(encoding="utf-8"))["channels"]
    ykey=os.getenv("YOUTUBE_API_KEY","").strip(); gkey=os.getenv("GEMINI_API_KEY","").strip()
    if not ykey or not gkey:
        print("Missing credentials; placeholder is unchanged."); return 0
    now=datetime.now(timezone.utc).astimezone(TZ); since=now-timedelta(days=7)
    videos=[]; errors=[]
    for ch in channels:
        try:
            c=yt("channels",ykey,part="contentDetails",id=ch["channel_id"]).get("items",[])
            if not c: errors.append(ch["name"]+": channel unavailable"); continue
            uploads=c[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            items=yt("playlistItems",ykey,part="snippet,contentDetails",playlistId=uploads,maxResults=20).get("items",[])
            recent=[]
            for item in items:
                s=item.get("snippet",{}); published=s.get("publishedAt") or item.get("contentDetails",{}).get("videoPublishedAt")
                if published:
                    dt=datetime.fromisoformat(published.replace("Z","+00:00")).astimezone(TZ)
                    if dt>=since: recent.append((item["contentDetails"]["videoId"],s.get("title",""),dt))
            for vid,title,dt in recent[:3]:
                if len(videos)>=20: break
                v={"channel_name":ch["name"],"channel_handle":ch.get("handle",""),"focus":ch.get("focus",[]),"video_id":vid,"title":title,"published_at":dt.isoformat(timespec="minutes"),"url":"https://www.youtube.com/watch?v="+vid}
                try:
                    caption=get_transcript(vid)
                    if not caption.strip(): raise ValueError("empty captions")
                    p=("只依据字幕，用简体中文输出 JSON 字段 summary(120字内), key_points(最多4条), sectors, ticker_mentions, stance_horizon, caveats。只转述不编造，不复制长句，不给买卖指令。\\n频道："+ch["name"]+"；影片："+title+"\\n字幕："+caption)
                    x=gemini(p,gkey)
                    v.update(summary=str(x.get("summary",""))[:600],key_points=[str(a)[:240] for a in x.get("key_points",[])[:4]],sectors=x.get("sectors",[])[:8],ticker_mentions=x.get("ticker_mentions",[])[:10],stance_horizon=str(x.get("stance_horizon","未说明"))[:100],caveats=[str(a)[:200] for a in x.get("caveats",[])[:4]],transcript_status="public_caption_available")
                except Exception as e:
                    errors.append(ch["name"]+"/"+vid+": caption/summary unavailable ("+type(e).__name__+")")
                    v.update(summary="",key_points=[],sectors=[],ticker_mentions=[],stance_horizon="未整理",caveats=["没有可用公开字幕或摘要失败"],transcript_status="caption_unavailable")
                videos.append(v)
        except Exception as e: errors.append(ch["name"]+": YouTube API failed ("+type(e).__name__+")")
    analyzed=[v for v in videos if v.get("summary")]
    week={"summary":"本周没有可用字幕摘要。","common_themes":[],"disagreements":[],"sectors_to_watch":[],"cross_check_prompts":[]}
    if analyzed:
        p=("将这些视频摘要整理为中立周报，只归纳创作者表达，不称为事实或预测。JSON字段 summary(160字内), common_themes(最多4条), disagreements(最多4条), sectors_to_watch(最多5条), cross_check_prompts(最多4条，提示需对照的官方数据/市场指标)。不提供买卖建议。\\n"+json.dumps(analyzed,ensure_ascii=False))
        try: week=gemini(p,gkey)
        except Exception as e: errors.append("weekly synthesis failed ("+type(e).__name__+")")
    result={"schema_version":1,"status":"current" if analyzed and not errors else ("partial" if videos else "no_public_videos"),
      "status_label":"部分内容未完成" if errors else ("本周观点已整理" if analyzed else "本周暂无可用字幕"),
      "generated_at":now.strftime("%Y-%m-%d %H:%M Asia/Shanghai"),"week_start":since.strftime("%Y-%m-%d"),"week_end":now.strftime("%Y-%m-%d"),
      "summary":week.get("summary",""),"common_themes":week.get("common_themes",[])[:4],"disagreements":week.get("disagreements",[])[:4],
      "sectors_to_watch":week.get("sectors_to_watch",[])[:5],"cross_check_prompts":week.get("cross_check_prompts",[])[:4],
      "videos":videos,"errors":errors[:20],"method_note":"仅处理指定公开频道近7天新发影片及可取得字幕；不保存全文。创作者观点不等于事实，应核对行情、公告及官方统计。无字幕则仅显示来源，不猜测摘要。"}
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Updated digest:",len(analyzed),"summaries"); return 0
if __name__=="__main__":
    try: sys.exit(main())
    except Exception as e: print("Failed safely:",type(e).__name__,file=sys.stderr); sys.exit(1)
