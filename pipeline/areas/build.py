"""Simplified outlines of the areas in site/js/groups.js, for the map of the 예산 검토 tab.

Run it again when groups.js or the 행정동 change:

    node pipeline/areas/assign.mjs site/data /tmp/homes.json
    python3 -m pipeline.areas.build HangJeongDong_ver20261001.geojson /tmp/homes.json site/map/areas.json

The boundaries are the 행정동 of 통계청 SGIS, from github.com/vuski/admdongkor (CC BY 4.0, 공공누리 type 1).
Each 행정동 goes to the area that most of its 단지 belong to. Where a second area holds SPLIT or more of them, the
행정동 is cut halfway between the 단지 of both, so that line is not an official boundary.
"""

import collections
import json
import math
import sys

import shapely
from shapely.geometry import MultiPoint, Point, shape
from shapely.ops import unary_union, voronoi_diagram

SPLIT = 0.2
TOLERANCE = 120  # metres
SMALLEST = 1.5e6  # m2, smaller islands are left out
# 백령도 and other far islands of 옹진군 lie left of this corner. They would make everything else tiny.
LNG0, LAT0 = 126.1, 38.3
KX, KY = 111320 * math.cos(math.radians(37.5)), 110990


def flat(geometry):
    """Metres right of and below the top left corner."""
    return shapely.transform(geometry, lambda p: (p - [LNG0, LAT0]) * [KX, -KY])


def pieces(form, homes, rest):
    """[(area, form)] of one 행정동."""
    count = collections.Counter(name for _, name in homes)
    if not count:
        return [(rest, form)]
    keep = [name for name, n in count.items() if n >= SPLIT * len(homes)]
    if len(keep) < 2:
        return [(count.most_common(1)[0][0], form)]
    homes = {(point.x, point.y): (point, name) for point, name in homes if name in keep}.values()
    cells = voronoi_diagram(MultiPoint([point for point, _ in homes]), envelope=form).geoms
    out = collections.defaultdict(list)
    for point, name in homes:
        out[name].append(next(cell for cell in cells if cell.covers(point)))
    return [(name, unary_union(cells).intersection(form)) for name, cells in out.items()]


def polygons(geometry):
    return [g for g in getattr(geometry, "geoms", [geometry]) if g.geom_type == "Polygon"]


def path(polygon):
    rings = [polygon.exterior, *(hole for hole in polygon.interiors if shapely.Polygon(hole).area >= SMALLEST)]
    return "".join("M" + "L".join(f"{round(x / 10)} {round(y / 10)}" for x, y in ring.coords[:-1]) + "Z" for ring in rings)


def build(features, regions):
    regions = {r["code"]: r for r in regions}
    parts, sidos = collections.defaultdict(list), collections.defaultdict(set)
    homes = {code: [(flat(Point(lng, lat)), name) for lng, lat, name in r["homes"]] for code, r in regions.items()}
    for feature in features:
        code = feature["properties"]["sgg"]
        if code not in regions:
            continue
        form = shapely.make_valid(flat(shape(feature["geometry"])))
        inside = [home for home in homes[code] if form.covers(home[0])]
        for name, piece in pieces(form, inside, regions[code]["rest"]):
            parts[name].append(piece)
            sidos[name].add(regions[code]["sido"])
    names = sorted(parts)
    whole = [shapely.union_all(parts[name], grid_size=1) for name in names]
    simple = shapely.coverage_simplify(whole, TOLERANCE)
    out = []
    for name, geometry in zip(names, simple):
        shown = [p for p in polygons(geometry) if p.centroid.x >= 0]
        biggest = max(shown, key=lambda p: p.area)
        shown = [p for p in shown if p is biggest or p.area >= SMALLEST]
        circle = shapely.maximum_inscribed_circle(biggest, 50)
        x, y = circle.coords[0]
        out.append({"name": name, "sido": sorted(sidos[name]), "at": [round(x / 10), round(y / 10)],
                    "room": round(circle.length / 10), "box": [round(v / 10) for v in shapely.total_bounds(shown)],
                    "d": "".join(map(path, shown))})
    return out


if __name__ == "__main__":
    source, assigned, target = sys.argv[1:]
    with open(source, encoding="utf-8") as f:
        features = json.load(f)["features"]
    with open(assigned, encoding="utf-8") as f:
        areas = build(features, json.load(f))
    with open(target, "w", encoding="utf-8") as f:
        json.dump({"basis": "통계청 SGIS 행정동 경계 (2026-10-01)", "areas": areas}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(areas)} areas")
