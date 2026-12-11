# RouteShield Loom walkthrough

**Target · 8 minutes.** Record a desktop browser window at 1440 px wide. Open the [public dashboard](https://routeshield-dispatch.vercel.app), the [repository](https://github.com/Yash5885/RouteShield), and the latest green Actions run in separate tabs. Do not open the provider or host secret settings during recording.

## 0:00–0:45 · Introduce the dispatch decision

**On screen** · Open Route Planner. Point to the route comparison, map, and forecast timeline. Open the data-source indicator to show the demo label and the configured live routing state, then close it.

**Say** · “RouteShield helps a dispatcher compare what a truck is likely to encounter along different roads. I show each route's trade-off in travel time and mileage exposed to severe weather. There are two weather views here. The route colors use weather at each checkpoint's arrival time. The timeline shows the whole corridor at one selected time.”

## 0:45–2:15 · Analyze a real trip

**On screen** · Type **Chicago, IL, USA** and **Indianapolis, IN, USA** into the two fields. Use Arrow Down and Enter to select the Chicago suggestion and click the Indianapolis suggestion. Select **Central Time**, set a departure a few hours in the future, enter **42,500 lb**, and choose **10 mi**. Click **Analyze Routes**. Wait for the **Live data** indicator, then open it and read the routing and weather sources displayed in your run. Select the fastest route card and use **Fit map to route**.

**Say** · “Pelias resolves these locations and Django requests the OpenRouteService heavy goods vehicle profile. The browser sends trip data to RouteShield and never receives the HeiGIT key. The hosted API caps native alternatives at 100 kilometers, so on longer trips I compare documented HGV preferences and reject near-duplicates. I show the count the provider was actually able to return. The submitted load controls the weather rules. This version does not ask for axle weights or every truck dimension.”

## 2:15–3:20 · Explain a checkpoint and the weather sources

**On screen** · Select checkpoint **2** from **Inspect checkpoint**. Point out miles, ETA, wind, rain, snowfall, the risk label, and the source or forecast hour. If an interval is Unknown, read the unavailable field. Close the popup.

**Say** · “The backend walks the provider's road geometry by cumulative distance. It uses great-circle edge lengths to locate each tenth mile and apportions the provider's step duration to those edges. It includes the exact destination, so the final interval can be shorter. Forecasts match arrival timestamps in UTC. Open-Meteo supplies hourly wind and precipitation. If it rate-limits U.S. requests, I use the National Weather Service forecast and disclose its six-hour precipitation averages. I leave ambiguous rain amounts Unknown because the liquid-equivalent total can include snow and ice.”

## 3:20–4:20 · Drive the live forecast

**On screen** · Switch the layer to **Temperature**. Drag from **+00h** to **+24h**, then **+48h**. Point out the absolute timestamp. Click **Reset forecast to hour zero**, press **Play forecast**, then pause. Leave the route cards visible while the map changes.

**Say** · “A trip provides one time series for buffered locations around the roads. These are sampled forecasts presented as a heatmap. The slider changes the MapLibre source data in place and makes no new weather requests. I can move forward two days and the ETA-based route recommendations stay the same.”

## 4:20–5:40 · Reproduce the load rules and ranking

**On screen** · Click **Try demo route**. Verify the indicator says **Demo data**. Select **Route 1** and **checkpoint 3**. Read the wind and the **42,000 lb** escalation. Select **Route 2** and point to its No Travel card. Select **Route 3**, then open **Risk Insights** for the mileage chart and checkpoint manifest.

**Say** · “This labeled fixture gives me the same risk example every time. Checkpoint 3 has about 40 miles per hour of wind. Above 40,000 pounds, that wind range escalates from High to Severe. Route 2 has a No Travel interval and is excluded. For each stretch of road, I use the worse endpoint and add that stretch's mileage. An eligible route first minimizes Severe miles, then High miles, then distance-weighted average risk, then travel time. The demo is a useful way to show the rule even when today's live wind stays below its thresholds.”

## 5:40–7:20 · Trace the architecture and tests

**On screen** · Show the README architecture diagram. Open `backend/trips/geometry.py` and highlight `LinearRoute.checkpoints`. Open `backend/trips/risk.py` and show `classify` and `recommend`. Open `backend/trips/providers.py` and `backend/trips/ndfd.py` long enough to point out batching, cooldown, source labels, and unit conversion. Switch to the passing GitHub Actions run.

**Say** · “React owns the draft and playback state. Django validates the request, runs a bounded job, publishes progress, and serves the result and timeline separately. Locks and fetch batching limit provider concurrency. I keep the spatial interpolation and risk rules separate from HTTP so I can exercise exact boundaries with tests. The important tests are the strict load cutoffs, precipitation conversions, missing values and the eligibility gate. Browser tests cover the interaction and I also checked four real city pairs on the deployed app.”

## 7:20–8:00 · Close with the trade-offs

**On screen** · Return to Route Planner. Point out the source indicator and one eligibility or coverage message. End on the public dashboard and mention where the engineering report lives.

**Say** · “The principal trade-offs are provider-defined alternatives, forecast resolution, and shared quotas. The free deployment can cold-start and its analysis cache is ephemeral. This is a decision-support assessment. In an operational product I would add official closures, full truck constraints, shared durable job state, and better short-duration precipitation coverage.”
