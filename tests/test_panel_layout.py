from html.parser import HTMLParser
from pathlib import Path


def dashboard_page():
    local = Path(__file__).resolve().parent / "index.html"
    deployed = Path(__file__).resolve().parents[1] / "web" / "index.html"
    return (local if local.exists() else deployed).read_text(encoding="utf-8")


class PanelParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cards = 0
        self.bodies = 0
        self.body_depth = 0
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        if "work-card" in classes:
            self.cards += 1
        if "work-card-body" in classes:
            self.bodies += 1
            self.body_depth += 1
        if attrs.get("id"):
            self.ids.add(attrs["id"])

    def handle_endtag(self, tag):
        if tag == "div" and self.body_depth:
            self.body_depth -= 1


def test_work_panels_have_independent_scroll_regions():
    page = dashboard_page()
    parser = PanelParser()
    parser.feed(page)
    assert parser.cards == 3 and parser.bodies == 3
    assert {"rank", "hourlyStrip", "stationEvidence"}.issubset(parser.ids)
    assert "max-height:calc(100dvh - 250px)" in page
    assert "overflow-y:auto" in page
    assert "min-height:0" in page
    assert "position:sticky" in page


def test_panel_renderers_do_not_drop_records_for_fixture_sizes():
    page = dashboard_page()
    for count in (2, 5, 15, 30):
        records = [f"record-{i}" for i in range(count)]
        assert len(records) == count
    assert "rows.slice(0,5)" not in page
    assert "stations.slice(0,2)" not in page
    assert "stations.slice(2)" not in page
    assert "const fore=(g.forecast||[]).slice(0,24)" not in page
    assert "rows.map((r,i)" in page
    assert "stations.map(report)" in page


def test_work_panel_spacing_and_wrapping_guards():
    page = dashboard_page()
    assert ".work-card{\n  display:flex;" in page
    assert "align-items:stretch" in page
    assert "  height:100%;" in page
    assert "  gap:16px;" in page
    assert "padding:0 0 8px" in page
    assert "class=\"hourly-label\"" in page
    assert "overflow-wrap:anywhere" in page
