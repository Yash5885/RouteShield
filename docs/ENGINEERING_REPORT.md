# RouteShield production-readiness audit

Audit conducted 12 December 2026 (India Standard Time). The browser tests used UTC timestamps and selected each trip's local departure timezone.

## Public delivery

| Resource | Link |
| --- | --- |
| Public repository | [GitHub](https://github.com/Yash5885/RouteShield) |
| Hosted frontend | [RouteShield](https://routeshield-dispatch.vercel.app) |
| Hosted backend | [Render API](https://routeshield-dispatch-api.onrender.com/api/v1/health/) |
| API contract | [OpenAPI JSON](openapi.json) |
| Walkthrough | [Eight-minute Loom script](LOOM_SCRIPT.md) |
| Setup and architecture | [README](../README.md) |

## Live verification

Render health returned HTTP 200 with `live_configured: true` and no credential value. Four fresh browser sessions used the hosted service without a reviewer account or key. Pelias gave exact city selections for both ends of each trip, including keyboard selection at origin. The server used `https://api.heigit.org/pelias/v1/autocomplete` and `https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson` and sent its key in the server-side Authorization header. Every returned route identified `driving-hgv` and had road geometry and provider-segment timing. The client bundle and browser requests contained no HeiGIT credential. [HeiGIT endpoint migration](https://ask.openrouteservice.org/t/deprecating-api-openrouteservice-org-in-favour-of-api-heigit-org/7912/) · [Hosted alternatives limits](https://giscience.github.io/openrouteservice/hosted-api-restrictions)

All four trips used a departure of **2026-12-11 23:00 UTC**, entered as the corresponding future local time in the planner.

| Live corridor | Checkpoint spacing | Distinct HGV routes | Checkpoints per route | Forecast coverage per route | Corridor samples with data at 0 / +24 / +48h | Analysis completion |
| --- | ---: | ---: | --- | --- | --- | ---: |
| Chicago → Indianapolis | 10 mi | 3 | 20 / 19 / 22 | 100% / 100% / 100% | 77 / 77 / 77 | 7.9 s |
| Denver → Salt Lake City | 25 mi | 3 | 22 / 21 / 25 | 100% / 100% / 91.3% | 104 / 104 / 104 | 13.7 s |
| Dallas → Houston | 50 mi | 3 | 6 / 6 / 7 | 100% / 100% / 100% | 99 / 99 / 99 | 4.2 s |
| New York → Boston | 25 mi | 3 | 10 / 10 / 12 | 100% / 100% / 100% | 96 / 96 / 96 | 16.4 s |

All four selected Route 1. Denver's Route 3 remained ineligible because of incomplete forecasts. Dallas's third alternative followed TX-19. Every row used NOAA/NWS NDFD for the live weather checks. A corridor sample counts as available when it has at least one observed forecast variable for the selected hour.

Coverage is the share of road mileage with complete checkpoint forecasts at both ends of each interval. The browser audit independently checked mileage increments, exact destination mileage, the ETA order, the provider duration at arrival, risk thresholds, interval classifications, risk mileage conservation, and the ranking key. It observed the temperature layer change between hour 0 and hour 48, checked playback, and verified that scrubbing caused no new weather request. No tested live checkpoint triggered a load escalation or No Travel. Those paths were verified against exact boundary cases and the separately labeled Colorado demo.

The initial production sweep reproduced Open-Meteo HTTP 429 errors in Render logs. The original app withheld recommendations and marked every unclassified interval Unknown. The audited release honors the retry delay, stops sending batches during cooldown, and uses real NOAA/NWS forecasts for U.S. coverage where Open-Meteo is unavailable. A direct Open-Meteo check outside Render returned 168 hourly records at each of two locations. NOAA precipitation uses six-hour averages converted to in/hr. Ambiguous mixed rain remains Unknown; snowfall depth and the liquid equivalent of frozen precipitation are treated separately. [Open-Meteo forecast reference](https://open-meteo.com/en/docs) · [NDFD variable definitions](https://digital.weather.gov/staticpages/definitions.php)

## Desktop, tablet, and mobile

- Tested the hosted app at 1440 px desktop, 820 px tablet, and 390 px mobile. Checked dark and light themes, tile rendering, route selection, zoom and fit, the checkpoint inspector, playback, and Risk Insights. Returning from Risk Insights preserves the last analyzed trip.
- The browser run recorded zero page or console errors and zero unexpected failed requests across the four successful sessions. Measured DOMContentLoaded ranged from 0.66 to 1.82 seconds. Analysis time includes submitting, polling, and retrieving the completed job. These are observations from one test run and exclude cold-start measurement.
- Slower polling reduces status traffic. Weather comes from one cached response per trip. MapLibre updates the existing forecast source instead of rebuilding the map on each frame. An unavailable forecast leaves uncovered route mileage Unknown and disables playback when the entire timeline is unavailable.
- [Live Chicago desktop](screenshots/live-chicago.png) · [Live Dallas mobile](screenshots/live-dallas.png) · [Live Denver coverage example](screenshots/live-denver.png) · [Demo load-rule popup](screenshots/checkpoint.png)

## Spotter assessment compliance

The checklist follows both pages of the original assignment. It preserves the official weighting of 40% for route, weather, risk, and recommendation, 40% for UI/map/heatmap, 15% for code quality, and 5% for documentation and walkthrough.

| Assessment requirement | Status | Evidence |
| --- | --- | --- |
| React frontend with a Django backend | PASS | Hosted Vercel and Render worked together throughout the public browser audit. |
| Enter origin and destination | PASS | Pelias autocomplete resolved all eight endpoint inputs. Verified keyboard and mouse selection. |
| Enter departure date and time | PASS | Verified future departures in Eastern, Central, and Mountain Time and exact conversion to the submitted UTC timestamps. DST ambiguity and gaps have tests. |
| Enter load weight | PASS | Verified a 42,500 lb live submission. Validation rejects invalid weights. |
| Generate three route options from a routing API | PASS | Verified 12 distinct road-following options across the four tested pairs. Dallas reached three through a bounded HGV waypoint request. |
| Sample at 10, 25, and 50 miles | PASS | Checked all three exact intervals, the final partial interval, and spatial alignment along the route. |
| Use the truck's estimated arrival time at each checkpoint | PASS | Every audited route used provider-segment timing. The browser audit verified increasing ETAs, the final ETA, and forecast-hour matching. |
| Apply all five wind thresholds | PASS | Parameterized tests cover 25, 35, 45, and 55 mph boundaries and nearby values. |
| Apply all five rain thresholds | PASS | Tested 0.10, 0.25, 0.50, and 1.00 in/hr boundaries and above. Exact upper endpoint stays Severe. |
| Apply all five snow thresholds | PASS | Tested 0.5, 1.0, 2.0, and 3.0 in/hr boundaries and above. Exact upper endpoint stays Severe. |
| Wind ≥55 mph is No Travel for any load | PASS | Tests at 0 lb and 200,000 lb verify the same result. |
| Wind 45–<55 mph and load >30,000 lb is No Travel | PASS | Tests at 30,000 and 30,001 lb, plus the demo's excluded Route 2. |
| Wind 35–<45 mph and load >40,000 lb is Severe | PASS | Tests at 40,000 and 40,001 lb, plus the demo's Route 1 checkpoint 3. |
| Recommend the route with the fewest Severe miles first | PASS | The ranking unit test checks a route with less Severe mileage wins despite a faster alternative. |
| Break the first tie with fewest High miles | PASS | Unit test independently checks the second lexicographic key. |
| Break the next tie with lowest average risk | PASS | Unit test and independently recomputed live route risk confirm the third key. |
| Break the final tie with shortest travel time | PASS | Unit test and live all-Low routes demonstrate the duration tiebreak. |
| Show all routes, checkpoints, risk levels, ETAs, and summaries | PASS | Verified the map, cards, popup, and Risk Insights manifest at production. |
| Show the trip-corridor heatmap with a 0–48 hour slider | PASS | Live temperature layers changed at +48 h and supported playback. Weather gaps are shown when they occur. |
| Provide a GitHub repository | PASS | Repository is public with source, tests, deploy configuration, and documentation. |
| Provide a hosted application | PASS | Tested live HGV routing, autocomplete, weather, and results from the public dashboard. |
| Provide a recorded 5–10 minute Loom walkthrough | PARTIAL | The eight-minute action-by-action script is ready. The actual recording and Loom link remain outstanding. |

## Tests, deployment, and security

| Check | Result |
| --- | --- |
| Pytest and pytest-django | 77 passed locally. |
| Vitest | 6 passed locally. |
| Playwright | 4 passed locally, including the slow startup draft regression. CI also runs the Chromium smoke suite. The separate public live audit exercised all four city pairs. |
| Lint, typing, schema, and build | Ruff, ESLint, TypeScript, OpenAPI schema validation, and Vite passed. Vite emitted two non-blocking third-party annotation warnings. |
| Production deployment | Render backend and Vercel frontend verified after deployment. [GitHub Actions](https://github.com/Yash5885/RouteShield/actions/workflows/ci.yml) |
| Tracked files and Git history | Gitleaks scanned all reachable commits and reported zero leaks. Shell checks found only the intended `.env.example` among tracked environment/key files. |
| Dependencies | Upgraded Django REST Framework from 3.16.1 to 3.18.3 after identifying five advisories. Both the updated Python lock audit and npm audit returned zero known vulnerabilities. Removed one unused frontend development dependency. [DRF release notes](https://www.django-rest-framework.org/community/release-notes/) |
| Throttling and caching | Verified per-client HTTP 429 and Retry-After with an integration test. Tests cover Pelias cache reuse, Open-Meteo cooldown, and deduplicated NOAA forecast caching. Production scopes are 40 geocode requests/min, 8 analyses/min, and 360 polls/min per client. |
| Container configuration | Docker Compose configuration validated. The local Docker Desktop engine was unavailable for a container run. |

## Remaining constraints

- The Loom video needs to be recorded and submitted.
- HeiGIT's hosted native-alternatives limit is 100 km. The app also evaluates road-following HGV variants from different provider preferences and bounded waypoint requests. Some future trips may still return fewer than three viable options.
- NOAA fallback rates are averages over forecast accumulation windows. Ambiguous mixed rain and dates outside the supplied forecast periods can leave an alternative ineligible. NOAA fallback coverage is for supported U.S. forecast areas.
- The free Render service may cold-start and discards its in-memory analyses on a restart. It uses one process and is suitable for assessment traffic. Throughput under sustained demand was outside the test run.
- Payload weight drives the load-dependent risk rules. Full gross vehicle restrictions, live closures, and hours-of-service planning need additional inputs and data.
