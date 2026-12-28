# refillmap — SPEC

## Problem

A heatwave makes the walk to water dangerous. A person needs three answers fast:

1. Where is the nearest drinking fountain?
2. Where is a seat in shade?
3. Which route stays in shade?

Most map apps answer none of these. They route by the shortest path and ignore the sun.

## Users

- A walker or runner who needs water on a hot day.
- A parent with a pram who needs a shaded bench and a fountain.
- An older resident who plans a short walk between cool places.

## MVP scope

One page. Pick an area, or share a location. The page returns a plan for one hour:

- Nearest drinking fountain, with the shaded walking route.
- Nearest shaded seat, with the shaded walking route.
- Nearest cool public space. A park with canopy, or a library.
- Shade share of each route, in percent.
- A 24-hour comfort strip for the day. Apparent temperature and UV index.

## Acceptance criteria

- AC1 — The app loads an area without a network call. Bundled OpenStreetMap snapshots cover two areas.
- AC2 — A live Overpass fetch fills an unknown area. The result is cached in SQLite for 7 days.
- AC3 — Sun elevation and azimuth come from the NOAA solar position equations. A test matches the known noon elevation for Sydney to 1.5 degrees.
- AC4 — The shade mask uses building heights and tree crowns. A 10 m building at 30 degree sun elevation casts a shadow of 17.3 m in the anti-solar direction. Tolerance is 1 m.
- AC5 — The router prefers shade. At equal length, a shaded cell costs less than an open cell. A test proves this on a small grid.
- AC6 — Each target returns a route, a length in metres, a walking time and a shade share.
- AC7 — Weather comes from Open-Meteo. If the call fails, the plan still works and states that weather is unavailable.
- AC8 — The API returns HTTP 400 for a bad time value and HTTP 404 for an unknown area.
- AC9 — All tests pass with `python -m pytest`.
- AC10 — The UI is one HTML page. It draws the map on a canvas from the API payload. It uses no map tiles and no CDN.
- AC11 — Bundled areas include playground features from OSM.
- AC12 — `/api/plan` returns a ranked playground list with shade share and route.
- AC13 — Polygon playgrounds use area sampling. Point playgrounds use a 12 m disc.
- AC14 — The UI lists the top playgrounds and draws the selected route.
- AC15 — Tests and the tier B visual gate pass.

## Non-goals

- No turn-by-turn navigation.
- No medical advice.
- No private land. The router stays on mapped paths and parks.
- No account, no tracking.

## Data

- OpenStreetMap via Overpass API. ODbL licence. Objects: fountains, benches, parks, gardens, trees, tree rows, buildings, paths, libraries, shelters, playgrounds.
- Open-Meteo forecast API. Free, no key. Hourly temperature, apparent temperature, UV index, humidity.
- Sun position: NOAA solar equations. Local computation.

## Playground shade

A fourth view: the shadiest playgrounds for the chosen area and hour.

- **Data.** OpenStreetMap `leisure=playground`, nodes and ways. Bundled areas get playgrounds from a supplement file, `data/playgrounds.json`, written once by `scripts/fetch_playgrounds.mjs` (Newtown 15, Parramatta 14 features). Live areas get them from the Overpass query like every other kind. A way is kept as a ring (`path`); a node is kept as a point (`at`). Playground ways are never dropped to a centroid.
- **Sampling.** A playground ring with 3 or more points is sampled on a grid inside the ring; the step is `max(2.0, sqrt(bbox_area / 600))` metres, capped at 600 samples. A point playground is sampled on a 2 m grid inside a 12 m disc. The shade fraction is shaded samples over total samples; an invalid or empty ring returns 0.0. This reuses the existing 3 m shade mask; the shade model itself is unchanged.
- **Ranking.** A candidate needs a walkable cell within 45 m of its point or centroid and a reachable route from the origin. `score = 100 × (1 − shade_fraction)`, rounded to 1 decimal. It is the sunlit share of the playground; lower is better. Sort by score ascending, then route length ascending, then name. Return the top 5. The route still uses the shade-aware search.
- **API fields.** `GET /api/plan` adds a `playgrounds` block: `count` (playground spots in the area), `returned` (rows in `ranked`, max 5), `cellM` (shade grid), `note` (with a below-horizon sentence at night) and `ranked[]`. Each row has `rank`, `spot` (`kind`, `name`, `lat`, `lon`, `shadePct`, `shaded`, `note`, `tags`), `straightM`, `score` and `route` (`points`, `lengthM`, `minutes`, `shadePct`, `cost`). The three existing targets are unchanged.
- **UI.** A `section.playgrounds` below the map layout lists the ranked rows as buttons with rank, name, a shade badge and walk meta. Clicking a row selects it and draws its route on the map. If the list is empty the section shows one muted message and the active target falls back to water.
- **Limits.** Mapped playgrounds only. Tree and canopy data is incomplete, so shade figures are optimistic where trees are unmapped. The whole result is an estimate from mapped objects, not a site survey.

## Model limits

- Shade is an estimate. It uses mapped trees and building footprints only.
- A tree without a crown width gets a 3.5 m radius.
- A building without a height gets 6 m. With levels, each level is 3.2 m.
- The walk grid is 7 m. The shade grid is 3 m.
- Mapped data is incomplete. A blank area is unobserved, not safe.

## Stack

Python 3.11, FastAPI, SQLite cache, vanilla JS canvas. No runtime dependencies beyond FastAPI and uvicorn.

## Layout

```
refillmap/      Python package
web/            single-page UI
data/           bundled OSM snapshots and the area list
scripts/        snapshot fetch tool
tests/          pytest suite
```