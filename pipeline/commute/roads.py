"""Typical driving times and nearby main roads in 서울.

Points are x, y in metres (EPSG:5181). Turn restrictions are not modelled, and link ends
within 20 m of each other count as one junction.
"""

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

JUNCTION_METRES = 20
ACCESS_METRES = 700
SAMPLE_METRES = 25


@dataclass
class Link:
    id: str
    name: str
    main: bool
    points: list  # [(x, y), ...] in driving direction

    @property
    def metres(self):
        steps = np.diff(np.array(self.points, dtype=float), axis=0)
        return float(np.hypot(steps[:, 0], steps[:, 1]).sum())


def sample(points):
    """(x, y, share of the length already driven) about every 25 m along a line."""
    points = np.array(points, dtype=float)
    lengths = np.hypot(*np.diff(points, axis=0).T)
    driven = np.concatenate([[0], np.cumsum(lengths)])
    if driven[-1] == 0:
        return np.array([[*points[0], 0.0]])
    at = np.linspace(0, driven[-1], int(driven[-1] // SAMPLE_METRES) + 2)
    return np.column_stack([np.interp(at, driven, points[:, 0]), np.interp(at, driven, points[:, 1]), at / driven[-1]])


class Network:
    def __init__(self, links):
        self.links = links
        ends = np.array([p for link in links for p in (link.points[0], link.points[-1])], dtype=float)
        pairs = cKDTree(ends).query_pairs(JUNCTION_METRES, output_type="ndarray")
        joined = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(ends), len(ends)))
        self.size, label = connected_components(joined, directed=False)
        self.starts, self.finishes = label[0::2], label[1::2]
        samples = [(x, y, share, i) for i, link in enumerate(links) for x, y, share in sample(link.points)]
        self.samples = np.array(samples)
        self.tree = cKDTree(self.samples[:, :2])
        self.main = [i for i, link in enumerate(links) if link.main and link.name]

    def access(self, x, y):
        """{link index: (metres away, share already driven)} for links about as close as the closest one."""
        away, _ = self.tree.query((x, y))
        if away > ACCESS_METRES:
            return {}
        best = {}
        for row in self.tree.query_ball_point((x, y), away + JUNCTION_METRES):
            sx, sy, share, i = self.samples[row]
            metres = float(np.hypot(sx - x, sy - y))
            if int(i) not in best or metres < best[int(i)][0]:
                best[int(i)] = metres, share
        return best

    def link_minutes(self, speeds):
        """Minutes per link, infinite where the speed is unknown, so no time rests on a guess."""
        return np.array([
            link.metres / 1000 / speeds[link.id] * 60 if speeds.get(link.id, 0) > 0 else np.inf
            for link in self.links
        ])

    def times_to(self, x, y, costs):
        """What drive needs for one target: minutes from the end of every link, and the links beside it."""
        beside = self.access(x, y)
        size, arrive = self.size, self.size  # one extra node for the target
        cheapest = {}
        for i, cost in enumerate(costs):
            if np.isfinite(cost):
                pair = self.finishes[i], self.starts[i]  # reversed, to search from the target
                cheapest[pair] = min(cost, cheapest.get(pair, np.inf))
        for i, (_, share) in beside.items():
            if np.isfinite(costs[i]):
                pair = arrive, self.starts[i]
                cheapest[pair] = min(costs[i] * share, cheapest.get(pair, np.inf))
        rows, columns = zip(*cheapest)
        values = [max(v, 1e-6) for v in cheapest.values()]
        graph = csr_matrix((values, (rows, columns)), shape=(size + 1, size + 1))
        return dijkstra(graph, indices=arrive)[self.finishes], beside

    def drive(self, x, y, costs, target):
        """Minutes from the road beside x, y to a target from times_to, or None."""
        times, beside = target
        options = []
        for i, (_, share) in self.access(x, y).items():
            if not np.isfinite(costs[i]):
                continue
            options.append(costs[i] * (1 - share) + times[i])
            if i in beside and beside[i][1] >= share:  # both on the same link, target ahead
                options.append(costs[i] * (beside[i][1] - share))
        best = min(options, default=np.inf)
        return None if not np.isfinite(best) else max(1, round(float(best)))

    def near(self, x, y, within=2000, limit=3):
        """Closest main roads in a straight line, within about 15 m."""
        closest = defaultdict(lambda: np.inf)
        main = set(self.main)
        for row in self.tree.query_ball_point((x, y), within):
            sx, sy, _, i = self.samples[row]
            if int(i) in main:
                name = self.links[int(i)].name
                closest[name] = min(closest[name], float(np.hypot(sx - x, sy - y)))
        ranked = sorted(closest.items(), key=lambda item: item[1])[:limit]
        return [{"name": name, "m": int(round(metres, -1))} for name, metres in ranked]
