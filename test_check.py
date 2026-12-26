from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bauantrag_check import load_yaml, run_checks  # noqa: E402

RULES = load_yaml(ROOT / "rules/hessen/vereinfachtes_verfahren_65_hbo.yaml")


def ids(findings):
    return {f.rule_id for f in findings}


def test_example_finds_planted_errors():
    app = load_yaml(ROOT / "examples/einfamilienhaus.yaml")
    found = ids(run_checks(RULES, app))
    assert {"HE-65-DOC-002", "HE-65-DOC-003", "HE-65-DOC-009", "HE-65-CON-001"} <= found
    assert "HE-65-CON-003" not in found  # Flurstück matches


def test_conditional_rules_skip_when_not_applicable():
    app = load_yaml(ROOT / "examples/einfamilienhaus.yaml")
    app["vorhaben"]["antrag_durch_vertreter"] = False
    app["vorhaben"]["neue_wohneinheiten"] = 0
    found = ids(run_checks(RULES, app))
    assert "HE-65-DOC-003" not in found
    assert "HE-65-DOC-009" not in found


def test_complete_application_has_no_blockers():
    app = load_yaml(ROOT / "examples/einfamilienhaus.yaml")
    app["dokumente"] += [
        {"typ": "bauvorlageberechtigung"},
        {"typ": "vollmacht"},
        {"typ": "stellplatznachweis",
         "daten": {"stellplaetze_nachgewiesen": 2, "stellplaetze_erforderlich": 2}},
    ]
    for doc in app["dokumente"]:
        if doc["typ"] == "baubeschreibung":
            doc["daten"]["vollgeschosse"] = 2
    findings = run_checks(RULES, app)
    assert not [f for f in findings if f.severity in ("blocker", "warning")]


def test_too_few_parking_spaces_is_flagged():
    app = {
        "vorhaben": {"neue_wohneinheiten": 2},
        "dokumente": [{"typ": "stellplatznachweis",
                       "daten": {"stellplaetze_nachgewiesen": 1, "stellplaetze_erforderlich": 2}}],
    }
    assert "HE-65-CON-004" in ids(run_checks(RULES, app))
