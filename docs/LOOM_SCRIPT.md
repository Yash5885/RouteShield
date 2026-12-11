# RouteShield walkthrough

**Target length** · 7–8 minutes. Open RouteShield at desktop width and have the GitHub repository and test results available in adjacent tabs.

| Time | Show | Talk track |
| --- | --- | --- |
| 0:00–0:40 | Route Planner and source indicator | RouteShield compares weather encountered by a truck on each candidate route. The Colorado demo is reproducible and uses labeled synthetic weather over recorded OSRM road geometries. Live mode requests the ORS heavy-goods profile and uses Open-Meteo. |
| 0:40–1:40 | Trip setup and **Try demo route** | Point out origin, destination, the departure timezone, pounds, and the three checkpoint intervals. Show **Analyze Routes** as the live action. Demonstrate a fixture analysis with **Recalculate demo with these settings** if the hosted live key is unavailable. |
| 1:40–2:45 | Comparison cards, map route selection, and Route 1 checkpoint 3 | Explain real polyline sampling along the road and time-weighting with provider segments. Open checkpoint 3 and read the wind value, ETA, forecast timestamp, and load rule. The default 42,000 lb load escalates High wind to Severe. |
| 2:45–3:45 | Compare Route 2 and Route 3 | Route 2 has a known No Travel interval. Route 3 wins the eligible ranking on fewer Severe miles. Show the travel-time penalty versus the fastest route and its higher High mileage. The ordering makes this trade explicitly. |
| 3:45–4:50 | Timeline and map layer controls | Scrub to +24 h, switch to wind or snowfall, then start and pause playback. Explain hour zero, labeled units, and the single cached timeline response. Leave the route cards visible to show that playback leaves them unchanged. |
| 4:50–6:00 | Risk Insights and backend files | Open the checkpoint manifest. Show the provider adapter, linear route interpolation, and pure risk functions. Explain why Unknown intervals are ineligible and how distance-weighting differs from counting checkpoints. |
| 6:00–7:00 | Tests and limits | Show the executed pytest, Vitest, and Playwright checks. Discuss provider alternative limits, temporal weather matching, synthetic demo weather, and the difference between payload and full truck routing constraints. |
| 7:00–7:30 | Return to planner | Summarize the dispatch decision. Mention the production URL and repository, then stop the recording. |

If you re-run the demo after lowering the load to 40,000 lb, use a departure close to the original time so the fixture weather remains comparable. Checkpoint 3 remains subject to rain and snow classification, so compare the load-related reason as well as the combined label.
