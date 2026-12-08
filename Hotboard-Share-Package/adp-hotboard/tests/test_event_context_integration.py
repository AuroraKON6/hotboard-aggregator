import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADP = ROOT / "adp"


def test_hotboard_widget_routes_search_and_items_to_event_timeline():
    template = (ADP / "widget" / "template.jsx").read_text(encoding="utf-8")

    assert 'name="query"' in template
    assert 'intent: \'event_timeline\'' in template
    assert "query: item.title" in template
    assert "url: item.url" in template
    assert 'label="原报道"' in template
    assert 'label="事件脉络"' in template


def test_event_timeline_assets_are_complete_and_do_not_show_confidence():
    widget = ADP / "widget-event-timeline"
    template = (widget / "template.jsx").read_text(encoding="utf-8")
    schema = json.loads((widget / "schema.json").read_text(encoding="utf-8"))
    default = json.loads((widget / "default.json").read_text(encoding="utf-8"))

    assert "confidence" not in template
    assert "confidence" not in json.dumps(schema, ensure_ascii=False)
    assert "confidence" not in json.dumps(default, ensure_ascii=False)
    assert 'value="○"' in template
    assert 'label="新"' in template

    timeline_required = set(schema["properties"]["timeline"]["required"])
    assert timeline_required <= set(default["timeline"])

    node_schema = schema["properties"]["timeline"]["properties"]["nodes"]["items"]
    node_required = set(node_schema["required"])
    assert default["timeline"]["nodes"]
    for node in default["timeline"]["nodes"]:
        assert node_required <= set(node)


def test_integrated_setup_and_event_tool_are_shipped():
    assert (ADP / "INTEGRATED_EVENT_CONTEXT_SETUP.md").is_file()
    assert (ADP / "event-context-openapi.yaml").is_file()
    assert (ADP / "EVENT_TIMELINE_LLM_PROMPT.md").is_file()
    assert (ROOT.parent / "event-context-service" / "backend" / "app" / "main.py").is_file()
