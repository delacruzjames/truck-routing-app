# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the safest route based on forecast weather, load weight and travel time.

The driver enters an origin, a destination, a departure time and a load weight. The backend fetches three truck route options, samples the forecast along each route at the time the truck is expected to be there, scores the risk with the assessment's rules, and recommends a route. The frontend shows the routes, checkpoints and a weather heatmap on a map.

**Live app:** [truck-routing-app-zeta.vercel.app](https://truck-routing-app-zeta.vercel.app) · **API docs:** [/api/docs](https://truck-routing-app-zeta.vercel.app/api/docs)

## Contents

- [Quick start](#quick-start)
- [Tech stack](#tech-stack)
- [Architecture](#architecture)
- [Risk rules](#risk-rules)
- [Route options](#plan-trip)
- [Checkpoints and ETAs](#checkpoints-and-etas)
- [Weather at each checkpoint](#weather-at-each-checkpoint)
- [Recommendation](#recommendation)
- [Weather heatmap](#weather-heatmap)
- [API](#api)
- [Testing](#testing)
- [Project structure](#project-structure)
- [Configuration](#configuration)
- [Deployment](#deployment)
- [Design decisions and limitations](#design-decisions-and-limitations)
- [Roadmap](#roadmap)

## Quick start

**Requirements:** Docker with Docker Compose, and a free [OpenRouteService API key](https://openrouteservice.org/dev/#/signup).

```bash
git clone https://github.com/delacruzjames/truck-routing-app.git
cd truck-routing-app
cp backend/.env.example backend/.env    # then set ORS_API_KEY in backend/.env
make up
```

| URL | What |
|---|---|
| http://localhost:5173 | The app |
| http://localhost:8001/api/docs | Swagger UI (try every endpoint in the browser) |
| http://localhost:8001/api/health | Health check |

The backend is published on host port **8001** by default. Change it with `make up BACKEND_PORT=9000`.

### Make commands

| Command | What it does |
|---|---|
| `make up` | Build and start the backend and frontend containers |
| `make down` | Stop and remove the containers |
| `make restart` | Recreate the containers (needed after editing `backend/.env`) |
| `make logs` | Follow logs from both services |
| `make test` | Run the backend test suite inside the container |
| `make shell` | Open a shell in the backend container |
| `make local` | Run both servers on your machine without Docker (Python 3.12, Node 20) |

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, Django 6, Django REST Framework, drf-spectacular (OpenAPI docs) |
| Frontend | React 19, TypeScript, Vite, Leaflet + react-leaflet |
| Routing | [OpenRouteService](https://openrouteservice.org/) `driving-hgv` (heavy goods vehicle) profile |
| Geocoding | [Nominatim](https://nominatim.org/) (OpenStreetMap) |
| Weather | [Open-Meteo](https://open-meteo.com/) hourly forecast (from Step 5) |
| Tests | pytest + pytest-django |
| Dev environment | Docker Compose, Makefile |

## Architecture

The browser only talks to the Django API. Django calls the third-party services, applies the business rules and returns JSON the map can draw directly.

```
Browser (React + Leaflet)
      |
      |  /api/...
      v
Django REST API
      |-- geocode origin/destination ........ Nominatim
      |-- fetch 3 truck routes .............. OpenRouteService
      |-- checkpoints + ETAs every N miles .. routing/checkpoints.py
      |-- forecast at each ETA .............. Open-Meteo (services/weather.py)
      |-- score risk ........................ routing/risk.py (combined in routing/planner.py)
      `-- rank and recommend ................ (Step 6)
```

- **Business rules live in Python** so they can be unit tested without a browser.
- **API keys stay on the server.** The browser never sees the OpenRouteService key.
- **Responses are cached** (in-memory) so repeated plans don't call the APIs again: geocodes for 24 hours, routes for 1 hour, forecasts for 30 minutes.

## Risk rules

Implemented in [`backend/routing/risk.py`](backend/routing/risk.py).

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | < 25 mph | 25–34 | 35–44 | 45–54 | ≥ 55 mph |
| Rain | < 0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow | < 0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

**Load rules** (raise wind risk for heavy trucks, never lower it):

- ≥ 55 mph: No Travel for any load
- 45–54 mph and load > 30,000 lb: No Travel
- 35–44 mph and load > 40,000 lb: Severe

**How a checkpoint is scored:**

1. Levels are ordered integers: Low = 0, Moderate = 1, High = 2, Severe = 3, No Travel = 4.
2. Wind, rain and snow are classified separately; wind is then adjusted for load.
3. The checkpoint's level is the **worst** of the three. One dangerous condition is enough to make a stretch of road dangerous.
4. Each result includes readable reasons, e.g. `Load 45,000 lb raises wind risk from High to Severe`.

**Boundary interpretation:** where two ranges share an endpoint (rain 0.10–0.25 and 0.25–0.50), the endpoint belongs to the higher level. The exception is the top band, which the table defines as strictly greater (`> 1.00` rain, `> 3.0` snow), so exactly 1.00 in/hr rain is Severe, not No Travel.

## Route options

Implemented in [`backend/routing/services/routing.py`](backend/routing/services/routing.py).

OpenRouteService only returns native alternative routes for short trips (about 100 km), and most truck trips are longer. The app therefore builds alternatives itself:

1. Request the main route. For trips under about 55 miles, also ask ORS for native alternatives.
2. Take the trip's midpoint and push it sideways (perpendicular to the direction of travel) by 15% of the trip distance, clamped to 8–80 miles; then 30% if more routes are needed.
3. Route origin → via-point → destination, alternating left and right.
4. Drop any route within 1.5% of an existing route's distance (a duplicate), and skip via-points that can't be routed (lakes, borders).
5. Reject poor detours: a via-point near a dead-end road makes the route drive out and back, so the same points appear twice in its line. Detours where more than 3% of points repeat, or that take more than twice as long as the fastest route, are discarded. If needed, 45% offsets are tried as well.
6. Return up to three routes, fastest first, labeled A, B, C.

Example, Denver, CO to Salt Lake City, UT: A 491 mi / 10.2 h and B 528 mi / 10.6 h. A 632 mi / 17.2 h out-and-back detour is rejected, so only two routes are offered.

## Checkpoints and ETAs

Implemented in [`backend/routing/checkpoints.py`](backend/routing/checkpoints.py).

Weather is sampled at checkpoints every **10, 25 or 50 miles** (chosen by the user), at the time the truck is expected to **arrive** there, not at departure.

1. **Placement.** Distance is measured along the route line and scaled so the last checkpoint matches the provider's reported distance. Checkpoints sit at mile 0, every interval, and at the destination. A regular checkpoint within 0.5 miles of the destination is merged into it.
2. **Arrival times.** OpenRouteService returns a duration for every step of the route (each stretch of road between turns). Each step's duration is spread across its points in proportion to distance, giving an elapsed time for every point on the line. A checkpoint's ETA is the departure time plus the elapsed time interpolated at its mile. Highway stretches therefore move faster than city or mountain stretches, instead of assuming one average speed.
3. **Segment miles.** Each checkpoint represents the road from halfway back to the previous checkpoint to halfway forward to the next. These segments add up to the full route distance and are what the recommendation counts as Severe or High miles.

Example, Denver to Salt Lake City, 50-mile interval: route A gets 11 checkpoints, with segment miles summing to exactly 490.9. Around the mountain stretch near mile 150 the step-based ETA runs about 7 minutes behind a constant-speed estimate.

## Weather at each checkpoint

Implemented in [`backend/routing/services/weather.py`](backend/routing/services/weather.py) and [`backend/routing/planner.py`](backend/routing/planner.py).

1. **One batched lookup.** Checkpoints from all three routes are collected and sent to Open-Meteo together (up to 50 locations per request), instead of one request per checkpoint.
2. **Grid cells.** Each point is snapped to a 0.05° grid (about 3–4 miles). Nearby checkpoints, including those where routes overlap, share one forecast. Forecast models are only a few kilometres in resolution, so this loses no real detail, and it makes the 30-minute cache effective.
3. **Forecast hour at the ETA.** Each location returns 8 days of hourly data. A checkpoint uses the hour **nearest its ETA**: arriving at 17:29 uses the 17:00 forecast, arriving at 18:35 uses 19:00.
4. **Units match the risk table.** Requests ask for wind in mph and precipitation in inches. Open-Meteo's hourly `rain` and `snowfall` are totals over the preceding hour, which equals the in/hr rate the table uses. Missing values (`null`) are treated as 0.
5. **Risk.** Each sample is scored by `risk.py` with the trip's load weight. Wind gusts are returned for context, but the rules use sustained wind as the assessment specifies.

Example, Denver to Salt Lake City: the first request takes about 8 seconds (mostly routing); repeating it takes about 0.04 seconds from cache.

## Recommendation

Implemented in [`backend/routing/recommendation.py`](backend/routing/recommendation.py).

Each route gets a summary built from its checkpoints' segment miles: miles at each risk level, Severe miles, High miles, the **mile-weighted average risk** (score 0 = Low to 4 = No Travel), and the worst level. A short segment with bad weather counts for less than a long one.

Routes are ranked by these criteria in order. A later criterion only matters when every earlier one ties:

0. **Any No Travel miles.** A route with a No Travel stretch ranks after every route without one.
1. **Fewest Severe miles.** No Travel miles count as Severe miles too.
2. **Fewest High miles.**
3. **Lowest average risk.**
4. **Shortest travel time.**

Miles are compared at 0.1-mile precision and the average at 0.01, so float noise can't decide a tie. The response includes the ranking, a sentence naming the criterion that decided it (for example "Route B has the fewest Severe miles (0 vs 12.5 on Route A)"), and a warning when even the recommended route has Severe or No Travel miles. The UI selects the recommended route first and lists the routes in ranked order.

## Weather heatmap

Implemented in [`backend/routing/heatmap.py`](backend/routing/heatmap.py) and [`frontend/src/components/HeatmapLayer.tsx`](frontend/src/components/HeatmapLayer.tsx).

1. **Corridor grid.** Every route is sampled at a fixed spacing (trip length / 40, clamped to 8–30 miles). At each sample, points are added on the route and 1 and 2 spacings to each side, perpendicular to the direction of travel. All points snap to one regular grid, so overlapping routes share points and there are no duplicates. Denver to Salt Lake City gives about 220 points at 13-mile spacing.
2. **Forecasts.** The points go through the same batched, grid-cell-cached Open-Meteo lookup as the checkpoints. Chunks of 50 locations are now fetched in parallel (4 at a time): about 3 s cold for 220 points.
3. **Hours.** Hour 0 is the forecast hour containing the departure time, followed by 48 more. Each point gets the load-adjusted risk level and the sustained wind for every hour, sent as `risk[hour][point]` and `wind_mph[hour][point]` arrays (about 50–70 KB).
4. **Loading.** The browser requests the heatmap after the plan arrives. Routes are cached by then, so the map is never blocked by the heatmap.
5. **Drawing.** One `leaflet.heat` layer lives for the whole session in its own pane between the tiles and the route lines. The slider only replaces its point list (`setLatLngs`), so each hour redraws within one frame (about 17 ms). The blob radius follows the zoom so neighbouring grid points just meet. The layer's `maxZoom` is 0 because the values are absolute levels, not point densities, so they shouldn't fade when zoomed out.
6. **Controls.** A slider (+0 to +48 h), play/pause, and a Risk / Wind / Off switch with a legend. The Risk layer leaves Low transparent, so only areas of concern light up. A truck marker shows where the selected route's truck is at the slider's hour, interpolated between checkpoint ETAs.

## API

Full, interactive documentation is served at `/api/docs` (Swagger UI) and `/api/schema` (OpenAPI 3).

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health check |
| POST | `/api/risk/assess` | Classify weather risk for one checkpoint |
| POST | `/api/routes/plan` | Geocode origin and destination, return up to 3 routes with checkpoints scored by forecast weather at each ETA |
| POST | `/api/weather/heatmap` | Hourly load-adjusted risk and wind over the trip corridor, departure hour + 0–48 h |

**Example: assess one checkpoint**

```bash
curl -X POST http://localhost:8001/api/risk/assess \
  -H 'Content-Type: application/json' \
  -d '{"wind_mph": 40, "rain_in_hr": 0.05, "snow_in_hr": 0, "load_lb": 45000}'
```

```json
{
  "level": "Severe",
  "score": 3,
  "wind": "Severe",
  "rain": "Low",
  "snow": "Low",
  "reasons": ["Wind 40 mph: Severe", "Load 45,000 lb raises wind risk from High to Severe"]
}
```

**Example: route options**

```bash
curl -X POST http://localhost:8001/api/routes/plan \
  -H 'Content-Type: application/json' \
  -d '{"origin": "Denver, CO", "destination": "Salt Lake City, UT",
       "departure_time": "2026-12-14T08:00:00-07:00", "interval_miles": 50, "load_lb": 42000}'
```

| Field | Required | Notes |
|---|---|---|
| `origin`, `destination` | yes | Address, city, or `"lat, lon"` |
| `load_lb` | yes | Load weight in pounds, 0–200,000 |
| `departure_time` | no | ISO 8601 with timezone. Defaults to now. Must be no more than 1 hour in the past and within 7 days |
| `interval_miles` | no | `10`, `25` (default) or `50` |

Returns the geocoded `origin` and `destination`, and `routes`: each with `id`, `distance_miles`, `duration_s`, `geometry` as `[[lat, lon], ...]`, and `checkpoints`, each with `mile`, `lat`, `lon`, `eta`, `elapsed_s`, `segment_miles`, `weather` (forecast hour used, wind, gusts, rain, snow) and `risk` (overall level, per-factor levels and reasons).

**Route lines are simplified for display.** Checkpoints and ETAs are computed on the full-detail line from OpenRouteService. The `geometry` sent to the browser is then simplified with Douglas–Peucker (about 15 m tolerance, coordinates rounded to 5 decimals, about 1 m). For Denver to Salt Lake City at 10-mile checkpoints, this cuts the response from 325 KB to 91 KB (about 12,200 points down to 2,560) with no visible change on the map.

**Risk-colored route lines.** Each route also has `risk_segments`: the full-detail line cut at the checkpoint segment boundaries, with neighbouring pieces of the same level merged, then simplified. The map draws the selected route as these colored stretches over a casing in the route's own color. Other routes are drawn dashed, and clicking one selects it. Checkpoint markers live in their own Leaflet pane so they always draw above the lines. Hovering a marker shows mile, level and ETA; clicking opens the weather, per-factor risk, reasons and forecast hour. The sidebar shows the selected route's miles at each risk level as a bar, plus a checkpoint timeline; clicking a row zooms to that checkpoint and opens its popup.

**Errors:** invalid input or an unknown place returns `400` with the field and message. A failure in an upstream service (routing quota, weather outage) returns `502` with the provider's reason.

## Testing

```bash
make test
```

134 backend tests, all offline (external APIs are replaced with fake responses), covering:

- every threshold edge for wind, rain and snow, and each load rule at exactly 30,000 / 40,000 lb and one pound above
- geometry: line simplification keeps corners, drops straight runs, stays within tolerance
- geocoding: coordinate input, caching, unknown places, network failures
- recommendation: each ranking criterion deciding on its own, No Travel ranked last, the travel-time tie-break, mile-weighted average risk, rounding noise, reason and warning text
- routing: detour alternatives, duplicate removal, out-and-back and too-slow detours rejected, failed detours, provider errors, `[lon, lat]` conversion, caching, per-step timelines
- heatmap: grid spacing, corridor band on both sides, shared grid points, departure-hour start, 48-hour span, load-adjusted risk, short forecasts
- map coloring: splitting the route line at checkpoint boundaries, merging neighbours with the same risk level
- checkpoints: placement for each interval, interpolated positions, constant-speed and step-based ETAs, segment miles summing to the route distance, merging a checkpoint next to the destination
- weather: nearest-hour selection, units and request parameters, grid-cell sharing, chunked batches, caching, missing values, single vs. multiple location responses, outages
- API endpoints: response shapes, weather and load-adjusted risk per checkpoint, one batched forecast lookup per plan, departure / interval / load validation (`400`) and upstream failures (`502`)

The OpenAPI schema is validated with `python manage.py spectacular --validate --fail-on-warn`.

## Project structure

```
truck-routing-app/
├── Makefile                    one-command workflows
├── docker-compose.yml          backend + frontend services
├── backend/
│   ├── config/                 Django settings and root URLs
│   └── routing/
│       ├── risk.py             risk classification and load rules
│       ├── checkpoints.py      checkpoints every N miles, ETAs, segment miles
│       ├── geo.py              distance / bearing / midpoint helpers
│       ├── planner.py          checkpoints + forecast at ETA + risk, per route
│       ├── heatmap.py          corridor grid + 48 h of risk / wind per point
│       ├── recommendation.py   route summaries and ranking
│       ├── services/
│       │   ├── geocoding.py    Nominatim client
│       │   ├── routing.py      OpenRouteService client + alternatives
│       │   └── weather.py      Open-Meteo client, grid cells, batching
│       ├── serializers.py      request validation and response shapes
│       ├── views.py, urls.py   API endpoints
│       └── tests/              pytest suite
└── frontend/
    └── src/
        ├── App.tsx             trip form and route cards
        ├── api.ts              API client and types
        ├── useHeatmap.ts       heatmap fetch, slider and playback state
        ├── trip.ts             truck position at a given time
        └── components/
            ├── RouteDetails.tsx risk-by-distance bar and checkpoint timeline
            ├── HeatmapLayer.tsx leaflet.heat layer driven by the slider
            ├── HeatmapControls.tsx slider, play, Risk / Wind / Off, legend
            └── RouteMap.tsx    Leaflet map
```

## Configuration

Settings are read from `backend/.env` (template: [`backend/.env.example`](backend/.env.example)). The file is git-ignored.

| Variable | Default | Purpose |
|---|---|---|
| `ORS_API_KEY` | (empty) | OpenRouteService key; required for routing |
| `DJANGO_SECRET_KEY` | dev-only value | Set a real value in production |
| `DJANGO_DEBUG` | `true` | Set `false` in production |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated host names |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Frontend origin(s) allowed to call the API |

## Deployment

The app is hosted on Vercel as one project with two [services](https://vercel.com/docs/services), configured in [`vercel.json`](vercel.json):

- `frontend`: the Vite build of `frontend/`, served as static files. Unknown paths fall back to `index.html`.
- `backend`: Django from `backend/`, running as a Python function through `config/wsgi.py` (60-second limit).

Requests to `/api/*` go to Django, and everything else goes to the frontend. Both run on the same domain, so the browser needs no CORS and the frontend keeps calling relative `/api/...` URLs, just like with the Vite proxy locally.

On Vercel (the `VERCEL` variable is set), Django also allows `*.vercel.app` hosts and trusts the proxy's HTTPS header. Production installs only `backend/requirements.txt`; test tools are in `backend/requirements-dev.txt`, which the Docker image uses.

Environment variables set in the Vercel project: `ORS_API_KEY`, `DJANGO_SECRET_KEY` and `DJANGO_DEBUG=false`.

Pushing to GitHub deploys automatically: `main` goes to production and other branches get a preview URL. To deploy manually from the repository root: `vercel deploy --prod`.

The in-memory cache lives in each function instance. A warm instance answers a repeated plan in about 1 s, while a cold one takes about 6 s, mostly OpenRouteService.

## Design decisions and limitations

- **Sustained wind, not gusts.** The assessment says "wind", so the rules use sustained wind speed. Gusts would be a more conservative option.
- **No database.** Every plan is computed from live data, so nothing is stored. Django's admin, auth and session apps are removed.
- **In-memory cache.** Fine for a single server process. Several processes would need a shared cache such as Redis.
- **Truck restrictions.** Routes use the heavy goods vehicle profile but don't yet pass vehicle weight or dimensions, so weight-limited bridges aren't avoided.
- **Fewer than three routes.** If every detour is rejected as a duplicate, an out-and-back, or too slow, the app returns two routes (or one) rather than a misleading third option.
- **Nearest forecast hour.** A checkpoint uses the forecast hour closest to its ETA rather than interpolating between hours. Hourly forecasts are themselves estimates, so interpolation would add little.
- **No driver rest breaks.** ETAs assume continuous driving at the provider's estimated speeds. Hours-of-service rules (for example a 30-minute break after 8 hours and a 10-hour rest after 11 hours of driving) would push later checkpoints into later forecast hours.
- **ETA display timezone.** ETAs are sent in UTC and shown in the browser's timezone, not the local timezone at each checkpoint.
- **OpenRouteService endpoint.** The legacy host `api.openrouteservice.org` was retired on 2026-11-24; the app uses `api.heigit.org/openrouteservice`.
- **Serverless cache.** On Vercel each function instance has its own in-memory cache, so a request on a new instance fetches fresh data. A shared cache (Redis) would fix this.

## Roadmap

- [x] Step 1 – Project setup (Django REST + React/Vite), Docker, Makefile, Swagger docs
- [x] Step 2 – Risk engine with load rules
- [x] Step 3 – Geocoding and three route options, route preview map
- [x] Step 4 – Checkpoints every 10 / 25 / 50 miles with ETAs
- [x] Step 5 – Hourly forecast at each checkpoint's ETA (Open-Meteo)
- [x] Step 6 – Route recommendation (Severe miles, High miles, average risk, travel time)
- [x] Step 7 – `POST /api/routes/plan` endpoint
- [x] Step 8 – Full trip form, risk-colored routes, checkpoint popups, route summaries
- [x] Step 9 – Weather heatmap with a 0–48 hour forecast slider
- [x] Step 10 – Deployment, final docs, walkthrough video
