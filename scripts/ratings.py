"""Public, dated analyst observations, not a licensed market-consensus feed."""
from datetime import date
from statistics import median
import math
from urllib.parse import urlsplit

def day(x):
    try:
        d=date.fromisoformat(x)
        return d if d.isoformat()==x else None
    except (TypeError, ValueError): return None
def valid_url(x):
    try:
        u=urlsplit(x)
        return u.scheme=='https' and bool(u.hostname) and not u.username and not u.password
    except (TypeError,ValueError,AttributeError): return False
def positive(x): return type(x) in (float,int) and math.isfinite(x) and x>0
def age(x,today):
    d=day(x)
    return (today-d).days if d else 99999
def price_for(data,sym,today,market=None):
    p=data.get('prices',{}).get(sym)
    # Approved market data can supersede a manually researched public reference.
    q=(market or {}).get('quotes',{}).get(sym)
    if isinstance(q,dict) and q.get('kind')=='close':
        q={**q,'url':q.get('source'),'source':'Godkänd slutkurskälla','instrument':sym}
    def valid_price(p): return isinstance(p,dict) and p.get('instrument')==sym and p.get('currency')=='SEK' and p.get('kind')=='close' and positive(p.get('price')) and valid_url(p.get('url')) and isinstance(p.get('source'),str) and bool(p['source'].strip()) and 0<=age(p.get('date'),today)
    ps=[x for x in (p,q) if valid_price(x)]
    return max(ps,key=lambda x:x['date']) if ps else None

def ratings_for(data,sym,today,fresh,house_key,market=None):
    latest={}
    for r in data.get('ratings',[]):
        if not isinstance(r,dict) or r.get('company')!=sym: continue
        if not isinstance(r.get('house'),str) or not r['house'].strip() or not valid_url(r.get('url')) or not isinstance(r.get('source'),str) or not r['source'].strip(): continue
        if r.get('recommendation') not in ('buy','hold','sell') or not 0<=age(r.get('date'),today)<=60: continue
        # A stock-specific rating must be expressly matched to its share class.
        if r.get('instrument')!=sym: continue
        k=house_key(r['house'])
        p=latest.get(k)
        if p is None or (r['date'],{'buy':0,'hold':1,'sell':2}[r['recommendation']])>(p['date'],{'buy':0,'hold':1,'sell':2}[p['recommendation']]): latest[k]=r
    rs=sorted(latest.values(),key=lambda r:(r['date'],r['house']),reverse=True)
    total=len(rs); counts={k:sum(r['recommendation']==k for r in rs) for k in ('buy','hold','sell')}
    targets=[r['target'] for r in rs if r.get('currency')=='SEK' and positive(r.get('target'))]
    med=median(targets) if targets else None
    price=price_for(data,sym,today,market)
    price_fresh=bool(price and age(price['date'],today)<=5)
    upside=(med/price['price']-1)*100 if med is not None and price else None
    review=data.get('rating_checks',{}).get(sym,{})
    reviewed=review.get('ready') is True and 0<=age(review.get('date'),today)<=7
    complete=total>=5 and len(targets)==total and price_fresh and reviewed
    qualified=fresh and complete and counts['buy']*10>=total*7 and med>=price['price']*1.20-1e-10
    status='signal' if qualified else 'stale' if not fresh or (price and not price_fresh) else 'insufficient' if not complete else 'none'
    return {'status':status,'total':total,**counts,'median':med,'target_count':len(targets),'price':price,'price_fresh':price_fresh,'reviewed':reviewed,'note':str(review.get('note','Inget kontrollerat helhetsurval.')),'upside':upside,'records':rs}

