# Deployment — CP6

## Status

Deployed successfully on Railway. The `k5-day14-agent` service and managed Redis are in the same project; deployment status is `SUCCESS`.

## Planned deployment

- Platform: Railway
- Source directory: `06-lab-complete/`
- Build: `06-lab-complete/Dockerfile`, selected by `06-lab-complete/railway.toml`
- Health check: `GET /health`
- Managed Redis: `REDIS_URL` references `${{Redis.REDIS_URL}}`
- Secrets: a random 256-bit `AGENT_API_KEY` is set in Railway Variables. Its value is in ignored `06-lab-complete/.env.local` for local verification and is not tracked.
- Public domain: https://k5-day14-agent-production-b71bbd83.up.railway.app

## Verification

| Request | Expected | Observed |
|---|---:|---:|
| `GET /health` | 200 | 200 |
| `GET /ready` | 200 | 200 |
| `POST /ask` without `X-API-Key` | 401 | 401 |
| `POST /ask` with an invalid `X-API-Key` | 401 | 401 |
| `POST /ask` with `X-API-Key` | 200 | 200 |

Railway CLI warned that legacy `railway.toml` Config as Code is deprecated after 2026-12-01. It remains in use for this checkpoint because the lab asks for this file; migrate before relying on it after that date.

Screenshots: [dashboard](screenshots/dashboard.png), [live health endpoint](screenshots/running.png), and [public endpoint test results](screenshots/test.png). The full Railway service/deployment view is [railway-deployment.png](screenshots/railway-deployment.png).
