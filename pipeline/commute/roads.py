"""Typical driving times and nearby main roads.

Points are x, y in metres (EPSG:5186, as in the source). Turn restrictions are not modelled.
"""

from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

ACCESS_METRES = 700
BESIDE_METRES = 20  # links this much further than the closest one count as beside a place too
SAMPLE_METRES = 25


@dataclass
class Link:
    id: str
    name: str
    main: bool
    points: list  # [(x, y), ...] in driving direction
    start: str
    end: str
    open: bool = True  # False for highways, which nobody can join from beside the road

    @property
    def metres(self):
        steps = np.diff(np.array(self.points, dtype=float), axis=0)
        return float(np.hypot(steps[:, 0], steps[:, 1]).sum())


def sample(points):
    """(x, y, share of the length already driven) at least every 25 m along a line."""
    points = np.array(points, dtype=float)
    lengths = np.hypot(*np.diff(points, axis=0).T)
    driven = np.concatenate([[0], np.cumsum(lengths)])
    if driven[-1] == 0:
        return np.array([[*points[0], 0.0]])
    at = np.linspace(0, driven[-1], int(driven[-1] // SAMPLE_METRES) + 2)
    return np.column_stack([np.interp(at, driven, points[:, 0]), np.interp(at, driven, points[:, 1]), at / driven[-1]])


class Samples:
    """Points along a set of links, to find which links are near a place."""

    def __init__(self, links, wanted):
        rows, owners = [], []
        for i, link in enumerate(links):
            if wanted(link):
                rows.append(sample(link.points))
                owners.append(np.full(len(rows[-1]), i))
        rows = np.concatenate(rows) if rows else np.empty((0, 3))
        self.points, self.share = rows[:, :2], rows[:, 2]
        self.owner = np.concatenate(owners) if owners else np.empty(0, dtype=int)
        self.tree = cKDTree(self.points) if len(rows) else None

    def within(self, x, y, metres):
        """(metres away, sample index), nearest first."""
        if self.tree is None:
            return np.empty(0), np.empty(0, dtype=int)
        found = np.array(self.tree.query_ball_point((x, y), metres), dtype=int)
        away = np.hypot(*(self.points[found] - (x, y)).T) if len(found) else np.empty(0)
        order = np.argsort(away, kind="stable")
        return away[order], found[order]


class Network:
    def __init__(self, links):
        self.links = links
        names, nodes = np.unique([n for link in links for n in (link.start, link.end)], return_inverse=True)
        self.size, self.starts, self.finishes = len(names), nodes[0::2], nodes[1::2]
        self.open = Samples(links, lambda link: link.open)
        self.main = Samples(links, lambda link: link.main and link.name)

    def access(self, x, y):
        """{link index: share already driven} for the links beside a place."""
        away, found = self.open.within(x, y, ACCESS_METRES)
        beside = {}
        for metres, row in zip(away, found):
            if metres > away[0] + BESIDE_METRES:
                break
            beside.setdefault(int(self.open.owner[row]), float(self.open.share[row]))
        return beside

    def link_minutes(self, speeds):
        """Minutes per link, infinite where the speed is unknown, so no time rests on a guess."""
        return np.array([
            link.metres / 1000 / speeds[link.id] * 60 if speeds.get(link.id, 0) > 0 else np.inf
            for link in self.links
        ])

    def times_to(self, x, y, costs):
        """What drive needs for one target: minutes from the end of every link, and the links beside it."""
        beside = self.access(x, y)
        target = self.size  # one extra node
        cheapest = {}
        for i, cost in enumerate(costs):
            if np.isfinite(cost):
                pair = self.finishes[i], self.starts[i]  # reversed, to search from the target
                cheapest[pair] = min(cost, cheapest.get(pair, np.inf))
        for i, share in beside.items():
            if np.isfinite(costs[i]):
                pair = target, self.starts[i]
                cheapest[pair] = min(costs[i] * share, cheapest.get(pair, np.inf))
        rows, columns = zip(*cheapest)
        values = [max(v, 1e-6) for v in cheapest.values()]
        graph = csr_matrix((values, (rows, columns)), shape=(self.size + 1, self.size + 1))
        return dijkstra(graph, indices=target)[self.finishes], beside

    def drive(self, x, y, costs, target):
        """Minutes from the road beside x, y to a target from times_to, or None."""
        times, beside = target
        options = []
        for i, share in self.access(x, y).items():
            if not np.isfinite(costs[i]):
                continue
            options.append(costs[i] * (1 - share) + times[i])
            if i in beside and beside[i] >= share:  # both on the same link, target ahead
                options.append(costs[i] * (beside[i] - share))
        best = min(options, default=np.inf)
        return None if not np.isfinite(best) else max(1, round(float(best)))

    def near(self, x, y, within=2000, limit=3):
        """Closest main roads in a straight line, within about 15 m."""
        closest = {}
        for metres, row in zip(*self.main.within(x, y, within)):
            closest.setdefault(self.links[self.main.owner[row]].name, float(metres))
            if len(closest) == limit:
                break
        return [{"name": name, "m": int(round(metres, -1))} for name, metres in closest.items()]
