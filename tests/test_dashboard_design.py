"""Static regression checks for the provisional, disconnected UI-02 lab."""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1] / "dashboard" / "design"
THEMES = ("dark", "light")
FOREGROUNDS = ("text", "muted", "accent", "positive", "negative", "warning", "info", "focus")
BACKGROUNDS = ("background", "panel")


def load_design():
    tokens = json.loads((DESIGN / "tokens.json").read_text(encoding="utf-8"))
    html = (DESIGN / "preview.html").read_text(encoding="utf-8")
    return tokens, html


def luminance(value):
    assert re.fullmatch(r"#[0-9A-Fa-f]{6}", value)
    rgb = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    return sum(v * w for v, w in zip(linear, (0.2126, 0.7152, 0.0722)))


@pytest.mark.parametrize("theme", THEMES)
def test_theme_tokens_match_preview(theme):
    tokens, html = load_design()
    assert tokens["schema_version"] == 1
    assert tokens["status"] == "PROVISIONAL_NOT_APPROVED"
    match = re.search(r"\.theme-" + theme + r"\{([^}]+)\}", html)
    assert match
    declarations = dict(item.split(":", 1) for item in match.group(1).split(";") if item)
    assert declarations == {"--" + key: value for key, value in tokens["themes"][theme].items()}


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("foreground", FOREGROUNDS)
@pytest.mark.parametrize("background", BACKGROUNDS)
def test_text_contrast(theme, foreground, background):
    tokens, _ = load_design()
    colors = tokens["themes"][theme]
    first, second = sorted((luminance(colors[foreground]), luminance(colors[background])))
    assert (second + 0.05) / (first + 0.05) >= 4.5


class OfflineParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.csp = []
        self.sections = 0
        self.chart_labels = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        assert tag not in {"script", "iframe", "object", "embed", "form", "input", "button", "link", "base"}
        assert not any(key.startswith("on") for key in attrs)
        assert not any(key in attrs for key in ("src", "srcset", "href", "action", "formaction", "poster", "xlink:href"))
        if tag == "meta" and attrs.get("http-equiv", "").lower() == "content-security-policy":
            self.csp.append(attrs["content"])
        if tag == "section":
            assert attrs.get("aria-label")
            self.sections += 1
        if tag == "svg" and attrs.get("role") == "img":
            assert "sintéticas" in attrs.get("aria-label", "")
            self.chart_labels += 1


def test_preview_has_no_active_or_remote_surfaces():
    _, html = load_design()
    parser = OfflineParser()
    parser.feed(html)
    parser.close()
    assert parser.csp == ["default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"]
    assert parser.sections == parser.chart_labels == 2
    assert not re.search(r"@import|url\s*\(", html, re.IGNORECASE)


def test_unavailable_account_values_and_decision_are_not_fabricated():
    _, html = load_design()
    assert html.count("<b>N/D</b>") == 6
    assert html.count("Sin decisión verificada") == 2
    assert html.count("SOLO LECTURA · SIN CONEXIÓN") == 2
    assert html.count("no rentabilidad real") == 2
    assert "<b>NO TRADE</b>" not in html
    assert "summary:focus-visible" in html
