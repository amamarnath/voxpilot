# Local API

Start from the root with `uv run --locked python -m scripts.start_local --no-browser`. 
Visit http://127.0.0.1:8012/docs for the generated OpenAPI documentation. The persistent local profile uses SQLite plus Alembic. Demo accounts and commands are in README.

Example in PowerShell using only fictional data:
```powershell
$b = 'http://127.0.0.1:8012'
$h = @{Origin=$b}
Invoke-RestMethod "$b/v1/demo/login" -Method Post -Headers $h -ContentType 'application/json' -Body '{"alias":"customer-a","access_code":"demo-a-2468"}' -SessionVariable vp
$c = Invoke-RestMethod "$b/v1/calls" -Method Post -Headers $h -WebSession $vp -ContentType 'application/json' -Body '{}'
$t = Invoke-RestMethod "$b/v1/calls/$($c.call_id)/turns" -Method Post -Headers $h -WebSession $vp -ContentType 'application/json' -Body (@{event_id=[guid]::NewGuid().ToString('n');version=$c.version;text='Friday 10 AM'} | ConvertTo-Json)
$t
```
The booking is only a proposal; confirm against the returned version using exact affirmative and a new event ID. Reuse the same event ID and original revision on retry. An operator has a separate login cookie and may read/claim/release review tickets. No real payment or telephone call.

## Observability & safety endpoints

- `GET /metrics` — Prometheus text exposition (`0.0.4`) with bounded counters, gauges, and latency histograms (no PII or transcripts).
- `GET /v1/operator/traces?limit=50` — Operator-authenticated recent redacted W3C distributed trace spans.
- `GET /v1/operator/events` — Operator-authenticated Server-Sent Events (SSE) stream of redacted call, barge-in, audio-quality, and handoff events.
- `traceparent` / `x-trace-id` — W3C Trace Context headers propagated on HTTP responses.
- `429 RATE_LIMITED` + `Retry-After` — Token bucket protection on `POST /v1/calls` (keyed by client host) and `POST /v1/calls/{call_id}/turns` (keyed by session cookie).
