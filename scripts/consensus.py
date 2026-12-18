"""Conservative decision rule for dated, source-reviewed public analyst views.
This is a public sample, never a complete market consensus or a buy signal.
"""
from pathlib import Path
from datetime import datetime, date, timezone, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
import json, re, unicodedata
from ratings import ratings_for, price_for, positive, with_horizon

ROOT = Path(__file__).resolve().parents[1]
ALIASES = {
    'seb equities':'seb', 'seb capital markets':'seb',
    'dnb carnegie':'dnb carnegie', 'carnegie':'dnb carnegie', 'dnb markets':'dnb carnegie', 'dnb':'dnb carnegie',
    'barclays capital':'barclays', 'barclays research':'barclays',
    'bofa securities':'bank of america','bofa':'bank of america','bank of america securities':'bank of america',
    'jpmorgan':'jp morgan','jp morgan': 'jp morgan','jpmorgan chase':'jp morgan',
    'pareto':'pareto securities','shb':'handelsbanken','handelsbanken capital markets':'handelsbanken',
    'nordea markets':'nordea','abg':'abg sundal collier',
    'exane bnp paribas':'bnp paribas','bnp paribas exane':'bnp paribas',
    'efn finansmagasinet':'efn','di':'dagens industri',
}
def house_key(s):
    k = unicodedata.normalize("NFKC",s).casefold()
    k = re.sub(r"[^\w]+"," ",k).strip()
    return ALIASES.get(k,k)
def parse_date(s):
    try:
        if not isinstance(s,str): return None
        d=date.fromisoformat(s)
        return d if d.isoformat()==s else None
    except ValueError: return None
def https_url(s):
    try:
        u=urlsplit(s)
        return u.scheme=="https" and bool(u.hostname) and not u.username and not u.password
    except (ValueError,TypeError,AttributeError): return False
def valid_record(r,companies,today):
    if not isinstance(r,dict) or r.get('company') not in companies: return False
    if r.get('view') not in ('undervalued','cautious','unclear'): return False
    d=parse_date(r.get('date'))
    if not d or d>today or not https_url(r.get('url')): return False
    for field in ('house','source','argument','risk','recommendation'):
        if not isinstance(r.get(field),str) or not r[field].strip(): return False
    if not house_key(r['house']): return False
    return True
def closing_highs(data, sym, today):
    """Individual source-reviewed closing highs or dated observations; no raw price series."""
    all_highs=data.get('closing_highs',{})
    entries=all_highs.get(sym,{}) if isinstance(all_highs,dict) else {}
    result={}
    if not isinstance(entries,dict): return result
    resets=data.get('price_history_reset',{})
    reset=parse_date(resets.get(sym)) if isinstance(resets,dict) else None
    for days in (30,364):
        h=entries.get(str(days))
        if not isinstance(h,dict): continue
        start,end,peak=(parse_date(h.get(k)) for k in ('start','end','date'))
        if not all((start,end,peak)) or end>today or not start<=peak<=end or (end-start).days!=days-1: continue
        if reset and (peak<reset or (h.get('complete') is True and start<reset)): continue
        if (h.get('instrument')!=sym or h.get('currency')!='SEK' or h.get('kind')!=('closing_high' if h.get('complete') is True else 'close')
            or h.get('period_days')!=days or not positive(h.get('price')) or not https_url(h.get('url'))
            or type(h.get('complete')) is not bool or not isinstance(h.get('source'),str) or not h['source'].strip()
            or not isinstance(h.get('publication_basis'),str) or not h['publication_basis'].strip()): continue
        result[str(days)]={k:h[k] for k in ('instrument','currency','kind','period_days','start','end','date','price','source','url','complete','publication_basis')}
    return result

def compute(data,companies,today=None,market=None):
    today=today or datetime.now(ZoneInfo('Europe/Stockholm')).date()
    if not isinstance(data,dict) or data.get("schema")!=1 or not isinstance(data.get("records"),list) or not isinstance(data.get("checks"),dict):
        raise ValueError("Fel format i consensus.json")
    checked = parse_date(data.get('checked_at'))
    if not checked or checked>today: raise ValueError("Ogiltigt granskningsdatum")
    records=data['records']
    if any(not valid_record(r,companies,today) for r in records): raise ValueError("En eller flera analysrader är ogiltiga")
    # Latest view per independent house; if two different same-day views,
    # use non-positive over positive, so we never double count or overstate.
    priority={'undervalued':0,'unclear':1,'cautious':2}
    latest={}
    for r in records:
        key=(r['company'],house_key(r['house']))
        prev=latest.get(key)
        if prev is None or (r['date'],priority[r['view']])>(prev['date'],priority[prev['view']]):
            latest[key]=r
    result={}
    for sym in companies:
        c=data['checks'].get(sym,{})
        if not isinstance(c,dict): c={}
        d=parse_date(c.get('date'))
        fresh=bool(d and 0<=(today-d).days<=7 and not c.get("blocked",False) and 0<=(today-checked).days<=7)
        rs=sorted((with_horizon(r) for (s,k),r in latest.items() if s==sym and 0<=(today-parse_date(r['date'])).days<=60),key=lambda r:(r['date'],r['house']),reverse=True)
        pos=sum(r['view']=='undervalued' for r in rs); cautious=sum(r['view']=='cautious' for r in rs)
        qualified=fresh and pos>=3 and pos*3>=len(rs)*2
        status='signal' if qualified else 'stale' if not fresh else 'partial' if pos else 'none'
        result[sym]={'status':status,'positive':pos,'cautious':cautious,'unclear':len(rs)-pos-cautious,'total':len(rs),'checked_at':c.get('date') if d else None,'note':str(c.get('note','Inget kontrollerat underlag.')),'records':rs,'rating':ratings_for(data,sym,today,fresh,house_key,market),'closing_highs':closing_highs(data,sym,today)}
        resets=data.get('price_history_reset',{})
        reset=parse_date(resets.get(sym)) if isinstance(resets,dict) else None
        if reset and reset<=today: result[sym]['price_history_reset']=reset.isoformat()
    # Backward-compatible price references for older portfolio clients; all 13 symbols are also analyzed.
    extra_prices={sym: q for sym in ('ACAD.ST','AZN.ST','SAAB-B.ST') if (q:=price_for(data,sym,today,market)) is not None}
    return {'schema':1,'portfolio_prices':extra_prices,'computed_at':today.isoformat(),'reviewed_at':checked.isoformat(),'source':str(data.get('source','Öppet granskat underlag')),'scope':'Offentligt urval, inte full marknadskonsensus.','rules':{'max_age_days':60,'max_review_age_days':7,'min_positive':3,'min_fraction':'2/3'},'companies':result}

def main():
    data=json.loads((ROOT/'consensus.json').read_text(encoding='utf-8'))
    companies=json.loads((ROOT/'symbols.json').read_text(encoding='utf-8'))
    out=compute(data,companies,market=json.loads((ROOT/'market.json').read_text(encoding='utf-8')))
    p=ROOT/'signals.json'
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    tmp.replace(p)
    for k,s in out['companies'].items():
        print(f"{k}: {s['positive']}/{s['total']} uttryckliga värderingsargument · {s['status']}")

if __name__=='__main__': main()

