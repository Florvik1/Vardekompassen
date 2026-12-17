"""One-device Web Push. All subscription material is a GitHub secret.
Only a newly qualifying consensus sends a notification (or explicit test).
"""
import json, os, sys, tempfile, re
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime
from zoneinfo import ZoneInfo
from consensus import compute

ROOT = Path(__file__).resolve().parents[1]
APP = "https://florvik1.github.io/Vardekompassen/"
def allowed_endpoint(url):
    try:
        p=urlsplit(url)
        host=p.hostname or ""
        return (p.scheme=="https" and not p.username and not p.password and
            (host=="push.apple.com" or host.endswith(".push.apple.com") or host=="fcm.googleapis.com" or host=="updates.push.services.mozilla.com"))
    except (ValueError,TypeError): return False

def read_json(name): return json.loads((ROOT/name).read_text(encoding="utf-8"))

def candidates(data, state):
    active=state.get("active",{})
    return [(sym,kind,s if kind=="value" else s["rating"]) for sym,s in data["companies"].items() for kind,key,status in (("value",sym,s["status"]),("rating",sym+":rating",s.get("rating",{}).get("status"))) if status=="signal" and not active.get(key,False)]

def send(config,payload):
    # Avoid logging endpoints, keys, or third-party errors containing secrets.
    from pywebpush import webpush
    subscription=config["subscription"]
    if not allowed_endpoint(subscription.get("endpoint")):
        raise ValueError("Unsupported push endpoint")
    contact=config.get("contact_email","")
    if not isinstance(contact,str) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",contact):
        raise ValueError("Invalid contact email")
    pem=config["vapid_private_key"]
    if not isinstance(pem,str) or not pem.startswith("-----BEGIN PRIVATE KEY-----"):
        raise ValueError("Invalid VAPID key")
    fd,path=tempfile.mkstemp(suffix=".pem")
    try:
        with os.fdopen(fd,"w") as f: f.write(pem)
        webpush(subscription_info=subscription, data=json.dumps(payload,ensure_ascii=False), vapid_private_key=path,
                vapid_claims={"sub":"mailto:"+contact}, ttl=3600, timeout=20)
    finally:
        try: os.unlink(path)
        except OSError: pass

def save_state(p,state):
    temp=p.with_suffix(".tmp")
    temp.write_text(json.dumps(state,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(p)
def main():
    raw=os.environ.get("VK_PUSH_CONFIG","")
    test=os.environ.get("VK_TEST_PUSH","").lower()=="true"
    if not raw:
        print("Push ej aktiverat. GitHub Secret VK_PUSH_CONFIG saknas.")
        return 2 if test else 0
    try:
        config=json.loads(raw)
        if test:
            send(config,{"title":"Värdekompassen 7.4 – TEST","body":"Testnotis. Ingen aktie har klassats som undervärderad av detta test.","url":APP,"tag":"vk-test"})
            print("Testmeddelande accepterat av push-tjänsten. Kontrollera iPhone.")
            return 0
        # Always recompute on the current date, never trust stale derived data.
        companies=read_json("symbols.json")
        data=compute(read_json("consensus.json"),companies,market=read_json("market.json"))
        names={c["id"]:c["name"] for c in read_json("companies.json")}
        p=ROOT/"push_state.json"
        state=json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        prev=state.get("active",{})
        active={key: bool(prev.get(key,False)) for sym in companies for key in (sym,sym+":rating")}
        # Only reset after a fresh reviewed result no longer qualifies; stale
        # or blocked data don't trigger re-notifications after recovery.
        for sym,s in data["companies"].items():
            if s["status"] in ("partial","none"): active[sym]=False
            if s.get("rating",{}).get("status")=="none": active[sym+":rating"]=False
        failed=False
        for sym,kind,s in candidates(data,{"active":active}):
            try:
                key=sym if kind=="value" else sym+":rating"
                message=(f"{s['positive']} av {s['total']} oberoende bedömningar i det öppna urvalet pekar på för låg värdering." if kind=="value" else f"{s['buy']} av {s['total']} köpbedömningar; medianriktkurs {s['upside']:+.1f}% mot daterad referenskurs i öppet urval.")
                send(config,{"title":f"Värdekompassen: {names.get(sym,sym)}",
                             "body":message+" Läs källor och risker. Inte ett köpråd.",
                             "url":APP+"?bolag="+sym,"tag":"vk-"+key})
                active[key]=True
                print(f"{sym}: notis accepterad.")
            except Exception:
                failed=True
                print(f"{sym}: leverans misslyckades; försök igen nästa körning.")
        save_state(p,{"active":active})
        if not failed: print("Pushkontroll klar. Inga upprepade aktiva signaler skickades.")
        return 1 if failed else 0
    except Exception:
        print("Pushkonfiguration eller leverans misslyckades. Kontrollera hemligheten och iPhones prenumeration.")
        return 1
if __name__=="__main__": sys.exit(main())

