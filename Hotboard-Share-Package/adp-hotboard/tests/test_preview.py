from pathlib import Path

from hotboard.sources import SOURCE_NAMES


ROOT = Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "src" / "hotboard" / "static" / "preview.html"


def test_preview_uses_platform_dropdown_for_all_sources():
    html = PREVIEW.read_text(encoding="utf-8")

    assert 'id="platform-select"' in html
    assert 'value="combined"' in html
    assert 'role="tablist"' not in html
    for source in SOURCE_NAMES:
        assert 'value="{}"'.format(source) in html
        assert 'id="status-{}"'.format(source) in html


def test_preview_does_not_embed_the_local_api_token():
    html = PREVIEW.read_text(encoding="utf-8")

    assert "Authorization" not in html
    assert "local-preview-token-value" not in html

