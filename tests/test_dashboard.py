import re
from pathlib import Path


def test_dashboard_covers_navigation_functions():
    templates = Path(__file__).resolve().parents[1] / "templates"
    base = (templates / "base.html").read_text(encoding="utf-8")
    dashboard = (templates / "dashboard.html").read_text(encoding="utf-8")
    navigation = base.split('<nav class="main-nav">', 1)[1].split("</nav>", 1)[0]
    link_pattern = r"""href="{{\s*url_for\('([^']+)'\)\s*}}"""
    nav_links = set(re.findall(link_pattern, navigation))
    dashboard_links = set(re.findall(link_pattern, dashboard))

    assert "create_group" in nav_links
    assert "delete_group" in nav_links
    assert nav_links - {"dashboard"} <= dashboard_links
