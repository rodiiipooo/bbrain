"""Step 1 — schema loader + validator tests. Must fail loudly on bad schemas."""

import pytest

from bbrain.schema import SchemaError, load_schema, load_schema_dict

SCHEMA_PATH = "schema.yaml"


def test_loads_real_schema():
    schema = load_schema(SCHEMA_PATH)
    assert "entity" in schema.node_types
    assert schema.node_types["entity"].attributes["name"].required
    assert schema.node_types["entity"].attributes["name"].weight == 10
    assert schema.coverage.stop_below_weight == 4
    assert schema.coverage.max_questions == 40
    assert any(r.type == "entity" for r in schema.coverage.roots)
    assert len(schema.deduction_rules) == 7
    assert schema.provenance_defaults["source"] == "manual_questionnaire"


def test_required_attributes_helper():
    schema = load_schema(SCHEMA_PATH)
    req = {a.name for a in schema.node_types["offering"].required_attributes()}
    assert req == {"name", "kind", "price_model"}


def test_missing_file():
    with pytest.raises(SchemaError):
        load_schema("does-not-exist.yaml")


def test_unknown_relationship_target_fails():
    bad = {
        "node_types": {
            "entity": {
                "attributes": {"name": {"required": True, "weight": 1, "type": "string"}},
                "relationships": [{"type": "OFFERS", "target": "ghost", "min": 1, "weight": 1}],
            }
        }
    }
    with pytest.raises(SchemaError, match="unknown node type"):
        load_schema_dict(bad)


def test_deduction_rule_unknown_node_fails():
    bad = {
        "node_types": {"entity": {"attributes": {"name": {"required": True, "weight": 1, "type": "string"}}}},
        "deduction_rules": [
            {"id": "r1", "trigger": {"node": "ghost"}, "effect": {"flag_opportunity": {"type": "X"}}}
        ],
    }
    with pytest.raises(SchemaError, match="unknown node type"):
        load_schema_dict(bad)


def test_require_relationship_effect_validates_targets():
    bad = {
        "node_types": {"entity": {"attributes": {"name": {"required": True, "weight": 1, "type": "string"}}}},
        "deduction_rules": [
            {
                "id": "r1",
                "trigger": {"node": "entity"},
                "effect": {"require_relationship": {"from": "entity", "type": "X", "target": "ghost"}},
            }
        ],
    }
    with pytest.raises(SchemaError, match="unknown node type"):
        load_schema_dict(bad)


def test_enum_without_options_fails():
    bad = {
        "node_types": {
            "entity": {"attributes": {"stage": {"required": True, "weight": 1, "type": "enum"}}}
        }
    }
    with pytest.raises(SchemaError, match="must declare options"):
        load_schema_dict(bad)


def test_duplicate_rule_id_fails():
    bad = {
        "node_types": {"entity": {"attributes": {"name": {"required": True, "weight": 1, "type": "string"}}}},
        "deduction_rules": [
            {"id": "dup", "trigger": {"node": "entity"}, "effect": {"flag_opportunity": {"type": "A"}}},
            {"id": "dup", "trigger": {"node": "entity"}, "effect": {"flag_opportunity": {"type": "B"}}},
        ],
    }
    with pytest.raises(SchemaError, match="duplicate"):
        load_schema_dict(bad)
