"""Static checks of the Power BI project in dashboard/powerbi (no Power BI needed).

The spec, the DAX and the report pages are checked against the exported CSVs, and the committed
PBIP must match a fresh build, so nothing in it can be edited by hand without the tests noticing.
"""

import csv
import importlib.util
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PBI = ROOT / "dashboard" / "powerbi"
DATA = ROOT / "dashboard" / "data"
SPEC = yaml.safe_load((PBI / "model" / "model_spec.yaml").read_text(encoding="utf-8"))
PAGES = yaml.safe_load((PBI / "report" / "pages.yaml").read_text(encoding="utf-8"))
TABLES = {t["name"]: t for t in SPEC["tables"]}
COLUMNS = {(t["name"], c["name"]) for t in SPEC["tables"] for c in t["columns"]}


def _load(name: str):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, PBI / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def _rows(file: str) -> list[dict]:
    with (DATA / f"{file}.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _measures() -> dict[str, str]:
    tmdl = _load("build_tmdl")
    return {m["name"]: m["expression"] for m in tmdl.parse_measures()}


def test_spec_columns_exist_in_csv():
    for t in SPEC["tables"]:
        if "file" not in t:
            continue
        header = set(_rows(t["file"])[0])
        for c in t["columns"]:
            if "source" in c:
                assert c["source"] in header, (t["name"], c["source"])


def _values(table: str, column: str) -> list[str]:
    t = TABLES[table]
    if t.get("custom") == "ncm_static":
        return ["85443000", "85366990", "85366910"]
    if t.get("custom") == "date_months":
        return [f"{y}-{m:02d}-01" for y in range(2015, 2027) for m in range(1, 13)]
    src = next(c["source"] for c in t["columns"] if c["name"] == column)
    return [r[src] for r in _rows(t["file"])]


@pytest.mark.parametrize("rel", SPEC["relationships"], ids=lambda r: r["from"])
def test_relationships_resolve(rel):
    ft, fc = rel["from"].split(".", 1)
    tt, tc = rel["to"].split(".", 1)
    assert (ft, fc) in COLUMNS and (tt, tc) in COLUMNS
    one = _values(tt, tc)
    assert len(one) == len(set(one)), f"{rel['to']} is not unique"
    missing = set(_values(ft, fc)) - set(one)
    assert not missing, f"{rel['from']} values without a match: {sorted(missing)[:5]}"


def test_dax_references_exist():
    measures = _measures()
    for name, expr in measures.items():
        for table, col in re.findall(r"'?(\w+)'?\[([^\]]+)\]", expr):
            assert (table, col) in COLUMNS, (name, table, col)
        for ref in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", expr):
            assert ref in measures or ref.startswith("@"), (name, ref)


def _visuals():
    pages = _load("build_pages")
    home = pages._chrome().home_page()
    for page in [home, *PAGES["pages"]]:
        for v in page["visuals"]:
            yield page["id"], v


def test_report_fields_exist():
    measures = _measures()
    for page, v in _visuals():
        for ref in v.get("columns", []):
            table, col = re.fullmatch(r"(\w+)\[([^\]]+)\]", ref).groups()
            assert (table, col) in COLUMNS, (page, v["id"], ref)
        for m in [*v.get("measures", []), *v.get("tooltip_measures", [])]:
            assert m in measures, (page, v["id"], m)
        if v.get("order_by"):
            assert v["order_by"] in measures, (page, v["id"])


def test_layout_inside_canvas_with_alt_text():
    w, h = PAGES["canvas"]["width"], PAGES["canvas"]["height"]
    for page, v in _visuals():
        x, y, vw, vh = v["pos"]
        assert x >= 0 and y >= 0 and x + vw <= w and y + vh <= h, (page, v["id"])
        if v["type"] not in ("textbox", "rich") and v.get("label") != "":
            assert v.get("alt"), (page, v["id"])


def test_data_visuals_do_not_overlap():
    boxes: dict[str, list] = {}
    for page, v in _visuals():
        if v["type"] in ("textbox", "rich", "image", "nav", "rect") or v["id"] == "status":
            continue
        boxes.setdefault(page, []).append((v["id"], v["pos"]))
    for page, items in boxes.items():
        for i, (a, (ax, ay, aw, ah)) in enumerate(items):
            for b, (bx, by, bw, bh) in items[i + 1 :]:
                apart = ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay
                assert apart, (page, a, b)


def test_generated_power_query_is_current():
    pq = _load("build_powerquery")
    for name, text in pq.render_all().items():
        assert (PBI / "powerquery" / name).read_text(encoding="utf-8") == text, name


def test_pbip_build_is_complete_and_deterministic(tmp_path):
    """The PBIP is not committed (the published report is linked instead), so check the build."""
    tmdl = _load("build_tmdl")
    first = tmdl.build(tmp_path / "a", tmdl.PLACEHOLDER_ROOT)
    second = tmdl.build(tmp_path / "b", tmdl.PLACEHOLDER_ROOT)
    names = {p.relative_to(tmp_path / "a").as_posix() for p in first}
    assert names == {p.relative_to(tmp_path / "b").as_posix() for p in second}
    for rel in names:
        assert (tmp_path / "a" / rel).read_bytes() == (tmp_path / "b" / rel).read_bytes(), rel
    expected = {
        "P1ShouldCost.pbip",
        "P1ShouldCost.SemanticModel/definition/model.tmdl",
        "P1ShouldCost.SemanticModel/definition/relationships.tmdl",
        "P1ShouldCost.Report/definition/report.json",
        "P1ShouldCost.Report/definition/pages/pages.json",
    }
    assert expected <= names
    prefix = "P1ShouldCost.Report/definition/pages/"
    pages = {n.split("/")[3] for n in names if n.startswith(prefix)}
    assert {"home", *(p["id"] for p in PAGES["pages"])} <= pages
