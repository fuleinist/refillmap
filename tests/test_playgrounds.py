import json

from refillmap.data import Area, Feature, kind_of, load_playground_supplement, slim_from_osm
from refillmap.geo import Mask, Projection
from refillmap.shade import disc_shade_fraction, playground_shade_fraction
from refillmap.spots import playground_spots

LAT = -33.90
LON = 151.20


def make_area(features):
    return Area(
        id="test",
        name="Test area",
        south=LAT - 0.0012,
        west=LON - 0.0012,
        north=LAT + 0.0012,
        east=LON + 0.0012,
        features=features,
        fetched_at="2026-11-19T00:00:00Z",
        source="test",
    )


def full_mask(projection, area, cell=3.0):
    x0, y0 = projection.xy(area.south, area.west)
    x1, y1 = projection.xy(area.north, area.east)
    mask = Mask(int((x1 - x0) / cell) + 2, int((y1 - y0) / cell) + 2, cell, x0=x0, y0=y0)
    mask.cells[:] = b"\x01" * len(mask.cells)
    return mask


def square_ring():
    return Feature(
        kind="playground",
        tags={"leisure": "playground"},
        ring=[
            (LAT - 0.0002, LON - 0.0002),
            (LAT - 0.0002, LON + 0.0002),
            (LAT + 0.0002, LON + 0.0002),
            (LAT + 0.0002, LON - 0.0002),
        ],
    )


def test_kind_of_playground():
    assert kind_of({"leisure": "playground"}) == "playground"
    assert kind_of({"leisure": "playground", "name": "Slide Park"}) == "playground"
    # Existing kinds are untouched.
    assert kind_of({"leisure": "park"}) == "park"
    assert kind_of({"amenity": "drinking_water"}) == "fountain"


def test_slim_from_osm_keeps_playground_ways_and_nodes():
    payload = {
        "elements": [
            {
                "type": "node",
                "id": 1,
                "lat": LAT,
                "lon": LON,
                "tags": {
                    "leisure": "playground",
                    "name": "Slide Park",
                    "access": "yes",
                    "surface": "rubber",
                    "opening_hours": "24/7",
                    "wheelchair": "yes",
                },
            },
            {
                "type": "way",
                "id": 2,
                "geometry": [
                    {"lat": LAT, "lon": LON},
                    {"lat": LAT + 0.0001, "lon": LON},
                    {"lat": LAT + 0.0001, "lon": LON + 0.0001},
                    {"lat": LAT, "lon": LON},
                ],
                "tags": {"leisure": "playground", "name": "Big Park"},
            },
            {
                # A one-point way must be dropped, never reduced to a centroid.
                "type": "way",
                "id": 3,
                "geometry": [{"lat": LAT, "lon": LON}],
                "tags": {"leisure": "playground"},
            },
        ]
    }
    features = slim_from_osm(payload)
    assert len(features) == 2

    node = features[0]
    assert node["k"] == "playground"
    assert node["at"] == [LAT, LON]
    assert "path" not in node
    # Only the keep-tags survive.
    assert node["t"] == {
        "leisure": "playground",
        "name": "Slide Park",
        "access": "yes",
        "surface": "rubber",
        "opening_hours": "24/7",
    }

    way = features[1]
    assert way["k"] == "playground"
    assert "at" not in way
    assert len(way["path"]) == 4


def test_load_playground_supplement_reads_an_area(tmp_path):
    data = {
        "v": 1,
        "fetchedAt": "2026-12-28T00:00:00Z",
        "source": "test",
        "areas": {
            "newtown": [
                {"k": "playground", "at": [LAT, LON], "t": {"leisure": "playground", "name": "Point Park"}},
                {
                    "k": "playground",
                    "path": [
                        [LAT, LON],
                        [LAT, LON + 0.0002],
                        [LAT + 0.0002, LON + 0.0002],
                        [LAT + 0.0002, LON],
                    ],
                    "t": {"leisure": "playground", "access": "private"},
                },
            ],
            "parramatta": [],
        },
    }
    (tmp_path / "playgrounds.json").write_text(json.dumps(data), encoding="utf-8")

    features = load_playground_supplement(str(tmp_path), "newtown")
    assert len(features) == 2
    assert features[0].kind == "playground"
    assert features[0].point == (LAT, LON)
    assert features[0].tags["name"] == "Point Park"
    assert len(features[1].ring) == 4
    assert features[1].tags["access"] == "private"

    # An area with no rows is an empty list, not an error.
    assert load_playground_supplement(str(tmp_path), "parramatta") == []
    # A missing area is an empty list.
    assert load_playground_supplement(str(tmp_path), "atlantis") == []


def test_load_playground_supplement_missing_file_or_bad_json(tmp_path):
    assert load_playground_supplement(str(tmp_path), "newtown") == []
    (tmp_path / "playgrounds.json").write_text("{not json", encoding="utf-8")
    assert load_playground_supplement(str(tmp_path), "newtown") == []


def test_disc_shade_fraction_fully_shaded():
    mask = Mask(30, 30, 3.0, x0=0.0, y0=0.0)
    mask.cells[:] = b"\x01" * len(mask.cells)
    assert disc_shade_fraction(45.0, 45.0, 12.0, mask, step=2.0) == 1.0


def test_disc_shade_fraction_half_shaded():
    mask = Mask(40, 40, 3.0, x0=0.0, y0=0.0)
    for j in range(mask.height):
        for i in range(mask.width // 2):
            mask.set(i, j, 1)
    fraction = disc_shade_fraction(60.0, 60.0, 12.0, mask, step=2.0)
    assert 0.2 <= fraction <= 0.8


def test_disc_shade_fraction_empty_and_invalid():
    mask = Mask(30, 30, 3.0, x0=0.0, y0=0.0)
    assert disc_shade_fraction(45.0, 45.0, 12.0, mask, step=2.0) == 0.0
    assert disc_shade_fraction(45.0, 45.0, 0.0, mask, step=2.0) == 0.0


def test_playground_shade_fraction_over_shaded_ring():
    area = make_area([])
    projection = Projection.for_bbox(*area.bbox)
    mask = full_mask(projection, area)
    assert playground_shade_fraction(square_ring(), projection, mask) == 1.0


def test_playground_shade_fraction_over_empty_mask():
    area = make_area([])
    projection = Projection.for_bbox(*area.bbox)
    x0, y0 = projection.xy(area.south, area.west)
    x1, y1 = projection.xy(area.north, area.east)
    mask = Mask(int((x1 - x0) / 3.0) + 2, int((y1 - y0) / 3.0) + 2, 3.0, x0=x0, y0=y0)
    assert playground_shade_fraction(square_ring(), projection, mask) == 0.0


def test_playground_shade_fraction_degenerate_ring():
    area = make_area([])
    projection = Projection.for_bbox(*area.bbox)
    mask = full_mask(projection, area)
    feature = Feature(kind="playground", tags={}, ring=[(LAT, LON), (LAT + 0.0001, LON)])
    assert playground_shade_fraction(feature, projection, mask) == 0.0


def test_playground_spots_names_defaults_and_restriction():
    area = make_area(
        [
            Feature(kind="playground", tags={"leisure": "playground", "name": "Ireland Park"}, point=(LAT, LON)),
            Feature(kind="playground", tags={"leisure": "playground"}, point=(LAT + 0.0005, LON)),
            Feature(kind="playground", tags={"leisure": "playground", "access": "private"}, point=(LAT - 0.0005, LON)),
            Feature(kind="playground", tags={"leisure": "playground", "access": "no", "name": "Locked"}, point=(LAT, LON + 0.0005)),
        ]
    )
    projection = Projection.for_bbox(*area.bbox)
    spots = playground_spots(area, projection, full_mask(projection, area))
    assert len(spots) == 4
    names = {spot.name for spot in spots}
    assert "Ireland Park" in names
    assert "Playground" in names  # unnamed features fall back to "Playground"
    restricted = [spot for spot in spots if spot.note == "Restricted access."]
    assert len(restricted) == 2
    for spot in spots:
        assert spot.kind == "playground"
        assert spot.shaded is True  # the mask is fully shaded
        assert spot.shade_fraction == 1.0


def test_playground_spots_empty_mask_is_not_shaded():
    area = make_area([Feature(kind="playground", tags={"leisure": "playground"}, point=(LAT, LON))])
    projection = Projection.for_bbox(*area.bbox)
    x0, y0 = projection.xy(area.south, area.west)
    x1, y1 = projection.xy(area.north, area.east)
    mask = Mask(int((x1 - x0) / 3.0) + 2, int((y1 - y0) / 3.0) + 2, 3.0, x0=x0, y0=y0)
    spots = playground_spots(area, projection, mask)
    assert len(spots) == 1
    assert spots[0].shade_fraction == 0.0
    assert spots[0].shaded is False


def test_playground_spots_ring_uses_centroid_and_area_sampling():
    area = make_area([Feature(kind="playground", tags={"leisure": "playground", "name": "Ring Park"}, ring=square_ring().ring)])
    projection = Projection.for_bbox(*area.bbox)
    spots = playground_spots(area, projection, full_mask(projection, area))
    assert len(spots) == 1
    spot = spots[0]
    assert spot.name == "Ring Park"
    # The centroid of the ring is the ring centre.
    assert abs(spot.lat - LAT) < 1e-9
    assert abs(spot.lon - LON) < 1e-9
    assert spot.shade_fraction == 1.0
    assert spot.shaded is True