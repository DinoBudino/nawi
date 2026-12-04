"""Travel minutes over a tiny made-up road network."""

import numpy as np
import pytest

from nawi.geo.roads import build_graph


def _node(i, lat, lng):
    return {"type": "node", "id": i, "lat": lat, "lon": lng}


def _way(i, nodes, highway):
    return {"type": "way", "id": i, "nodes": nodes, "tags": {"highway": highway}}


# An L-shaped residential street (1 + 1 km) and a primary road that shortcuts it, plus an
# island that is not connected to anything.
ROADS = {
    "elements": [
        _node(1, -8.10, -79.03),
        _node(2, -8.10, -79.0209),  # ~1 km east
        _node(3, -8.1090, -79.0209),  # ~1 km south
        _node(9, -8.20, -79.20),
        _node(10, -8.201, -79.20),
        _way(100, [1, 2, 3], "residential"),
        _way(101, [1, 3], "primary"),
        _way(102, [9, 10], "residential"),
    ]
}


def test_shortest_path_uses_the_faster_road():
    graph = build_graph(ROADS)
    assert graph.graph.shape[0] == 3  # the island is dropped
    minutes = graph.minutes(np.array([[-8.10, -79.03]]), np.array([[-8.1090, -79.0209]]))
    # Diagonal ~1.41 km at 20 km/h (4.2 min) beats 2 km at 15 km/h (8 min).
    assert minutes[0, 0] == pytest.approx(1.414 / 20 * 60, rel=0.03)


def test_points_off_the_network_add_the_access_leg():
    graph = build_graph(ROADS)
    on = graph.minutes(np.array([[-8.10, -79.03]]), np.array([[-8.10, -79.0209]]))[0, 0]
    off = graph.minutes(np.array([[-8.10, -79.03]]), np.array([[-8.1009, -79.0209]]))[0, 0]
    assert off == pytest.approx(on + 0.1 / 10 * 60, rel=0.05)  # 100 m at 10 km/h
