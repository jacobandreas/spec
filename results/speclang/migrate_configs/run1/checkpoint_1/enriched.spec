# Config migration: the pure computation between parsing and writing.
# The wrapper handles CLI arguments, file discovery, choosing config files by
# extension, parsing and serialising formats, file-level errors, writing files
# back in place, preserving formatting, and printing `file_updated` events.

# ---------------------------------------------------------------------------
# Input shapes
# ---------------------------------------------------------------------------

constraint IsRule(rule):
    isinstance(rule, dict)
    "type" in rule
    isinstance(rule["type"], str)

constraint IsReplaceValueRule(rule):
    # {"type": "replace_value", "key": "<dot path>", "value": <any>}
    isinstance(rule, dict)
    rule["type"] == "replace_value"
    isinstance(rule["key"], str)
    "value" in rule

constraint IsRenameKeyRule(rule):
    # {"type": "rename_key", "old_key": "<dot path>", "new_key": "<dot path>"}
    isinstance(rule, dict)
    rule["type"] == "rename_key"
    isinstance(rule["old_key"], str)
    isinstance(rule["new_key"], str)

constraint IsMergeDataRule(rule):
    # {"type": "merge_data", "glob": "<glob>", "data": {...}}
    isinstance(rule, dict)
    rule["type"] == "merge_data"
    isinstance(rule["glob"], str)
    isinstance(rule["data"], dict)

constraint IsConfigFile(f):
    isinstance(f, dict)
    sorted(f.keys()) == ["data", "format", "path"]
    isinstance(f["path"], str)
    f["format"] in ["json", "yaml", "toml", "ini"]

constraint IsFileResult(r):
    isinstance(r, dict)
    sorted(r.keys()) == ["data", "rules_applied"]
    isinstance(r["rules_applied"], list)
    all(isinstance(n, str) for n in r["rules_applied"])

# Result of applying one rule to one file's data.
# "applied" is True when the rule counts as having modified the file
# (doc: "rule names that successfully modified this file").
constraint IsRuleOutcome(o):
    isinstance(o, dict)
    sorted(o.keys()) == ["applied", "data"]
    isinstance(o["applied"], bool)

# ---------------------------------------------------------------------------
# Top level
# ---------------------------------------------------------------------------

# ValidateRules is not defined: the doc says "Rules file is always valid JSON
# with correct schema (you don't need to validate rule schema beyond what's
# needed to apply them)". Invalid JSON / missing file is handled by the wrapper.

module Migrate(rules, files) -> results:
    isinstance(rules, dict)
    all(isinstance(name, str) for name in rules.keys())
    all(IsRule(r) for r in rules.values())
    isinstance(files, list)
    all(IsConfigFile(f) for f in files)
    # One result per file, same order.
    len(results) == len(files)
    all(IsFileResult(r) for r in results)
    results == [MigrateFile(rules, f) for f in files]

# "Apply rules in lexicographic order by rule name." Each rule sees the data
# produced by the rules before it. rules_applied lists the names of rules that
# modified the file, in application order (Example 1: ["prod_env", "rename_db_key"]).
module MigrateFile(rules, f) -> result:
    order = sorted(rules.keys())
    result == Fold(
        lambda step, name: ApplyRule(name, rules[name], f["path"], step),
        {"data": f["data"], "rules_applied": []},
        order,
    )

module ApplyRule(name, rule, path, step) -> next:
    isinstance(step, dict)
    sorted(next.keys()) == ["data", "rules_applied"]
    if rule["type"] == "replace_value":
        outcome1 = ReplaceValue(rule, step["data"])
        next == {
            "data": outcome1["data"],
            "rules_applied": step["rules_applied"] + ([name] if outcome1["applied"] else []),
        }
    elif rule["type"] == "rename_key":
        outcome2 = RenameKey(rule, step["data"])
        next == {
            "data": outcome2["data"],
            "rules_applied": step["rules_applied"] + ([name] if outcome2["applied"] else []),
        }
    elif rule["type"] == "merge_data":
        outcome3 = MergeData(rule, path, step["data"])
        next == {
            "data": outcome3["data"],
            "rules_applied": step["rules_applied"] + ([name] if outcome3["applied"] else []),
        }
    else:
        # Unknown rule type: the doc does not say what happens (schema is
        # promised to be correct). Left unconstrained.
        isinstance(next, dict)
+         # Choice: an unknown rule type is ignored; data and rules_applied
+         # pass through unchanged.
+         next == step

# ---------------------------------------------------------------------------
# Dot-notation key paths
# ---------------------------------------------------------------------------

# "The key uses dot notation to navigate nested structures."
# Behaviour for empty segments (e.g. "a..b") or keys that themselves contain
# "." is not specified by the doc; we simply split on ".".
module SplitPath(key) -> parts:
    isinstance(key, str)
    parts == key.split(".")

# A path exists when every segment names a key in a dict. Paths never refer
# to array indices (doc), so a non-dict along the way means the path does
# not exist.
constraint PathExists(data, parts):
    len(parts) >= 1
    isinstance(data, dict)
    parts[0] in data
    len(parts) == 1 or PathExists(data[parts[0]], parts[1:])

module GetAt(data, parts) -> value:
    PathExists(data, parts)
    if len(parts) == 1:
        value == data[parts[0]]
    else:
        value == GetAt(data[parts[0]], parts[1:])

# Replace the value at an existing path; every other key keeps its value and
# position.
module SetAt(data, parts, value) -> updated:
    PathExists(data, parts)
    list(updated.keys()) == list(data.keys())
    if len(parts) == 1:
        updated == {**data, parts[0]: value}
    else:
        updated == {**data, parts[0]: SetAt(data[parts[0]], parts[1:], value)}

# Rename the last segment of an existing path to new_name, keeping its value
# and its position among its siblings (Example 1: "host" stays where
# "hostname" was, before "port").
module RenameAt(data, parts, new_name) -> updated:
    PathExists(data, parts)
    if len(parts) == 1:
        list(updated.keys()) == [new_name if k == parts[0] else k for k in data.keys()]
        updated == {(new_name if k == parts[0] else k): v for k, v in data.items()}
    else:
        list(updated.keys()) == list(data.keys())
        updated == {**data, parts[0]: RenameAt(data[parts[0]], parts[1:], new_name)}

# ---------------------------------------------------------------------------
# Rule type: replace_value
# ---------------------------------------------------------------------------

# "Replaces the value at a specific key path."
# "If a key path doesn't exist for replace_value ..., skip that rule for that
# file silently."
# Example 4: key "server.timeout" works the same on TOML and INI data
# (INI: section "server", key "timeout"). The new value is stored as given
# (e.g. 60); turning it into INI text is the wrapper's job.
module ReplaceValue(rule, data) -> outcome:
    IsReplaceValueRule(rule)
    IsRuleOutcome(outcome)
    parts = SplitPath(rule["key"])
    if PathExists(data, parts):
        replaced = SetAt(data, parts, rule["value"])
        if replaced != data:
            outcome == {"data": replaced, "applied": True}
        else:
            # The path exists but already holds the target value. The data is
            # unchanged, but whether the rule counts as "applied" (listed in
            # rules_applied) is not specified by the doc. Left unconstrained.
            outcome["data"] == data
+             # Choice: nothing was modified, so the rule is not listed.
+             outcome == {"data": data, "applied": False}
    else:
        # Missing path: skipped silently, not listed.
        outcome == {"data": data, "applied": False}

# ---------------------------------------------------------------------------
# Rule type: rename_key
# ---------------------------------------------------------------------------

# "Renames a key at a specific path ... while preserving its value."
# Skipped silently if old_key's path does not exist.
module RenameKey(rule, data) -> outcome:
    IsRenameKeyRule(rule)
    IsRuleOutcome(outcome)
    old = SplitPath(rule["old_key"])
    new = SplitPath(rule["new_key"])
    if not PathExists(data, old):
        outcome == {"data": data, "applied": False}
    elif old[:-1] == new[:-1]:
        # Same parent: rename the last segment in place (Example 1:
        # "db.hostname" -> "db.host").
        parent = data if len(old) == 1 else GetAt(data, old[:-1])
        if old == new:
            # Renaming a key to itself. The data is unchanged; whether the
            # rule counts as applied is not specified. Left unconstrained.
            outcome["data"] == data
+             # Choice: nothing was modified, so the rule is not listed.
+             outcome == {"data": data, "applied": False}
        elif new[-1] in parent:
            # The target key already exists. The doc does not say whether to
            # overwrite, skip, or something else. Left unconstrained.
            isinstance(outcome, dict)
+             # Choice: skip the rule (do not overwrite the existing key).
+             outcome == {"data": data, "applied": False}
        else:
            outcome == {"data": RenameAt(data, old, new[-1]), "applied": True}
    else:
        # old_key and new_key have different parent paths (a move). The doc
        # only shows same-parent renames and does not say whether this moves
        # the value, creates missing parents, or is skipped. Left unconstrained.
        isinstance(outcome, dict)
+         # Choice: moves across parents are skipped silently, data unchanged.
+         outcome == {"data": data, "applied": False}

# ---------------------------------------------------------------------------
# Rule type: merge_data
# ---------------------------------------------------------------------------

# "Deep merges new data into the config." Nested objects are merged
# recursively. When a key is in both, the merge data's value wins (Example 2:
# logging.level "debug" -> "info"). Lists are not objects, so they are
# replaced as a whole. Existing keys keep their order and new keys are
# appended in merge-data order (Example 2: logging = level, format, handlers;
# cache = ttl, enabled).
module DeepMerge(base, over) -> merged:
    isinstance(base, dict)
    isinstance(over, dict)
    list(merged.keys()) == list(base.keys()) + [k for k in over.keys() if k not in base]
    all(merged[k] == base[k] for k in base.keys() if k not in over)
    all(
        merged[k] == (
            DeepMerge(base[k], over[k])
            if k in base and isinstance(base[k], dict) and isinstance(over[k], dict)
            else over[k]
        )
        for k in over.keys()
    )
+     merged == {
+         j: (
+             DeepMerge(base[j], over[j])
+             if j in base and j in over and isinstance(base[j], dict) and isinstance(over[j], dict)
+             else (over[j] if j in over else base[j])
+         )
+         for j in list(base.keys()) + [m for m in over.keys() if m not in base]
+     }

# "merge_data rules must only run against files whose relative path matches
# their glob." The glob is relative to the target directory (Example 2:
# "**/*" matches "config.yaml").
module MergeData(rule, path, data) -> outcome:
    IsMergeDataRule(rule)
    IsRuleOutcome(outcome)
    if not GlobMatches(rule["glob"], path):
        outcome == {"data": data, "applied": False}
    elif not isinstance(data, dict):
        # The file's top level is not an object (e.g. a JSON array). The doc
        # does not say what merging into it means. Left unconstrained.
        isinstance(outcome, dict)
+         # Choice: skip the rule for non-object top levels, data unchanged.
+         outcome == {"data": data, "applied": False}
    else:
        merged = DeepMerge(data, rule["data"])
        if merged != data:
            outcome == {"data": merged, "applied": True}
        else:
            # The merge changes nothing. Whether the rule counts as applied
            # is not specified. Left unconstrained.
            outcome["data"] == data
+             # Choice: nothing was modified, so the rule is not listed.
+             outcome == {"data": data, "applied": False}
