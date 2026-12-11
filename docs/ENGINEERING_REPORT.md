# RouteShield engineering report

## Public delivery

- [Production dashboard](https://routeshield-dispatch.vercel.app) on Vercel and [Django API health](https://routeshield-dispatch-api.onrender.com/api/v1/health/) on Render.
- [Public GitHub repository](https://github.com/Yash5885/RouteShield), [OpenAPI contract](openapi.json), and [7–8 minute Loom script](LOOM_SCRIPT.md).
- The public demo opens without credentials. A HeiGIT key with Directions V2 and Pelias permissions enables live truck routing. Add it as `ORS_API_KEY` in the [Render service's Environment settings](https://dashboard.render.com/web/srv-dcdugjuk1f9s739vatdg/env), save, and deploy. The key stays on the backend.
- A walkthrough video still needs to be recorded. The script follows the hosted demo, including Route 1 checkpoint 3 and the Route 2 No Travel exclusion.

## Implementation and acceptance

| Requirement | Implementation and verification |
| --- | --- |
| Full-stack React and Django | Vercel served the React build. A Playwright browser submitted the demo to the live Render API, polled the completed job, and received the corridor forecast. |
| Three road-following alternatives | The demo shows three recorded Colorado road routes. Live uses ORS `driving-hgv`, with provider alternatives and documented fallback preferences. Mocked contract tests cover deduplication and fewer results. Credentialed HGV requests are pending a HeiGIT key. |
| 10 / 25 / 50 mile sampling and ETA forecasts | Geodesic interpolation over complete route geometry, distance-calibrated checkpoints, provider step timing, and UTC-normalized storage. Tests cover exact destinations, partial intervals, short routes, timing fallback, and DST. |
| Weather integration | A direct Open-Meteo call returned 168 hourly forecasts per location for two Colorado locations. The weather adapter matched a non-hour ETA using real provider data. Integration tests cover gaps, malformed responses, retry, timeout, and rate limits. |
| Risk and load thresholds | Deterministic threshold rules, individual and combined classification, interval mileage conservation, distance-weighted average, and explicit Unknown coverage. Boundary tests include the exact load, wind, rain, and snow cutoffs. |
| Recommendation | Safety eligibility gate, lexicographic Severe/High/average/duration comparison, stable tie resolution, and independent fastest-route comparison. Confirmed the hosted demo recommends Route 3 and excludes Route 2. |
| Interactive map and weather timeline | MapLibre route/card selection, clickable checkpoints and keyboard inspector, risk and weather layers, 49 buffered-sample frames, playback, speed, reset, and absolute timestamps. Browser tests verified timeline interactions without weather refetches. |
| Responsive dashboard | Dark and light modes, desktop, tablet, and narrow mobile inspection. Confirmed full map canvas, mobile containment, visible risk labels, and checkpoint details. |
| API and deployment | Validated OpenAPI JSON, explicit HTTPS CORS, server-side secrets, Render and Vercel configuration, Node and Python lockfiles, and GitHub Actions. |
| Walkthrough | Script prepared. Loom recording pending. |

## Checks executed

| Check | Outcome |
| --- | --- |
| pytest and pytest-django | 69 passed locally. Backend suite also passed on GitHub Actions. |
| Vitest and Testing Library | 6 passed locally and on GitHub Actions. |
| Playwright | 3 passed locally in Edge and on GitHub Actions in Chromium. |
| Production build | TypeScript and Vite passed locally, in CI, and in the Vercel production build. Rollup reported two non-blocking pure-annotation warnings from Zod. |
| Ruff, ESLint, OpenAPI validation | Passed. |
| npm audit | Zero reported vulnerabilities at verification. |
| Hosted smoke test | Verified production page, live API HTTP 200, demo acceptance HTTP 202, result HTTP 200, and weather HTTP 200. Inspected checkpoint 3's load rule, moved forecast to +24h, and opened Risk Insights. |
| Docker setup | `docker compose config --quiet` passed. The local Docker Desktop engine was unavailable for a container run. |

## Local startup

At the repository root, run `docker compose up --build`, then open [localhost:5173](http://localhost:5173). For native setup, follow the [two-terminal startup commands](../README.md#run-locally). Python 3.13 and Node.js 22.12 or newer are supported.

The demo needs no environment variables locally. Live mode requires `ORS_API_KEY`. A production API also needs `DJANGO_DEBUG=0`, a generated `DJANGO_SECRET_KEY`, and the exact Vercel origin in `DJANGO_CORS_ORIGINS`. Set `VITE_API_BASE_URL` to the Render origin in Vercel. The [deployment instructions](../README.md#testing-and-deployment) give the exact build and Gunicorn commands.

## Operating limits

The free Render service can cold-start after inactivity. One Gunicorn process shares a bounded in-memory job queue and cache, so in-flight work and retained analyses expire on restarts. Render's public Git source may require a manual deploy after code changes. The provider controls how many distinct live routes are available. Weather cells and ETA timing are estimates, and the submitted payload weight drives risk escalation without implying complete truck restrictions. See the README for measurement, sampling, attribution, and free-tier details.
