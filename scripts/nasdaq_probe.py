import urllib.request, urllib.parse, re, json, datetime, csv, io, zipfile
from html.parser import HTMLParser
from pathlib import Path
BASE='https://tradereports.nasdaq.com/shares/trade-reports/post-trade'
class Links(HTMLParser):
 def __init__(self): super().__init__(); self.links=[]
 def handle_starttag(self,tag,attrs):
  if tag=='a':
   h=dict(attrs).get('href',''); u=urllib.parse.urljoin(BASE,h)
   if urllib.parse.urlparse(u).hostname=='tradereports.nasdaq.com' and re.search(r'post.?trade|\.csv|\.zip',u,re.I) and u!=BASE: self.links.append(u)
def fetch(url):
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Vardekompassen non-commercial diagnostic/1.0'}),timeout=30) as r:
  if urllib.parse.urlparse(r.geturl()).hostname!='tradereports.nasdaq.com': raise ValueError('Unexpected host')
  return r.read(12_000_001)
result={'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source':BASE,'status':'','links':[],'columns':[]}
try:
 html=fetch(BASE).decode('utf-8','replace'); p=Links(); p.feed(html)
 links=list(dict.fromkeys(p.links)); result['links']=links[:10]; candidates=[u for u in links if re.search(r'\d{4}-\d{2}-\d{2}|\.csv|\.zip',u,re.I)]
 if not candidates: result['status']='No report links detected; inspect portal or wait for trading hours.'
 else:
  u=sorted(candidates,reverse=True)[0]; raw=fetch(u)
  if raw.startswith(b'PK'):
   with zipfile.ZipFile(io.BytesIO(raw)) as z:
    f=next(x for x in z.infolist() if x.filename.lower().endswith('.csv') and x.file_size<12_000_000); raw=z.read(f)
  s=raw.decode('utf-8-sig'); dialect=csv.Sniffer().sniff(s[:8192],delimiters=',;\t|'); result['columns']=next(csv.reader(io.StringIO(s),dialect)); result['status']='CSV header read; mapping and publication review still required.'
except Exception as e: result['status']=type(e).__name__+': '+str(e)[:250]
Path('nasdaq-diagnostic.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n'); print(json.dumps(result,ensure_ascii=False,indent=2))
