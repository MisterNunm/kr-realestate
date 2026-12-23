"""Typical driving times and nearby main roads on the standard node-link network.

Points are projected x, y in metres. Turn restrictions are not modelled.
"""

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

MAX_ACCESS_METRES = 500


@dataclass
class Link:
    id: str
    start: str
    end: str
    metres: float
    name: str
    main: bool
    points: list  # [(x, y), ...]


class Network:
    def __init__(self, links, node_points):
        """node_points maps node id to (x, y)."""
        self.links = links
        self.nodes = sorted({n for link in links for n in (link.start, link.end)})
        self.index = {n: i for i, n in enumerate(self.nodes)}
        self.tree = cKDTree([node_points[n] for n in self.nodes])

    def nearest_node(self, x, y):
        """Node index, or None when no road is within 500 m."""
        away, i = self.tree.query((x, y))
        return int(i) if away <= MAX_ACCESS_METRES else None

    def minutes_to(self, target, speeds):
        """Minutes from every node to one target node. speeds maps link id to km/h.

        Links with no speed are left out, so a time never rests on a guessed speed.
        """
        fastest = {}
        for link in self.links:
            speed = speeds.get(link.id)
            if not speed or speed <= 0:
                continue
            pair = self.index[link.end], self.index[link.start]  # reversed, to search from the target
            cost = max(link.metres / 1000 / speed * 60, 1e-6)
            fastest[pair] = min(cost, fastest.get(pair, np.inf))
        size = len(self.nodes)
        rows = [p[0] for p in fastest]
        columns = [p[1] for p in fastest]
        graph = csr_matrix((list(fastest.values()), (rows, columns)), shape=(size, size))
        return dijkstra(graph, indices=target)


class MainRoads:
    def __init__(self, links, spacing=50):
        """Samples main roads every 50 m, so distances are within about 25 m."""
        points, self.names = [], []
        for link in links:
            if not link.main or not link.name:
                continue
            for (x1, y1), (x2, y2) in zip(link.points, link.points[1:]):
                steps = max(1, int(np.hypot(x2 - x1, y2 - y1) // spacing) + 1)
                for t in np.linspace(0, 1, steps + 1):
                    points.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
                    self.names.append(link.name)
        self.tree = cKDTree(points) if points else None

    def near(self, x, y, within=2000, limit=3):
        if self.tree is None:
            return []
        closest = defaultdict(lambda: np.inf)
        for i in self.tree.query_ball_point((x, y), within):
            closest[self.names[i]] = min(closest[self.names[i]], np.hypot(*(self.tree.data[i] - (x, y))))
        ranked = sorted(closest.items(), key=lambda item: item[1])[:limit]
        return [{"name": name, "m": int(round(away, -1))} for name, away in ranked]
