#!/usr/bin/env python3
"""FreeTier Scout: extract & verify free AI credit offers from noisy posts.

Pipeline: post text -> LLM extraction (structured JSON) -> rule-based
verification (card/phone/expiry/eligibility flags) -> dedupe -> rank by
value & deadline -> dashboard HTML + claim checklist.

LLM backend is pluggable via env: SCOUT_API_BASE / SCOUT_API_KEY / SCOUT_MODEL
(OpenAI-compatible). Step 5 via StepFun is the hackathon target; any
OpenAI-compatible endpoint works for development.
"""
import json, os, re, sys, urllib.request, hashlib
from datetime import datetime, timezone

API_BASE = os.environ.get("SCOUT_API_BASE", "https://api.stepfun.ai/v1")
API_KEY = os.environ.get("SCOUT_API_KEY", "")
MODEL = os.environ.get("SCOUT_MODEL", "step-5")

EXTRACT_PROMPT = """You extract free-credit / free-tier offers from a social post.
Return ONLY a JSON object with keys:
title, provider, value_usd (number or null), quota (string or null),
requires_card (true/false/null), requires_phone (true/false/null),
requires_reply (true/false/null), eligibility (string or null),
deadline (ISO date or null), claim_url (string or null),
risk_flags (array of short strings), summary (one sentence).
Use null when the post does not say. Do not invent facts."""

def llm_extract(text):
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": EXTRACT_PROMPT},
            {"role": "user", "content": text[:6000]},
        ],
        "temperature": 0,
    }).encode()
    req = urllib.request.Request(
        API_BASE.rstrip("/") + "/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {API_KEY}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.load(r)
    content = out["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", content, re.S)
    return json.loads(m.group(0)) if m else {"summary": content[:200]}

def verify(offer):
    """Rule-based checks the LLM should not be trusted with alone."""
    flags = list(offer.get("risk_flags") or [])
    if offer.get("requires_card"): flags.append("card required")
    if offer.get("requires_phone"): flags.append("phone verification")
    if offer.get("requires_reply"): flags.append("reply-to-claim")
    if not offer.get("deadline"): flags.append("no deadline stated")
    if not offer.get("claim_url"): flags.append("no claim link")
    offer["risk_flags"] = sorted(set(flags))
    # barrier score: lower is easier to claim
    offer["barrier"] = sum(bool(offer.get(k)) for k in
                           ("requires_card", "requires_phone", "requires_reply"))
    return offer

def rank(offers):
    def key(o):
        days = 999
        if o.get("deadline"):
            try:
                d = datetime.fromisoformat(str(o["deadline"]).replace("Z", "+00:00"))
                if d.tzinfo is None: d = d.replace(tzinfo=timezone.utc)
                days = max((d - datetime.now(timezone.utc)).days, 0)
            except ValueError:
                pass
        value = o.get("value_usd") or 0
        urgency = 1.0 / (1 + days)
        return -(value * (1 + urgency) / (1 + o.get("barrier", 0)))
    return sorted(offers, key=key)

def dedupe(offers):
    seen, out = set(), []
    for o in offers:
        h = hashlib.sha1(((o.get("provider") or "") + (o.get("title") or "")).lower().encode()).hexdigest()
        if h not in seen:
            seen.add(h); out.append(o)
    return out

def checklist(o):
    steps = []
    if o.get("claim_url"): steps.append(f"Open {o['claim_url']}")
    if o.get("requires_reply"): steps.append("Reply in the thread as instructed (get approval first)")
    if o.get("requires_card"): steps.append("Bind card only if $0 due today; set cancellation immediately")
    if o.get("requires_phone"): steps.append("Phone verification needed")
    steps.append("Verify quota landed in account before spending")
    if o.get("deadline"): steps.append(f"Claim before {o['deadline']}")
    return steps

def dashboard(offers, path):
    rows = ""
    for o in offers:
        flags = ", ".join(o.get("risk_flags") or []) or "none"
        steps = "".join(f"<li>{s}</li>" for s in checklist(o))
        rows += f"""<article><h2>{o.get('title','(untitled)')}</h2>
<p>{o.get('summary','')}</p>
<ul><li>Provider: {o.get('provider')}</li><li>Value: ${o.get('value_usd')}</li>
<li>Quota: {o.get('quota')}</li><li>Deadline: {o.get('deadline')}</li>
<li>Barrier score: {o.get('barrier')}</li><li>Risk flags: {flags}</li></ul>
<h3>Claim checklist</h3><ol>{steps}</ol></article>"""
    html = f"<!doctype html><meta charset=utf-8><title>FreeTier Scout</title><h1>FreeTier Scout</h1>{rows}"
    open(path, "w").write(html)

def main():
    posts = []
    for p in sys.argv[1:]:
        posts.append(open(p).read())
    if not posts:
        posts = [sys.stdin.read()]
    offers = [verify(llm_extract(t)) for t in posts if t.strip()]
    offers = rank(dedupe(offers))
    os.makedirs("output", exist_ok=True)
    json.dump(offers, open("output/offers.json", "w"), indent=2, ensure_ascii=False)
    dashboard(offers, "output/dashboard.html")
    print(json.dumps(offers, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()

# --- feed ingestion -------------------------------------------------------
def fetch_feed(url):
    """Fetch a public page/feed and return plain text for extraction."""
    req = urllib.request.Request(url, headers={"User-Agent": "FreeTierScout/0.1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8", "ignore")
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()
