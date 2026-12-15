import json, os, datetime, urllib.request, urllib.parse, math
from pathlib import Path
p=Path('market.json'); old=json.loads(p.read_text()) if p.exists() else {}; symbols=json.loads(Path('symbols.json').read_text()); now=datetime.datetime.now(datetime.timezone.utc); out={'checked_at':now.isoformat(),'quotes':old.get('quotes',{}),'status':'Ingen godkänd datakälla konfigurerad.'}
# Contract: HTTPS endpoint returning quotes keyed by Yahoo-style symbol; only use with explicit publication rights.
url=os.environ.get('MARKET_FEED_URL',''); token=os.environ.get('MARKET_FEED_TOKEN','')
if url and os.environ.get('ALLOW_PUBLICATION')=='yes':
 try:
  if urllib.parse.urlparse(url).scheme!='https': raise ValueError('HTTPS required')
  req=urllib.request.Request(url,headers={'Accept':'application/json',**({'Authorization':'Bearer '+token} if token else {})})
  with urllib.request.urlopen(req,timeout=25) as r: payload=json.load(r)
  count=0
  for sym in symbols:
   q=payload.get('quotes',{}).get(sym,{})
   v=q.get('price'); date=q.get('date'); source=q.get('source')
   if type(v) not in (int,float) or not math.isfinite(v) or v<=0 or q.get('currency')!='SEK' or not isinstance(source,str) or not source.strip(): continue
   try:
    dt=datetime.datetime.fromisoformat(date.replace('Z','+00:00'))
    if dt.tzinfo is None or dt>now+datetime.timedelta(minutes=5): continue
    prev=out['quotes'].get(sym,{}).get('date')
    if prev and dt<datetime.datetime.fromisoformat(prev.replace('Z','+00:00')): continue
   except (ValueError,TypeError,AttributeError): continue
   out['quotes'][sym]={'price':v,'date':date,'source':source,'currency':'SEK'};count+=1
  out['status']=f'{count} kurser mottagna; tidigare daterade kurser behålls.'
 except Exception as e: out['status']='Hämtning misslyckades ('+type(e).__name__+'). Tidigare kurser behålls.'
p.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
