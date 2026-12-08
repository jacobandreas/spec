"""Hand-written I/O wrapper for migrate_configs (see interface.md).

Everything with side effects lives here; the pure logic is `Migrate` (and
optionally `ValidateRules`) in spec_generated.py, produced by the spec compiler.
"""
import configparser
import json
import sys
import tomllib
from pathlib import Path

import tomli_w
import yaml

import spec_generated

FORMATS = {".json": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml", ".ini": "ini"}


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def parse(text, fmt):
    if fmt == "json":
        return json.loads(text)
    if fmt == "yaml":
        return yaml.safe_load(text) or {}
    if fmt == "toml":
        return tomllib.loads(text)
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # keep key case
    parser.read_string(text)
    return {section: dict(parser.items(section)) for section in parser.sections()}


def ini_value(value):
    return str(value).lower() if isinstance(value, bool) else str(value)


def serialize(data, fmt):
    if fmt == "json":
        return json.dumps(data, indent=2) + "\n"
    if fmt == "yaml":
        return yaml.safe_dump(data, sort_keys=False)
    if fmt == "toml":
        return tomli_w.dumps(data)
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    for section, values in data.items():
        parser[section] = {key: ini_value(value) for key, value in values.items()}
    lines = []
    for section in parser.sections():
        lines.append(f"[{section}]")
        lines += [f"{key} = {value}" for key, value in parser.items(section)]
        lines.append("")
    return "\n".join(lines)


def main():
    rules_path, target = Path(sys.argv[1]), Path(sys.argv[2])
    if not rules_path.is_file():
        fail(f"rules file not found: {rules_path}")
    try:
        rules = json.loads(rules_path.read_text())
    except json.JSONDecodeError:
        fail(f"invalid rules file: {rules_path}")
    if not target.is_dir():
        fail(f"target directory not found: {target}")

    files = []
    for path in sorted(p for p in target.rglob("*") if p.is_file() and p.suffix in FORMATS):
        fmt = FORMATS[path.suffix]
        try:
            data = parse(path.read_text(encoding="utf-8"), fmt)
        except Exception:
            fail(f"failed to parse {path}")
        files.append({"path": path.relative_to(target).as_posix(), "format": fmt, "data": data})

    if hasattr(spec_generated, "ValidateRules"):
        errors = spec_generated.ValidateRules(rules)
        if errors:
            fail(errors[0])

    results = spec_generated.Migrate(rules, files)

    for file, result in zip(files, results):
        if result["data"] != file["data"]:
            (target / file["path"]).write_text(serialize(result["data"], file["format"]), encoding="utf-8")
        if result["rules_applied"]:
            print(json.dumps({"event": "file_updated", "file": file["path"], "rules_applied": result["rules_applied"]}))


main()
