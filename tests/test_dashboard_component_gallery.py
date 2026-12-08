"""Static gallery checks, not native GUI or browser accessibility acceptance."""
from html.parser import HTMLParser

import pytest

from dashboard.design.component_gallery import render_gallery
from dashboard.presentation import Evidence, Language, ShellState, Theme, View


class GalleryParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.selected = 0
        self.rows = 0
        self.charts = 0
        self.csp = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        assert tag not in {"script", "iframe", "object", "embed", "form", "input", "button", "link", "base"}
        assert not any(k.startswith("on") for k in attrs)
        assert not set(attrs) & {"src", "srcset", "href", "action", "formaction", "poster", "xlink:href"}
        if attrs.get("aria-current") == "page":
            self.selected += 1
        if tag == "th" and attrs.get("scope") == "row":
            self.rows += 1
        if tag == "svg":
            assert attrs.get("role") == "img" and attrs.get("aria-label")
            self.charts += 1
        if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy":
            self.csp.append(attrs["content"])


@pytest.mark.parametrize("theme", list(Theme))
@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("evidence", list(Evidence))
@pytest.mark.parametrize("view", list(View))
def test_gallery_offline_semantics(theme, language, evidence, view):
    html = render_gallery(ShellState(view=view, theme=theme, language=language, evidence=evidence))
    parser = GalleryParser()
    parser.feed(html)
    parser.close()
    assert parser.selected == 1 and parser.rows == 7
    assert parser.charts == (1 if evidence is Evidence.FIXTURE else 0)
    assert parser.csp == ["default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"]
    missing = "N/D" if language is Language.ES else "N/A"
    assert html.count(f"<strong>{missing}</strong>") == 4
    denied = "No autorizado" if language is Language.ES else "Not authorized"
    assert html.count(denied) == 2
    assert "@import" not in html and "url(" not in html


def test_untyped_state_rejected():
    with pytest.raises(TypeError):
        render_gallery({"connection": "CONNECTED"})


def test_fixture_removal_removes_series():
    state = ShellState(evidence=Evidence.FIXTURE)
    assert "<polyline" in render_gallery(state)
    assert "<polyline" not in render_gallery(state.with_evidence(Evidence.ERROR))
