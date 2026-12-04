"""Travel minutes over the OpenStreetMap road network, computed locally at no cost.

The network is every drivable way of Trujillo (``data/raw/osm/roads.json``, Overpass). Each
stretch takes the time its length needs at a typical speed for its road class in city
traffic; the shortest path (Dijkstra) from each branch gives the minutes to every cell. One
way streets are treated as two way: advisors move by motorbike, taxi or on foot, and the
error is small next to traffic. There is no live traffic, so minutes are still an estimate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

LAT0 = -8.1
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LNG = 111_320.0 * math.cos(math.radians(LAT0))

# Speed in daytime city traffic (km/h), by OSM road class. Conservative on purpose: the
# network fixes the shape of the trip (rivers, hills, missing links), not traffic.
SPEED_KMH = {
    "motorway": 35, "trunk": 25, "primary": 20, "secondary": 20, "tertiary": 18,
    "unclassified": 15, "residential": 15, "road": 15, "living_street": 10, "service": 10,
}  # fmt: skip
ACCESS_KMH = 10.0  # from a cell centre or a branch to the nearest road, off the network


@dataclass
class RoadGraph:
    xy: np.ndarray  # node positions in metres (local plane)
    graph: csr_matrix  # edge weights in minutes
    tree: cKDTree

    def minutes(self, sources: np.ndarray, targets: np.ndarray) -> np.ndarray:
        """Minutes from every source (lat, lng) to every target: shape (targets, sources)."""
        src_gap, src_node = self.tree.query(_xy(sources))
        dst_gap, dst_node = self.tree.query(_xy(targets))
        on_road = dijkstra(self.graph, directed=False, indices=src_node)  # (sources, nodes)
        access = (src_gap[:, None] + dst_gap[None, :]) / 1000 / ACCESS_KMH * 60
        return (on_road[:, dst_node] + access).T


def _xy(latlng: np.ndarray) -> np.ndarray:
    latlng = np.asarray(latlng, dtype=float)
    return np.column_stack(
        ((latlng[:, 1] + 79.0) * M_PER_DEG_LNG, (latlng[:, 0] - LAT0) * M_PER_DEG_LAT)
    )


def _speed(highway: str) -> float | None:
    return SPEED_KMH.get(highway.removesuffix("_link"))


def build_graph(roads_osm: dict) -> RoadGraph:
    """Graph of the largest connected part of the network (isolated bits are dropped)."""
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in roads_osm["elements"] if e["type"] == "node"}
    index: dict[int, int] = {}
    rows: list[int] = []
    cols: list[int] = []
    speeds: list[float] = []
    for way in roads_osm["elements"]:
        if way["type"] != "way":
            continue
        speed = _speed(way.get("tags", {}).get("highway", ""))
        ids = [n for n in way.get("nodes", []) if n in nodes]
        if speed is None or len(ids) < 2:
            continue
        for a, b in pairwise(ids):
            ia = index.setdefault(a, len(index))
            ib = index.setdefault(b, len(index))
            rows.append(ia)
            cols.append(ib)
            speeds.append(speed)
    latlng = np.array([nodes[n] for n in index])
    xy = _xy(latlng)
    lengths = np.hypot(*(xy[rows] - xy[cols]).T)
    minutes = np.maximum(lengths / 1000 / np.array(speeds) * 60, 1e-6)
    graph = csr_matrix((minutes, (rows, cols)), shape=(len(index), len(index)))

    _, labels = connected_components(graph, directed=False)
    main = labels == np.bincount(labels).argmax()
    keep = np.flatnonzero(main)
    graph = graph[keep][:, keep]
    return RoadGraph(xy=xy[keep], graph=graph, tree=cKDTree(xy[keep]))
