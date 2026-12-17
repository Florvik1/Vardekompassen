"""Public company RSS metadata + optional licensed daily closing-price JSON.
No web scraping of quotes, no inferred prices, no full news articles.
"""
import datetime as dt
import email.utils
import json
import math
import os
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo
from html import unescape

ROOT = Path(__file__).resolve().parents[1]
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
TODAY = NOW.astimezone(ZoneInfo("Europe/Stockholm")).date()

def secure_url(s):
    try:
        p = urllib.parse.urlsplit(s)
        return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password
    except (ValueError, TypeError, AttributeError):
        return False

def get(url, headers=None):
    if not secure_url(url):
        raise ValueError("HTTPS required")
    req = urllib.request.Request(url, headers={"User-Agent":"Vardekompassen/7.4 (public RSS reader)", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        if not secure_url(resp.geturl()):
            raise ValueError("Insecure redirect")
        content = resp.read(4_000_001)
        if len(content)>4_000_000:
            raise ValueError("Response too large")
        return content

def read_rss(blob, company):
    root = ET.fromstring(blob)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Not RSS")
    result = []
    for item in root.findall("./channel/item"):
        title = " ".join(unescape(item.findtext("title") or "").split())
        link = (item.findtext("link") or "").strip()
        try:
            date = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
            if not date.tzinfo or date > NOW + dt.timedelta(minutes=5):
                continue
        except (ValueError, TypeError, AttributeError):
            continue
        if not title or not secure_url(link):
            continue
        result.append({"company":company, "title":title[:350], "url":link, "date":date.astimezone(UTC).isoformat(), "source":"Bolagets pressmeddelande"})
    return result

def fetch_company(c):
    if not c.get('feed'):
        return c['id'], [], 'Pressrum via länk; ingen verifierad RSS ännu'
    try:
        items = read_rss(get(c["feed"], {"Accept":"application/rss+xml, application/xml, text/xml"}), c["id"])
        if not items:
            return c["id"], [], "RSS svarade men inga giltiga poster"
        return c["id"],items,f"OK · {len(items)} pressmeddelanden"
    except Exception as ex:
        return c["id"], [], "RSS-hämtning misslyckades ("+type(ex).__name__+")"

def validate_quote(q):
    if not isinstance(q,dict):
        return None
    price=q.get("price")
    if type(price) not in (int,float) or not math.isfinite(price) or price<=0:
        return None
    if q.get("currency")!="SEK" or q.get("kind")!="close" or not secure_url(q.get("source")):
        return None
    try:
        date=dt.date.fromisoformat(q["date"])
        if date.isoformat()!=q["date"] or date>TODAY or date.weekday()>4:
            return None
    except (ValueError,TypeError,KeyError):
        return None
    return {"price":price,"currency":"SEK","kind":"close","date":date.isoformat(),"source":q["source"]}

def main():
    p=ROOT/"market.json"
    old=json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    companies=json.loads((ROOT/"companies.json").read_text(encoding="utf-8"))
    symbols={c["id"] for c in companies}
    quotes={k:v for k,q in old.get("quotes",{}).items() if k in symbols and (v:=validate_quote(q))}
    status="Ingen godkänd automatisk slutkurskälla konfigurerad. Externa kurslänkar och egen registrering fungerar."
    url=os.getenv("MARKET_FEED_URL","")
    if url and os.getenv("ALLOW_PUBLICATION","").lower()=="yes":
        try:
            token=os.getenv("MARKET_FEED_TOKEN","")
            payload=json.loads(get(url,{"Accept":"application/json",**({"Authorization":"Bearer "+token} if token else {})}))
            count=0
            for symbol in symbols:
                q=validate_quote(payload.get("quotes",{}).get(symbol))
                if q and (symbol not in quotes or q["date"]>=quotes[symbol]["date"]):
                    quotes[symbol]=q
                    count+=1
            status=f"{count} av {len(symbols)} giltiga slutkurser mottagna. Äldre verifierade uppgifter behålls."
        except Exception as ex:
            status=f"Kurshämtning misslyckades ({type(ex).__name__}). Tidigare daterade kurser behålls."
    news={(n["company"],n["url"]):n for n in old.get("news",[]) if n.get("company") in symbols and secure_url(n.get("url")) and n.get("date") and n.get("title")}
    # Retain earlier verified items if a feed fails, and cap per issuer.
    news_status={}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for symbol,items,result in pool.map(fetch_company,companies):
            news_status[symbol]=result
            print(symbol, result, flush=True)
            for item in items:
                news[(symbol,item["url"])]=item
    kept=[]
    for symbol in sorted(symbols):
        kept.extend(sorted((n for n in news.values() if n["company"]==symbol),key=lambda n:n["date"],reverse=True)[:30])
    out={"checked_at":NOW.isoformat(),"quotes":quotes,"status":status,
         "news":sorted(kept,key=lambda n:n["date"],reverse=True),"news_status":news_status}
    temp=p.with_suffix(".tmp")
    temp.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(p)
    print(status, "\nNyheter:",len(kept),"· källor:",sum(v.startswith("OK") for v in news_status.values()),"/",len(companies))
if __name__=="__main__":
    main()

