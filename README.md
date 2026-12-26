# bauantrag-check-hessen

**Open, machine-readable rules for checking German building permit applications before submission, starting with Hesse.**

> Status: early development. The rule set is a **draft** and has not yet been fully verified against the official sources. Not legal advice.

## The problem

In Germany, every building permit application (*Bauantrag*) must include a set of documents defined by state law. Each of the 16 states has its own building code, and in Hesse the list of required documents is defined in an administrative decree (*Bauvorlagenerlass*) that exists only as PDF.

As a result, many applications reach the authority incomplete. The building authority then requests the missing documents, often weeks later, and the project stalls. Some authorities return heavily incomplete applications outright, and they are treated as withdrawn.

There is no open, machine-readable version of these requirements that planners, tool builders or authorities could reuse. This project aims to provide one.

## What it does

1. **Rules as data.** Requirements are written as versioned YAML rules. Each rule has an ID, a severity, its legal basis, a validity reference and a `verified` flag.
2. **Deterministic checker.** `bauantrag_check.py` compares an application manifest (which documents were submitted, plus key data from them) against the rules and reports:
   - missing documents (including conditional ones, e.g. a power of attorney only when a representative files the application),
   - contradictions between documents (e.g. number of storeys in the application form vs. the building description),
   - missing data needed for further checks.

The checker never guesses. Every finding points to a rule and its legal basis, so a planner can verify it.

## Quick start

```bash
pip install -r requirements.txt
python bauantrag_check.py rules/hessen/vereinfachtes_verfahren_65_hbo.yaml examples/einfamilienhaus.yaml
```

Example output (the sample application contains deliberate errors):

```
[BLOCKER] HE-65-DOC-002: Unterlage fehlt: Nachweis der Bauvorlageberechtigung ...
[BLOCKER] HE-65-DOC-003: Unterlage fehlt: Vollmacht(en) mit vollständiger Unterschriftenkette
[WARNUNG] HE-65-CON-001: Widersprüchliche Angaben: bauantrag.vollgeschosse = 2, baubeschreibung.vollgeschosse = 1
[WARNUNG] HE-65-DOC-009: Unterlage fehlt: Stellplatznachweis nach örtlicher Stellplatzsatzung

Summe: 2 Blocker, 2 Warnungen, 0 Hinweise
```

Use `--json` for machine-readable output. The exit code is `1` if any blocker was found, so the check can run in pipelines.

Run the tests with `pytest`.

## Repository layout

```
rules/hessen/vereinfachtes_verfahren_65_hbo.yaml   rule set: simplified procedure, § 65 HBO
bauantrag_check.py                                 checker
examples/einfamilienhaus.yaml                      fictional sample application
tests/                                             tests
```

## Rule format

```yaml
- id: HE-65-DOC-003
  type: document_required          # document_required | fields_equal | field_gte | field_present
  document: vollmacht
  title: "Vollmacht(en) mit vollständiger Unterschriftenkette"
  severity: blocker                # blocker | warning | info
  when: { field: vorhaben.antrag_durch_vertreter, op: is_true }
  legal_basis: "BVErl – Fundstelle prüfen"
  verified: false
```

## Roadmap

- [ ] Verify all document rules for § 65 HBO against the current *Bauvorlagenerlass* (version of 4 August 2026)
- [ ] Add the regular procedure (§ 66 HBO) and special buildings
- [ ] Map document types to the file prefixes / XBau codes used by the Bauportal Hessen
- [ ] PDF extraction: generate the application manifest from submitted PDFs (LLM-assisted, validated against a schema)
- [ ] Municipal rules (parking space bylaws) for selected Rhein-Main municipalities
- [ ] Checks against development plans (*Bebauungspläne*) where XPlanung data is available
- [ ] Structure that other states can extend

## Contributing

Corrections from architects, engineers and building authorities are especially welcome: if a rule is wrong, missing or outdated, please open an issue with the official source.

## Disclaimer

This is an automated pre-check, not legal advice. Responsibility for a complete and correct application remains with the qualified planner (*bauvorlageberechtigte Person*).

## Author

Jonathan Möbus, civil engineering student at TU Darmstadt.

## License

MIT
