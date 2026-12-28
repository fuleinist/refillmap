// Overpass fetch for leisure=playground, one supplement file for all bundled areas.
// Usage: node scripts/fetch_playgrounds.mjs
// Writes data/playgrounds.json: {"v":1,"fetchedAt":...,"source":...,"areas":{"newtown":[...],...}}
// Never invent coordinates: if Overpass fails, exit non-zero and write nothing.
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const areas = JSON.parse(readFileSync(join(root, "data", "areas.json"), "utf8")).areas;

const KEEP = ["leisure", "name", "access", "opening_hours", "surface"];
const round = (v) => Math.round(v * 1e6) / 1e6;

function kindOf(t = {}) {
  if (t.leisure === "playground") return "playground";
  return null;
}

function slim(el) {
  const t = el.tags || {};
  const kind = kindOf(t);
  if (!kind) return null;
  const keep = {};
  for (const key of KEEP) if (t[key] !== undefined) keep[key] = t[key];
  if (el.type === "node") {
    if (!Number.isFinite(el.lat) || !Number.isFinite(el.lon)) return null;
    return { k: "playground", at: [round(el.lat), round(el.lon)], t: keep };
  }
  // A playground way keeps its ring. Never drop a way to a centroid.
  const pts = (el.geometry || [])
    .filter((p) => p && Number.isFinite(p.lat))
    .map((p) => [round(p.lat), round(p.lon)]);
  if (pts.length < 2) return null;
  return { k: "playground", path: pts, t: keep };
}

const out = {
  v: 1,
  fetchedAt: new Date().toISOString(),
  source: "OpenStreetMap via Overpass API (ODbL)",
  areas: {},
};

for (const area of areas) {
  const snapshot = JSON.parse(readFileSync(join(root, "data", area.file), "utf8"));
  const { south, west, north, east } = snapshot.bbox;
  const b = `${south},${west},${north},${east}`;
  const q = `[out:json][timeout:90];
(
  node["leisure"="playground"](${b});
  way["leisure"="playground"](${b});
);
out geom;`;
  const t0 = Date.now();
  const res = await fetch("https://overpass-api.de/api/interpreter", {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      "User-Agent": "refillmap-snapshot/0.1 (github.com/fuleinist/refillmap)",
    },
    body: new URLSearchParams({ data: q }),
  });
  if (!res.ok) {
    console.error(`FATAL: Overpass returned ${res.status} for ${area.id}: ${(await res.text()).slice(0, 300)}`);
    process.exit(1);
  }
  const raw = await res.json();
  const features = (raw.elements || []).map(slim).filter(Boolean);
  out.areas[area.id] = features;
  console.log(`FETCHED ${area.id} features=${features.length} ms=${Date.now() - t0}`);
  // Polite pause between areas.
  await new Promise((resolve) => setTimeout(resolve, 500));
}

mkdirSync(join(root, "data"), { recursive: true });
const text = JSON.stringify(out);
writeFileSync(join(root, "data", "playgrounds.json"), text);
const counts = Object.entries(out.areas)
  .map(([id, rows]) => `${id}=${rows.length}`)
  .join(" ");
console.log(`SAVED data/playgrounds.json bytes=${text.length} ${counts}`);
