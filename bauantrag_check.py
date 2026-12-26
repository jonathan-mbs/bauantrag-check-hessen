#!/usr/bin/env python3
"""bauantrag-check: rule-based completeness and consistency check for building
permit applications (Bauanträge).

Input:
  * a rule file (YAML), e.g. rules/hessen/vereinfachtes_verfahren_65_hbo.yaml
  * an application manifest (YAML) describing the project and the documents
    that were submitted, plus key data extracted from them

The checker is deterministic: every finding points to a rule ID and its legal
basis. Extracting the manifest from PDFs (e.g. with an LLM) is a separate step.

Usage:
  python bauantrag_check.py RULES.yaml APPLICATION.yaml [--json]

Exit code 1 if at least one blocker was found, otherwise 0.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

SEVERITY_ORDER = {"blocker": 0, "warning": 1, "info": 2}
_MISSING = object()


@dataclass
class Finding:
    rule_id: str
    severity: str
    title: str
    message: str
    legal_basis: str | None = None
    verified: bool = False
    hint: str | None = None


# --- Loading -----------------------------------------------------------------

def load_yaml(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def index_documents(application: dict) -> dict[str, dict]:
    """Map document type -> merged data of all documents of that type."""
    docs: dict[str, dict] = {}
    for doc in application.get("dokumente", []) or []:
        typ = doc.get("typ")
        if not typ:
            continue
        merged = docs.setdefault(typ, {})
        merged.update(doc.get("daten") or {})
    return docs


def resolve(path: str, application: dict, docs: dict[str, dict]) -> Any:
    """Resolve 'vorhaben.x' against the project data, '<doctype>.<field>'
    against the extracted document data."""
    head, _, field = path.partition(".")
    if head == "vorhaben":
        return (application.get("vorhaben") or {}).get(field, _MISSING)
    if head not in docs:
        return _MISSING
    return docs[head].get(field, _MISSING)


# --- Conditions --------------------------------------------------------------

def condition_holds(cond: dict | None, application: dict, docs: dict) -> bool:
    if not cond:
        return True
    value = resolve(cond["field"], application, docs)
    op = cond.get("op", "is_true")
    if value is _MISSING:
        # Unknown project data: be conservative and apply the rule.
        return True
    target = cond.get("value")
    if op == "is_true":
        return bool(value)
    if op == "is_false":
        return not bool(value)
    if op == "==":
        return value == target
    if op == "!=":
        return value != target
    if op == ">":
        return value > target
    if op == ">=":
        return value >= target
    if op == "<":
        return value < target
    if op == "<=":
        return value <= target
    raise ValueError(f"Unknown operator: {op}")


# --- Rule evaluation ---------------------------------------------------------

def _finding(rule: dict, message: str) -> Finding:
    return Finding(
        rule_id=rule["id"],
        severity=rule.get("severity", "warning"),
        title=rule.get("title", ""),
        message=message,
        legal_basis=rule.get("legal_basis"),
        verified=bool(rule.get("verified", False)),
        hint=rule.get("hint"),
    )


def check_rule(rule: dict, application: dict, docs: dict) -> Finding | None:
    if not condition_holds(rule.get("when"), application, docs):
        return None

    rtype = rule["type"]

    if rtype == "document_required":
        if rule["document"] not in docs:
            return _finding(rule, f"Unterlage fehlt: {rule.get('title', rule['document'])}")
        return None

    if rtype == "fields_equal":
        values = {f: resolve(f, application, docs) for f in rule["fields"]}
        present = {f: v for f, v in values.items() if v is not _MISSING}
        if len(present) < 2:
            return None  # nothing to compare; missing documents are reported elsewhere
        if len({json.dumps(v, default=str, sort_keys=True) for v in present.values()}) > 1:
            details = ", ".join(f"{f} = {v!r}" for f, v in present.items())
            return _finding(rule, f"Widersprüchliche Angaben: {details}")
        return None

    if rtype == "field_gte":
        value = resolve(rule["field"], application, docs)
        minimum = resolve(rule["min_field"], application, docs)
        if value is _MISSING or minimum is _MISSING:
            return None
        if value < minimum:
            return _finding(rule, f"{rule['field']} = {value} ist kleiner als {rule['min_field']} = {minimum}")
        return None

    if rtype == "field_present":
        doc_type = rule["field"].split(".", 1)[0]
        if doc_type not in docs:
            return None
        if resolve(rule["field"], application, docs) in (_MISSING, None, ""):
            return _finding(rule, f"Angabe fehlt: {rule['field']}")
        return None

    raise ValueError(f"Unknown rule type in {rule.get('id')}: {rtype}")


def run_checks(rules: dict, application: dict) -> list[Finding]:
    docs = index_documents(application)
    findings = [f for r in rules.get("rules", []) if (f := check_rule(r, application, docs))]
    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.rule_id))
    return findings


# --- Output ------------------------------------------------------------------

LABELS = {"blocker": "BLOCKER", "warning": "WARNUNG", "info": "HINWEIS"}


def format_report(rules: dict, application: dict, findings: list[Finding]) -> str:
    meta = rules.get("meta", {})
    project = (application.get("vorhaben") or {}).get("bezeichnung", "(ohne Bezeichnung)")
    lines = [
        f"Prüfbericht: {project}",
        f"Regelsatz: {meta.get('state')} / {meta.get('procedure_legal_basis')} "
        f"({meta.get('status', 'unknown')}, Stand {meta.get('last_reviewed')})",
        "",
    ]
    if not findings:
        lines.append("Keine Befunde für die geprüften Regeln.")
    for f in findings:
        lines.append(f"[{LABELS.get(f.severity, f.severity.upper())}] {f.rule_id}: {f.message}")
        if f.legal_basis:
            flag = "" if f.verified else " (Fundstelle ungeprüft)"
            lines.append(f"    Grundlage: {f.legal_basis}{flag}")
        if f.hint:
            lines.append(f"    Hinweis: {f.hint}")
    counts = {s: sum(f.severity == s for f in findings) for s in SEVERITY_ORDER}
    lines += [
        "",
        f"Summe: {counts['blocker']} Blocker, {counts['warning']} Warnungen, {counts['info']} Hinweise",
        "Automatischer Vorab-Check, keine Rechtsberatung. Verantwortlich bleibt die "
        "bauvorlageberechtigte Person.",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bauantrag completeness check")
    parser.add_argument("rules", help="Rule file (YAML)")
    parser.add_argument("application", help="Application manifest (YAML)")
    parser.add_argument("--json", action="store_true", help="Output findings as JSON")
    args = parser.parse_args(argv)

    rules = load_yaml(args.rules)
    application = load_yaml(args.application)
    findings = run_checks(rules, application)

    if args.json:
        print(json.dumps([asdict(f) for f in findings], ensure_ascii=False, indent=2))
    else:
        print(format_report(rules, application, findings))

    return 1 if any(f.severity == "blocker" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
