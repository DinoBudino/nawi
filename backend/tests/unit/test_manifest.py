import json

from nawi.pipeline import manifest


def _overpass(path, elements, when):
    path.write_text(json.dumps({"osm3s": {"timestamp_osm_base": when}, "elements": elements}))


def test_same_osm_points_downloaded_twice_have_the_same_fingerprint(tmp_path):
    osm = tmp_path / "osm"
    osm.mkdir()
    a, b = {"type": "node", "id": 1, "lat": 1}, {"type": "node", "id": 2, "lat": 2}
    _overpass(osm / "x.json", [a, b], "2026-12-02T10:00:00Z")
    first = manifest.fingerprint(osm / "x.json")
    _overpass(osm / "x.json", [b, a], "2026-12-03T10:00:00Z")  # other time, other order
    assert manifest.fingerprint(osm / "x.json") == first
    _overpass(osm / "x.json", [a], "2026-12-03T10:00:00Z")  # a point less
    assert manifest.fingerprint(osm / "x.json") != first


def test_compare_reports_changed_missing_and_extra_files(tmp_path):
    (tmp_path / "sbs").mkdir()
    (tmp_path / "sbs" / "a.XLS").write_bytes(b"a")
    (tmp_path / "sbs" / "b.XLS").write_bytes(b"b")
    expected = manifest.snapshot(tmp_path)
    (tmp_path / "sbs" / "b.XLS").write_bytes(b"b2")
    (tmp_path / "sbs" / "c.XLS").write_bytes(b"c")
    (tmp_path / "sbs" / "a.XLS").unlink()
    result = manifest.compare(tmp_path, expected)
    assert result == {
        "ok": [],
        "different": ["sbs/b.XLS"],
        "missing": ["sbs/a.XLS"],
        "extra": ["sbs/c.XLS"],
    }


def test_the_committed_manifest_covers_every_source():
    folders = {name.split("/")[0] for name in manifest.load()}
    assert {
        "osm",
        "sbs",
        "sunat",
        "census",
        "districts",
        "meta_population",
        "open_buildings",
    } <= folders
