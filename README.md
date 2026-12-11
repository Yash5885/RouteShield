# RouteShield

Weather-aware route comparison for truck drivers and dispatchers. RouteShield scores the weather forecast for the truck's arrival at each checkpoint, classifies the road mileage exposed to each risk, and recommends an eligible route in the assessment's priority order. The forecast timeline is a separate view of conditions across the corridor.

[Open the hosted dashboard](https://routeshield-dispatch.vercel.app) · [API health](https://routeshield-dispatch-api.onrender.com/api/v1/health/) · [OpenAPI schema](docs/openapi.json) · [Engineering report](docs/ENGINEERING_REPORT.md) · [Walkthrough script](docs/LOOM_SCRIPT.md)

![Hosted Chicago to Indianapolis truck routes, ETA risk segments, and live corridor temperature](docs/screenshots/live-chicago.png)

[Live Dallas mobile view](docs/screenshots/live-dallas.png) · [Live Denver coverage example](docs/screenshots/live-denver.png) · [Demo checkpoint details](docs/screenshots/checkpoint.png) · [Risk Insights](docs/screenshots/risk-insights.png)

## Run locally

Use Python 3.13 and Node.js 22.12 or newer. Copy `.env.example` to `.env` at the repository root. The Colorado demo does not require an API key.

**Django, terminal 1**

```bash
python -m venv .venv
# macOS or Linux
source .venv/bin/activate
# Windows PowerShell alternative
# .\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
python backend/manage.py runserver 127.0.0.1:8000
```

**React, terminal 2**

```bash
cd frontend
npm ci
npm run dev
```

Open [the local dashboard](http://localhost:5173). For containers, run `docker compose up --build` at the repository root. The frontend proxies local API requests in either setup. Django does not require a database or migrations.

### Try the demonstration

The initial analysis uses recorded OSRM car-profile road geometries from Denver to Grand Junction and deterministic synthetic weather cells. Route 1 via I-70 is fastest and shows a Severe load escalation at checkpoint 3. Route 2 via Leadville is excluded for No Travel. Route 3 is recommended based on eligible road mileage. Use **Recalculate demo with these settings** to try a load of 40,000 lb or a different checkpoint interval in the same corridor. **Analyze Routes** submits a live trip, and **Try demo route** resets the demonstration.

### Analyze a live trip

On the hosted dashboard, live routing uses the server's HeiGIT key. Reviewers can choose an origin and destination, set a future departure in the origin timezone, and click **Analyze Routes** without creating an account or supplying a key. Chicago to Indianapolis at 10 mi is a good first check. The **Live data** indicator shows the forecast sources used for that trip.

For a local or separately hosted deployment:

1. Create a free HeiGIT key with Directions V2 and Pelias autocomplete access. Set `ORS_API_KEY` in the server environment and restart Django. Check the active [HeiGIT account quota](https://account.heigit.org/) for the key.
2. Select matching places from autocomplete or enter a city/address for the API to resolve. The API also accepts coordinates, so a dispatcher can specify verified facility locations independently of search.
3. Select the departure timezone explicitly. Enter the load weight and checkpoint interval, then select **Analyze Routes**.

| Variable | Where | Behavior |
| --- | --- | --- |
| `ORS_API_KEY` | Django | Required for live truck routing and Pelias search. |
| `DJANGO_DEBUG` | Django | Set `0` in production. Local default is `1`. |
| `DJANGO_SECRET_KEY` | Django | Required in production. Generate a long random value on Render. |
| `DJANGO_ALLOWED_HOSTS` | Django | CSV list of allowed hosts. Render's own hostname is admitted automatically. |
| `DJANGO_CORS_ORIGINS` | Django | CSV list of exact frontend origins, including scheme. |
| `VITE_API_BASE_URL` | Vercel build | Public HTTPS backend origin. Omit locally to use the Vite proxy. |
| `API_PROXY_TARGET` | Vite dev/preview | Local backend target override. Compose sets this for its private network. |

## Architecture

```mermaid
flowchart LR
    Browser["React + TypeScript / Vite"] -->|"JSON over HTTPS"| DRF["Django REST Framework"]
    Browser --> Map["MapLibre + OpenFreeMap tiles"]
    DRF --> Jobs["Bounded analysis executor"]
    Jobs --> ORS["HeiGIT · Pelias + ORS HGV"]
    Jobs --> Geo["Geometry + checkpoint ETAs"]
    Geo --> Weather["Open-Meteo forecast adapter"]
    Weather --> NDFD["NOAA/NWS NDFD fallback for U.S. trips"]
    Weather --> Risk["Pure risk engine + ranking"]
    Jobs --> Fixtures["Explicit demo fixtures"]
    DRF <--> Cache["Django cache · analysis and timeline"]
    Weather <--> ForecastCache["Hourly weather cache"]
```

```mermaid
sequenceDiagram
    participant UI as Dashboard
    participant API as Django API
    participant Job as Analysis worker
    participant WX as Weather adapter
    UI->>API: POST trip / analyze
    API-->>UI: 202 and analysis ID
    API->>Job: Resolve locations and request alternatives
    Job->>Job: Sample mileage + derive checkpoint ETAs
    Job->>WX: Batch checkpoint and corridor locations
    WX-->>Job: Hourly series, including missing values
    Job->>Job: Match ETA weather, classify intervals, rank
    UI->>API: Poll actual job stage / completed analysis
    UI->>API: Fetch corridor timeline once per analysis
    UI->>UI: Update GeoJSON source as forecast hour changes
```

Frontend packages include MapLibre GL JS, TanStack Query, React Hook Form, Zod, Tailwind CSS, Motion, Lucide, and Recharts. The backend uses Django, DRF, HTTPX, Django caches, and drf-spectacular. The browser treats itinerary edits as draft inputs until analysis is submitted.

## Routing, checkpoints, and ETAs

- Live mode uses the OpenRouteService `driving-hgv` GeoJSON endpoint at HeiGIT. The app asks for up to three alternatives within the hosted native-alternatives limit. When results are short, it tries the standard and shortest preferences, toll avoidance, and highway avoidance. Longer corridors can also request up to two HGV routes through offset waypoints. Waypoint alternatives with excessive mileage, duration, or retracing are discarded. A sampled route-corridor overlap check removes near duplicates. The UI reports the number of distinct alternatives returned. Payload weight drives the assessment's risk rules. Gross vehicle weight, dimensions, and axle weights would require additional inputs. [HeiGIT API migration](https://ask.openrouteservice.org/t/deprecating-api-openrouteservice-org-in-favour-of-api-heigit-org/7912/) · [Hosted routing restrictions](https://giscience.github.io/openrouteservice/hosted-api-restrictions) · [HGV options](https://giscience.github.io/openrouteservice/api-reference/endpoints/directions/routing-options)
- The server builds a cumulative distance and duration axis across the existing WGS84 polyline. It apportions provider step distance and duration to geometry edges by great-circle edge length, then reconciles the sums to provider totals. If usable step timing is unavailable, it uses total-duration interpolation by cumulative distance. Exact checkpoint offsets use 1,609.344 m/mile. A final checkpoint includes the partial interval and is added only once.
- The UI rejects invalid and ambiguous wall-clock times at daylight-saving transitions. The API accepts the departure as an explicit UTC-offset ISO 8601 timestamp and carries the IANA zone for display. Provider ETAs exclude individual rest breaks, service time, future closures, and live truck telematics.

## Forecast and heatmap

The API uses U.S. units for temperature and wind. Open-Meteo returns liquid rain and convective showers in millimeters for the preceding hour. RouteShield sums them and divides by 25.4 to obtain in/hr. Snowfall is newly fallen snow depth in centimeters for the preceding hour and is divided by 2.54. For an ETA between forecast hours, temperature and wind use the nearest forecast hour, with ties using the later hour. Rain and snow use the preceding-hour accumulation ending at the first forecast hour at or after ETA. For example, at 08:10 wind uses 08:00 and precipitation uses the window ending at 09:00. The checkpoint popup identifies the instantaneous match and provider. The data source indicator shows the earliest retrieval time in the loaded forecast set. [Open-Meteo variable definitions](https://open-meteo.com/en/docs)

For U.S. locations where an Open-Meteo series is unavailable, Django can fetch live NOAA/NWS National Digital Forecast Database (NDFD) forecasts. It converts sustained wind from knots to mph and divides rain or snowfall depth by the actual NDFD accumulation-window duration, generally six hours. The rates are period averages and can smooth short-lived peaks. NDFD's quantitative precipitation forecast includes the liquid equivalent of frozen precipitation. RouteShield uses phase, snowfall, and ice forecasts to avoid counting that as rain and leaves ambiguous mixed rain amounts Unknown. It interpolates between neighboring temperature or wind readings only for gaps of up to three hours. The app identifies the fallback source and resolution. Both providers can leave forecast gaps. [NDFD service](https://digital.weather.gov/xml/rest.php) · [NDFD variable definitions](https://digital.weather.gov/staticpages/definitions.php)

Open-Meteo requests sample at 0.001° in batches of up to 25 and cache results for 25 minutes. A 429 response pauses further Open-Meteo requests for at least 15 minutes and honors a longer Retry-After. NDFD batches up to 50 points at 0.01° and caches each result or missing response for an hour. The shared weather lock deduplicates concurrent misses. At most three weather requests run concurrently. Missing or invalid temperature, wind, rain, or snow leaves that checkpoint Unknown. A route with incomplete forecast coverage remains ineligible.

Separate corridor samples are spaced along each alternative and extend roughly 12 km to either side where practical. Each location contributes 49 forecast frames at hourly offsets from the UTC hour of analysis. MapLibre draws GeoJSON samples with per-variable intensity and soft edges. Neighboring samples can visually blend. This is a corridor-sampled forecast, with the resolution and uncertainty of the source model. The timeline changes the displayed frame only. It does not alter departure or ranking. Open-Meteo open access is for non-commercial use and is currently listed at 600 calls/minute and 10,000 calls/day. Locations may count separately even when batched. [Open-Meteo free access and attribution](https://open-meteo.com/en/pricing) · [OpenFreeMap setup and attribution](https://openfreemap.org/quick_start/)

## Risk and recommendation

| Hazard | Low (0) | Moderate (1) | High (2) | Severe (3) | No Travel (4) |
| --- | --- | --- | --- | --- | --- |
| Wind, mph | <25 | 25–<35 | 35–<45 | 45–<55 | ≥55 |
| Rain, in/hr | <0.10 | 0.10–<0.25 | 0.25–<0.50 | 0.50–1.00 inclusive | >1.00 |
| Snow, in/hr | <0.5 | 0.5–<1.0 | 1.0–<2.0 | 2.0–3.0 inclusive | >3.0 |

For rain and snow's overlapping lower boundaries, the more conservative class wins. Exactly 1.00 in/hr rain and 3.0 in/hr snow remain Severe. Wind at or above 55 mph is No Travel at any load. Wind at 45–<55 mph becomes No Travel above 30,000 lb. Wind at 35–<45 mph becomes Severe above 40,000 lb. The maximum applicable weather or load classification wins when the forecast fields are complete. Unknown has no numeric score. A partially known checkpoint can still carry a known No Travel condition.

Each checkpoint interval uses its worse endpoint classification. An interval touching a known No Travel condition is classified No Travel, even when another field is missing. Other intervals touching missing weather are Unknown. Mileage is accumulated per class, and the average is weighted by classified miles. Coverage is the share of miles with complete forecasts at both interval endpoints.

Eligibility requires zero No Travel miles and complete forecast coverage. This conservative gate prevents an incomplete route from benefiting from excluded Unknown miles. Eligible routes sort ascending by **Severe miles → High miles → distance-weighted average risk → duration**. Stable route IDs break exact ties. The response includes independent fastest-route comparisons, with signed high/severe mileage changes and additional travel seconds.

## REST API

Development base `http://127.0.0.1:8000/api/v1`. Content type is JSON.

| Method and path | Result |
| --- | --- |
| `GET /health/` | Readiness and whether a live routing key is configured. |
| `GET /geocode/?query=Denver` | Provider autocomplete matches. |
| `POST /trips/analyze/` | Validates input and returns `202` with a job ID. |
| `GET /trips/{id}/` | Queued/running stage, complete trip data, or structured failure. |
| `GET /trips/{id}/weather/` | Corridor sample coordinates with 49 hourly frames. |
| `GET /schema/` | OpenAPI JSON for all endpoints. |

`{"mode":"demo","checkpoint_interval_miles":25,"load_weight_lbs":42000}` starts the Colorado demo. For live, set `"mode":"live"` and supply `origin`, `destination`, `departure_time`, `timezone`, and `load_weight_lbs`. Place values may be search strings or objects with `name`, `latitude`, `longitude`. Poll until `status` is `complete` or `failed`. Results are ephemeral and expire after an hour or earlier when the instance restarts or the bounded cache evicts them. Readings in a timeline frame use `[temperature_f, wind_mph, rain_in, snow_in, combined_risk_score]`. Missing values are `null`.

## Testing and deployment

```bash
cd backend
python -m pytest -q
ruff check .
ruff format --check .
python manage.py spectacular --format openapi-json --file ../docs/openapi.json --validate --fail-on-warn

cd ../frontend
npm run lint
npm test
npm run build
npx playwright install chromium
npm run e2e
```

The repository includes GitHub Actions jobs for backend, frontend, and browser checks. The [engineering report](docs/ENGINEERING_REPORT.md) records the tested live routes, the measured browser and API results, and the requirement-by-requirement assessment checklist.

**Render** · Import the repository as a free Web Service or use `render.yaml`. For root `backend`, build with `pip install -r requirements.txt && python manage.py collectstatic --noinput`. Start with `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 120`. Set Python 3.13.12, `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, and the exact Vercel origin in `DJANGO_CORS_ORIGINS`. Add `ORS_API_KEY` privately for live mode. Use `/api/v1/health/` as the health endpoint. One Gunicorn process deliberately shares job state with HTTP request threads. [Render Django guide](https://render.com/docs/deploy-django)

**Vercel** · Import the same repository with root `frontend`, framework Vite, Node.js 22, build command `npm run build`, and output directory `dist`. Set `VITE_API_BASE_URL` to the HTTPS Render origin in the Production environment. Redeploy after changing build-time variables. [Vercel Vite guide](https://vercel.com/docs/frameworks/frontend/vite)

## Security, limits, and next steps

Provider keys remain server side. User input is validated and used only with fixed provider endpoints. The API applies request-size, queue, and per-client limits. Production enables HTTPS redirects, host validation, HSTS, and explicit CORS origins. Location data is sent to the routing and forecast providers and retained in ephemeral application results. Use facility addresses and follow the provider terms. The assessment build caps routes at 1,000 miles and requests seven days of forecast. Larger deployments would benefit from shared durable jobs, quotas at the edge, and a measured forecast freshness policy. Adding gusts, traffic, mountain passes, verified closures, and full vehicle constraints would require separate requirements and validation.

RouteShield is a decision-support demonstration. Verify routing restrictions and official road/weather advisories before dispatch.

**Attribution** · Basemap by OpenFreeMap and OpenMapTiles with data from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Live routes and geocoding by [openrouteservice / HeiGIT](https://openrouteservice.org/). Live forecast data by [Open-Meteo](https://open-meteo.com/) and [NOAA/NWS NDFD](https://digital.weather.gov/xml/), with unit conversion, sampling, and risk classification by RouteShield. Demo route geometry from [OSRM](https://project-osrm.org/) with OpenStreetMap data. Demo weather is synthetic.
