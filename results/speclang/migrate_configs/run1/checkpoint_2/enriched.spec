# Config Migration Tool: base spec (checkpoints 1 and 2).
#
# The wrapper does argument parsing, file discovery and extension filtering,
# parsing and serialising every format, writing files back, error messages for
# missing or unparseable files, and the JSONL output. This spec covers only
# the pure computation: validating the rules and migrating the parsed data.
#
# Every rule application below returns an "outcome":
#   {"applied": True,  "data": new_data}   the rule ran on this file
#   {"applied": False, "data": data}       the rule was skipped for this file


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

constraint IsConfigFile(f):
    isinstance(f, dict)
    sorted(f.keys()) == ["data", "format", "path"]
    isinstance(f["path"], str)
    f["format"] in ["json", "yaml", "toml", "ini"]


# ---------------------------------------------------------------------------
# Top level
# ---------------------------------------------------------------------------

module Migrate(rules, files) -> results:
    isinstance(rules, dict)
    isinstance(files, list)
    all(IsConfigFile(f) for f in files)
    # The wrapper calls Migrate only when ValidateRules(rules) returned no errors.
    # "Rules are applied in lexicographic order by rule name."
    order = sorted(rules.keys())
    # One result per file, in the same order.
    len(results) == len(files)
    # "Patterns and templates are evaluated per-file with no state carried
    # between files": each file is migrated independently.
    results == [MigrateFile(rules, order, f) for f in files]


module MigrateFile(rules, order, f) -> result:
    # Rules are applied one after another, each one seeing the data produced
    # by the previous rules. Checkpoint 2, Example 4 shows this: "add_defaults"
    # sets environment=production, then "set_description" reads it.
    result == Fold(
        lambda st, n: Step(st, n, rules[n], f["path"]),
        {"data": f["data"], "rules_applied": []},
        order,
    )


module Step(state, name, rule, path) -> new_state:
    outcome = ApplyRule(rule, path, state["data"])
    if not outcome["applied"]:
        # Skipped rule: the data is unchanged and the rule is not recorded.
        new_state == state
    elif outcome["data"] != state["data"]:
        # "rules_applied: Array of rule names that successfully modified this
        # file, in the order they were applied".
        new_state == {
            "data": outcome["data"],
            "rules_applied": state["rules_applied"] + [name],
        }
    else:
        # The rule ran but produced data equal to the input (for example a
        # replace_value with the value already present). The documentation
        # does not say whether this counts as "successfully modified", so
        # recording the name is left open.
        new_state["data"] == outcome["data"]
        new_state["rules_applied"] in [
            state["rules_applied"],
            state["rules_applied"] + [name],
        ]
+         # Choice: equal data is not a modification, so the name is not recorded.
+         new_state == {"data": outcome["data"], "rules_applied": state["rules_applied"]}


module ApplyRule(rule, path, data) -> outcome:
    t = rule["type"]
    if t == "replace_value":
        outcome == ReplaceValue(rule, data)
    elif t == "rename_key":
        outcome == RenameKey(rule, data)
    elif t == "merge_data":
        outcome == MergeData(rule, path, data)
    elif t == "pattern_replace":
        outcome == PatternReplace(rule, data)
    elif t == "template_string":
        outcome == TemplateString(rule, data)
    elif t == "conditional_replace":
        outcome == ConditionalReplace(rule, data)
    else:
        # Unknown rule type: not described ("Rules file is always valid JSON
        # with correct schema"). Unconstrained.
        isinstance(outcome, dict)
+         # Choice: an unknown rule type is skipped (validation rejects it anyway).
+         outcome == Skipped(data)


module Skipped(data) -> outcome:
    outcome == {"applied": False, "data": data}


module Applied(data) -> outcome:
    outcome == {"applied": True, "data": data}


# ---------------------------------------------------------------------------
# Key paths (dot notation)
# "Key paths in dot notation never refer to array indices." Dot-notation
# paths are lists of strings and go only through dicts. Paths found by
# pattern matching may also contain int list indices.
# ---------------------------------------------------------------------------

module SplitKey(key) -> parts:
    parts == key.split(".")


module HasPath(d, parts) -> ok:
    if len(parts) == 0:
        ok == True
    elif isinstance(d, dict) and isinstance(parts[0], str) and parts[0] in d:
        ok == HasPath(d[parts[0]], parts[1:])
    elif (isinstance(d, list) and isinstance(parts[0], int)
          and not isinstance(parts[0], bool)
          and 0 <= parts[0] and parts[0] < len(d)):
        ok == HasPath(d[parts[0]], parts[1:])
    else:
        ok == False


module GetAt(d, parts) -> v:
    # Requires HasPath(d, parts).
    if len(parts) == 0:
        v == d
    else:
        v == GetAt(d[parts[0]], parts[1:])


module SetAt(d, parts, value) -> d2:
    # Requires HasPath(d, parts[:-1]). Replaces the value at the path and
    # leaves everything else unchanged.
    if len(parts) == 0:
        d2 == value
    elif isinstance(d, list):
        d2 == d[:parts[0]] + [SetAt(d[parts[0]], parts[1:], value)] + d[parts[0] + 1:]
    elif len(parts) == 1:
        d2 == {**d, parts[0]: value}
    else:
        d2 == {**d, parts[0]: SetAt(d[parts[0]], parts[1:], value)}


# ---------------------------------------------------------------------------
# replace_value (checkpoint 1)
# ---------------------------------------------------------------------------

module ReplaceValue(rule, data) -> outcome:
    parts = SplitKey(rule["key"])
    if HasPath(data, parts):
        # "Replaces the value at a specific key path." In INI files the new
        # value may be a non-string (Example 4: timeout = 60). Serialising it
        # is the wrapper's job.
        outcome == Applied(SetAt(data, parts, rule["value"]))
    else:
        # "If a key path doesn't exist for replace_value ... skip that rule
        # for that file silently"
        outcome == Skipped(data)


# ---------------------------------------------------------------------------
# rename_key (checkpoint 1)
# ---------------------------------------------------------------------------

module RenameKey(rule, data) -> outcome:
    old = SplitKey(rule["old_key"])
    new = SplitKey(rule["new_key"])
    if not HasPath(data, old):
        # A missing path means the rule is skipped silently.
        outcome == Skipped(data)
    elif old[:-1] == new[:-1]:
        # Rename within the same parent (as in Example 1): the old key is
        # removed and the new key holds the old value ("preserving its
        # value"). If new_key already existed, it now holds the old value.
        # Key order is not specified (Example 1 shows "host" in the position
        # "hostname" had). Dict equality ignores order, so this spec does not
        # pin it.
        parent = GetAt(data, old[:-1])
        renamed = {
            **{k: v for k, v in parent.items() if k != old[-1]},
            new[-1]: parent[old[-1]],
        }
        outcome == Applied(SetAt(data, old[:-1], renamed))
    else:
        # old_key and new_key have different parent paths (a move). The
        # documentation does not say what happens, including when the new
        # parent path does not exist. Unconstrained.
        isinstance(outcome, dict)
+         # Choice: treat it as a move. Remove the old key, then set the new key
+         # if its parent object exists after the removal. Otherwise skip.
+         removed = SetAt(data, old[:-1], {k: v for k, v in GetAt(data, old[:-1]).items() if k != old[-1]})
+         if HasPath(removed, new[:-1]) and isinstance(GetAt(removed, new[:-1]), dict):
+             outcome == Applied(SetAt(removed, new, GetAt(data, old)))
+         else:
+             outcome == Skipped(data)


# ---------------------------------------------------------------------------
# merge_data (checkpoint 1)
# ---------------------------------------------------------------------------

module MergeGlobMatches(rule, path) -> m:
    if "glob" in rule:
        # "glob is a Unix shell-style glob relative to the target directory."
        # This uses the library GlobMatches semantics, where "*" stays within
        # one component and "**" spans components. Example 2 requires "**/*"
        # to match the top-level "config.yaml".
        m == GlobMatches(rule["glob"], path)
    else:
        # Checkpoint 2, Example 4 has a merge_data rule with no "glob". The
        # documentation does not say which files such a rule targets. The
        # example only shows it applied to the top-level "config.json".
        path != "config.json" or m == True
+         # Choice: a merge_data rule without a glob applies to every file.
+         m == True


module DeepMerge(base, extra) -> merged:
    # "nested objects are merged recursively rather than replaced wholesale.
    # If a key exists in both the config and the merge data, the merge data
    # value takes precedence."
    if isinstance(base, dict) and isinstance(extra, dict):
        merged == {
            **base,
            **{k: (DeepMerge(base[k], v) if k in base else v)
               for k, v in extra.items()},
        }
    else:
        # A non-object on either side: the merge data value wins (lists are
        # replaced, not concatenated).
        merged == extra
    # The order of newly added keys is not pinned. Example 2 shows new keys
    # after existing ones, but checkpoint 2 Example 4 shows "environment" and
    # "timeout" placed before "services".


module MergeData(rule, path, data) -> outcome:
    if not MergeGlobMatches(rule, path):
        # "merge_data rules must only run against files whose relative path
        # matches their glob"
        outcome == Skipped(data)
    elif isinstance(data, dict) and isinstance(rule["data"], dict):
        # For INI files the merge may insert non-string or nested values.
        # Serialising them is the wrapper's job.
        outcome == Applied(DeepMerge(data, rule["data"]))
    else:
        # The top-level config content or the merge data is not an object
        # (for example a YAML file whose root is a list). Unspecified.
        isinstance(outcome, dict)
+         # Choice: a non-object root cannot be merged into, so the rule is skipped.
+         outcome == Skipped(data)


# ---------------------------------------------------------------------------
# Templates: "${variable}" substitution (checkpoint 2)
# ---------------------------------------------------------------------------

module Substitute(t, vars) -> s:
    # Requires every value in vars to be a string. Each "${name}" whose name
    # is in vars is replaced by its value. Inserted values are not scanned
    # again. Text without "${" is copied unchanged, so a bare "$name" is left
    # as literal text. The documentation only defines the "${...}" form.
    i = t.find("${")
    if i == -1:
        s == t
    else:
        j = t.find("}", i + 2)
        if j == -1:
            # "${" with no closing brace: unspecified.
            isinstance(s, str)
+             # Choice: an unclosed "${" is kept as literal text.
+             s == t
        else:
            name = t[i + 2:j]
            if name in vars:
                s == t[:i] + vars[name] + Substitute(t[j + 1:], vars)
            else:
                # Reference to a variable that was not captured or declared:
                # unspecified.
                isinstance(s, str)
+                 # Choice: an unknown "${name}" is kept as literal text.
+                 s == t[:j + 1] + Substitute(t[j + 1:], vars)


# ---------------------------------------------------------------------------
# pattern_replace (checkpoint 2)
# ---------------------------------------------------------------------------

constraint ComponentMatches(c, k):
    # "$variable" captures one path component, "*" matches any one component
    # without capturing, and literal text must match exactly. Whether a
    # literal like "0" matches list index 0 is not stated, so this predicate
    # allows it. Only the definite matches (AnchoredMatches) are required.
    c == "*" or c.startswith("$") or c == str(k)


module Bind(vars, c, k) -> v2:
    if c.startswith("$"):
        v2 == {**vars, c[1:]: k}
    else:
        v2 == vars
    # The same variable used twice in one pattern is not addressed. Here the
    # later capture wins.


module AnchoredMatches(pattern, node, prefix, vars) -> ms:
    # The matches the documentation definitely requires. The pattern is
    # matched from the root with exactly one component per pattern segment:
    # "services.$name.host" matches "services.api.host" but not
    # "services.api.port" or "services.api.config.host".
    # "Pattern variables and wildcards also match array indices, treating each
    # index as a path component": a captured index is its decimal string.
    if len(pattern) == 0:
        ms == [{"path": prefix, "vars": vars}]
    else:
        c = pattern[0]
        rest = pattern[1:]
        if isinstance(node, dict):
            ms == [
                m
                for k in node.keys()
                if c == "*" or c.startswith("$") or c == k
                for m in AnchoredMatches(rest, node[k], prefix + [k], Bind(vars, c, k))
            ]
        elif isinstance(node, list) and (c == "*" or c.startswith("$")):
            ms == [
                m
                for i in range(len(node))
                for m in AnchoredMatches(rest, node[i], prefix + [i], Bind(vars, c, str(i)))
            ]
        else:
            ms == []


module PatternMatches(pattern, data) -> matches:
    # Every root-anchored match is included. "Pattern matching works at any
    # depth in the config structure" might also mean that a pattern can match
    # starting below the root, and literal segments might match list indices.
    # Both are left open. Every match must still be an existing path whose
    # last len(pattern) components match the pattern.
    all(m in matches for m in AnchoredMatches(pattern, data, [], {}))
    all(HasPath(data, m["path"]) for m in matches)
    all(
        len(m["path"]) >= len(pattern)
        and all(ComponentMatches(c, k)
                for c, k in zip(pattern, m["path"][len(m["path"]) - len(pattern):]))
        and m["vars"] == {c[1:]: str(k)
                          for c, k in zip(pattern, m["path"][len(m["path"]) - len(pattern):])
                          if c.startswith("$")}
        for m in matches
    )
    len(set(tuple(m["path"]) for m in matches)) == len(matches)
+     # Choice: only root-anchored matches. Literal segments do not match list indices.
+     matches == AnchoredMatches(pattern, data, [], {})


module PatternValue(value, vars) -> v:
    if isinstance(value, str):
        # "The value can use ${variable} to reference captured variables."
        v == Substitute(value, vars)
    elif not isinstance(value, list) and not isinstance(value, dict):
        # Non-string scalars are used as-is (Example 4: "value": 9000).
        v == value
    else:
        # A list or object value, possibly containing templates inside:
        # unspecified.
        v == v
+         # Choice: list and object values are used as-is, with no substitution inside.
+         v == value


module PatternReplace(rule, data) -> outcome:
    pattern = rule["key_pattern"].split(".")
    matches = PatternMatches(pattern, data)
    if len(matches) == 0:
        outcome == Skipped(data)
    else:
        # "If multiple keys match, the rule applies to all of them." Each
        # matched value is replaced with the value instantiated with that
        # match's captures.
        outcome == Applied(Fold(
            lambda d, m: SetAt(d, m["path"], PatternValue(rule["value"], m["vars"])),
            data,
            matches,
        ))


# ---------------------------------------------------------------------------
# template_string (checkpoint 2)
# ---------------------------------------------------------------------------

module TemplateString(rule, data) -> outcome:
    parts = SplitKey(rule["key"])
    var_paths = rule["variables"]
    if not HasPath(data, parts):
        # "Skips if the target key doesn't exist"
        outcome == Skipped(data)
    elif not isinstance(GetAt(data, parts), str):
        # "... or the target value is not a string"
        outcome == Skipped(data)
    elif not all(HasPath(data, SplitKey(p)) for p in var_paths.values()):
        # "... any variable key is missing"
        outcome == Skipped(data)
    else:
        # Variable values are read from the data as it is before this rule.
        values = {name: GetAt(data, SplitKey(p)) for name, p in var_paths.items()}
        if all(isinstance(v, str)
               or (isinstance(v, int) and not isinstance(v, bool))
               for v in values.values()):
            # Strings are inserted as they are. Integers are inserted in
            # decimal form.
            outcome == Applied(SetAt(
                data, parts,
                Substitute(rule["template"], {n: str(v) for n, v in values.items()}),
            ))
        else:
            # A variable resolves to a float, boolean, null, list or object.
            # How it becomes text is unspecified. The rule still applies: only
            # the target key changes, and it gets some string value.
            outcome["applied"] == True
            HasPath(outcome["data"], parts)
            isinstance(GetAt(outcome["data"], parts), str)
            outcome["data"] == SetAt(data, parts, GetAt(outcome["data"], parts))
+             # Choice: other values are converted with Python's str().
+             outcome == Applied(SetAt(
+                 data, parts,
+                 Substitute(rule["template"], {n: str(v) for n, v in values.items()}),
+             ))


# ---------------------------------------------------------------------------
# conditional_replace (checkpoint 2)
# ---------------------------------------------------------------------------

module Kind(x) -> k:
    k == ("bool" if isinstance(x, bool)
          else "int" if isinstance(x, int)
          else "float" if isinstance(x, float)
          else "str" if isinstance(x, str)
          else "list" if isinstance(x, list)
          else "dict" if isinstance(x, dict)
          else "none")


module ValuesEqual(a, b) -> eq:
    # "Value must equal exactly."
    if a != b:
        eq == False
    elif Kind(a) == Kind(b):
        eq == True
    else:
        # The values compare equal only across types (for example 1 and 1.0,
        # or 1 and true). Whether "exactly" excludes these is unclear.
        isinstance(eq, bool)
+         # Choice: "exactly" also requires the same kind of value, so these are not equal.
+         eq == False


module RegexCondition(pattern, current) -> h:
    # "Value must match regex pattern (converted to string first)"
    if isinstance(current, str) or (isinstance(current, int) and not isinstance(current, bool)):
        text = str(current)
        if not RegexMatches(pattern, text):
            # No match anywhere: the condition fails under every reading.
            h == False
        elif RegexMatches("\\A(?:" + pattern + ")\\Z", text):
            # The whole text matches: the condition holds under every reading.
            h == True
        else:
            # The pattern matches part of the text but not all of it. The
            # documentation does not say whether this means search, match or
            # full match.
            isinstance(h, bool)
+             # Choice: search semantics, so a partial match counts.
+             h == True
    else:
        # How floats, booleans, null, lists and objects are "converted to
        # string" is unspecified.
        isinstance(h, bool)
+         # Choice: convert with Python's str(), then search.
+         h == RegexMatches(pattern, str(current))


module ConditionHolds(kind, expected, current) -> h:
    if kind == "current_value_equals":
        h == ValuesEqual(current, expected)
    elif kind == "current_value_not_equals":
        # "Value must not equal"
        h == (not ValuesEqual(current, expected))
    else:
        h == RegexCondition(expected, current)


module ConditionalReplace(rule, data) -> outcome:
    parts = SplitKey(rule["key"])
    if not HasPath(data, parts):
        # "Skips if the key doesn't exist"
        outcome == Skipped(data)
    else:
        current = GetAt(data, parts)
        cond = rule["condition"]
        results = [
            ConditionHolds(kind, cond[kind], current)
            for kind in ["current_value_equals", "current_value_not_equals", "current_value_matches"]
            if kind in cond
        ]
        if all(r == True for r in results):
            outcome == Applied(SetAt(data, parts, rule["value"]))
        elif all(r == False for r in results):
            # "... or condition fails"
            outcome == Skipped(data)
        else:
            # Several condition types where some hold and some fail: whether
            # they combine with AND, OR or something else is unspecified.
            isinstance(outcome, dict)
+             # Choice: condition types combine with AND, so a mixed result skips the rule.
+             outcome == Skipped(data)


# ---------------------------------------------------------------------------
# Rule validation (checkpoint 2)
# ---------------------------------------------------------------------------

module ConditionValid(rule) -> ok:
    # "conditional_replace must have a condition block with at least one
    # condition type"; "current_value_matches conditions must contain valid
    # regex patterns"
    ok == (
        "condition" in rule
        and isinstance(rule["condition"], dict)
        and any(k in rule["condition"]
                for k in ["current_value_equals", "current_value_not_equals", "current_value_matches"])
        and (("current_value_matches" not in rule["condition"])
             or (isinstance(rule["condition"]["current_value_matches"], str)
                 and RegexValid(rule["condition"]["current_value_matches"])))
    )


module RuleValid(rule) -> ok:
    t = rule.get("type")
    if t == "pattern_replace":
        # "pattern_replace must have a key_pattern field"
        if "key_pattern" not in rule:
            ok == False
        elif isinstance(rule["key_pattern"], str) and "value" in rule:
            ok == True
        else:
            # key_pattern is not a string, or value is missing: not addressed.
            isinstance(ok, bool)
+             # Choice: such a rule is invalid.
+             ok == False
    elif t == "template_string":
        # "template_string must have a template field containing a string, and
        # a variables field where all values are string key paths"
        listed_ok = (
            "template" in rule and isinstance(rule["template"], str)
            and "variables" in rule and isinstance(rule["variables"], dict)
            and all(isinstance(v, str) for v in rule["variables"].values())
        )
        if not listed_ok:
            ok == False
        elif "key" in rule and isinstance(rule["key"], str):
            ok == True
        else:
            # Missing or non-string "key": not addressed.
            isinstance(ok, bool)
+             # Choice: such a rule is invalid.
+             ok == False
    elif t == "conditional_replace":
        if not ConditionValid(rule):
            ok == False
        elif "key" in rule and isinstance(rule["key"], str) and "value" in rule:
            ok == True
        else:
            # Missing key or value: not addressed.
            isinstance(ok, bool)
+             # Choice: such a rule is invalid.
+             ok == False
    elif t == "replace_value" and isinstance(rule.get("key"), str) and "value" in rule:
        # Checkpoint 1 types have no validation requirements. Well-formed ones
        # are valid.
        ok == True
    elif (t == "rename_key" and isinstance(rule.get("old_key"), str)
          and isinstance(rule.get("new_key"), str)):
        ok == True
    elif (t == "merge_data" and isinstance(rule.get("data"), dict)
          and ("glob" not in rule or isinstance(rule["glob"], str))):
        ok == True
    else:
        # Malformed checkpoint 1 rules and unknown types: unspecified ("Rules
        # file is always valid JSON with correct schema").
        isinstance(ok, bool)
+         # Choice: malformed rules and unknown or missing types are invalid, so
+         # Migrate never sees them.
+         ok == False


module ValidateRules(rules) -> errors:
    isinstance(errors, list)
    all(isinstance(e, str) for e in errors)
    bad = [n for n in sorted(rules.keys()) if not RuleValid(rules[n])]
    # "If validation fails, exit with code 1 and print a descriptive error"
    (len(errors) == 0) == (len(bad) == 0)
    # The printed (first) message indicates "which rule failed and why". It
    # names a failing rule. The wording, the reason text, and which failing
    # rule is reported first are unspecified.
    len(errors) == 0 or any(n in errors[0] for n in bad)
+     # Choice: one message per invalid rule, in rule-name order. Each message
+     # names the rule and gives the reason.
+     errors == [f"Invalid rule '{n}': {RuleProblem(rules[n])}" for n in bad]
+ # ---------------------------------------------------------------------------
+ # Reason text for an invalid rule (used only for error messages).
+ # ---------------------------------------------------------------------------
+ module RuleProblem(rule) -> why:
+     rtype = rule.get("type")
+     if rtype == "pattern_replace":
+         why == "pattern_replace requires a string key_pattern field and a value field"
+     elif rtype == "template_string":
+         why == "template_string requires a string template field, a variables field whose values are all string key paths, and a string key field"
+     elif rtype == "conditional_replace":
+         if not ("condition" in rule and isinstance(rule["condition"], dict)):
+             why == "conditional_replace requires a condition block"
+         elif not any(k in rule["condition"] for k in ["current_value_equals", "current_value_not_equals", "current_value_matches"]):
+             why == "conditional_replace condition must contain at least one condition type"
+         elif not ConditionValid(rule):
+             why == "current_value_matches must be a valid regex pattern"
+         else:
+             why == "conditional_replace requires a string key field and a value field"
+     else:
+         why == f"unknown or malformed rule of type {rtype}"
