import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
WIDGET_DIR = ROOT / "adp" / "widget"
ERROR_WIDGET_DIR = ROOT / "adp" / "widget-error"
SOURCES = {
    "weibo",
    "baidu",
    "toutiao",
    "douyin",
    "bilibili",
    "thepaper",
    "netease",
    "tencent",
}


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def test_widget_json_assets_are_valid_and_consistent():
    schema = load_json(WIDGET_DIR / "schema.json")
    default = load_json(WIDGET_DIR / "default.json")

    assert schema["type"] == "object"
    assert schema["required"] == ["board"]

    board = default["board"]
    assert set(board["widget_status"]) == SOURCES
    assert board["view"]["count"] == len(board["view"]["items"])
    assert board["view"]["count"] <= 50

    required_item_fields = {
        "rank",
        "title",
        "url",
        "tag",
        "tag_color",
        "meta",
        "heat_display",
        "rank_change_display",
    }
    for item in board["view"]["items"]:
        assert required_item_fields <= set(item)


def test_widget_template_uses_only_declared_public_components():
    template = (WIDGET_DIR / "template.jsx").read_text(encoding="utf-8")
    components = set(re.findall(r"<([A-Z][A-Za-z0-9]*)", template))
    supported = {
        "Badge",
        "Button",
        "Caption",
        "Card",
        "Col",
        "Divider",
            "Form",
            "Input",
            "ListView",
        "ListViewItem",
        "Row",
        "Spacer",
        "Select",
        "Text",
        "Title",
    }

    assert components <= supported
    assert "sys.chat" in template
    assert "sys.go_to_url" in template
    assert "board.view.items.map" in template
    assert "name=\"platform\"" in template


def test_error_widget_assets_are_valid():
    schema = load_json(ERROR_WIDGET_DIR / "schema.json")
    default = load_json(ERROR_WIDGET_DIR / "default.json")
    template = (ERROR_WIDGET_DIR / "template.jsx").read_text(encoding="utf-8")

    assert schema["type"] == "object"
    assert default == {}
    assert "榜单暂时无法更新" in template
    assert "sys.chat" in template


def test_openapi_contract_matches_backend_route():
    openapi = (ROOT / "adp" / "openapi.yaml").read_text(encoding="utf-8")

    assert "/v1/board/latest:" in openapi
    assert "bearerAuth" in openapi
    assert "board:" in openapi
