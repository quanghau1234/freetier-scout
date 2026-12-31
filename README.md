# FreeTier Scout

An agent for indie developers who miss useful free API credits and tools
buried in noisy posts. Paste links or connect public feeds; the LLM
(Step 5 on StepFun) extracts each offer and verifies card/phone
requirements, quota, expiry and eligibility, dedupes repeats, and ranks
alerts by value and deadline.

## Run

```bash
export SCOUT_API_BASE=https://api.stepfun.ai/v1
export SCOUT_API_KEY=...        # StepFun API key
export SCOUT_MODEL=step-5
python3 scout.py examples/sample-posts.txt
# -> output/offers.json + output/dashboard.html
```

Any OpenAI-compatible endpoint works via the same env vars, which is how
development/testing is done before hackathon credits land.

## Pipeline

1. Extract — structured JSON per post (value, quota, barriers, deadline).
2. Verify — rule-based flags (card / phone / reply-to-claim / missing info).
3. Dedupe + rank — by value, urgency and barrier score.
4. Act — dashboard with evidence and a one-tap claim checklist per offer.

Built for the StepUp Hackathon (Agents track) by Atri Studio.
