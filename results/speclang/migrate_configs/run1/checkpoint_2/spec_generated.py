# Runtime library for code generated from spec language v0 (see LANGUAGE.md).
import functools
import re


def GlobMatches(pattern, path):
    """`*` and `?` stay within one path component; `**` matches zero or more whole components."""
    parts = pattern.split("/")
    regex = ""
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        if part == "**":
            regex += ".*" if last else "(?:[^/]+/)*"
        else:
            regex += "".join("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c) for c in part)
            regex += "" if last else "/"
    return re.fullmatch(regex, path) is not None


def RegexValid(pattern):
    try:
        re.compile(pattern)
        return True
    except re.error:
        return False


def RegexMatches(pattern, text):
    return re.search(pattern, text) is not None


def Fold(f, init, xs):
    return functools.reduce(f, xs, init)


def RunsIn(n):
    return True  # recorded in the spec, not checked


def IsConfigFile(f):
    if not (isinstance(f, dict)): return False
    if not (sorted(f.keys()) == ['data', 'format', 'path']): return False
    if not (isinstance(f['path'], str)): return False
    if not (f['format'] in ['json', 'yaml', 'toml', 'ini']): return False
    return True


def Migrate(rules, files):
    assert isinstance(rules, dict), 'Migrate: isinstance(rules, dict)'
    assert isinstance(files, list), 'Migrate: isinstance(files, list)'
    assert all((IsConfigFile(f) for f in files)), 'Migrate: all((IsConfigFile(f) for f in files))'
    order = sorted(rules.keys())
    results = [MigrateFile(rules, order, f) for f in files]
    assert len(results) == len(files), 'Migrate: len(results) == len(files)'
    return results


def MigrateFile(rules, order, f):
    result = Fold(lambda st, n: Step(st, n, rules[n], f['path']), {'data': f['data'], 'rules_applied': []}, order)
    return result


def Step(state, name, rule, path):
    outcome = ApplyRule(rule, path, state['data'])
    if not outcome['applied']:
        new_state = state
    else:
        if outcome['data'] != state['data']:
            new_state = {'data': outcome['data'], 'rules_applied': state['rules_applied'] + [name]}
        else:
            new_state = {'data': outcome['data'], 'rules_applied': state['rules_applied']}
            assert new_state['data'] == outcome['data'], "Step: new_state['data'] == outcome['data']"
            assert new_state['rules_applied'] in [state['rules_applied'], state['rules_applied'] + [name]], "Step: new_state['rules_applied'] in [state['rules_applied'], state['rules_applied'] + [name]]"
    return new_state


def ApplyRule(rule, path, data):
    t = rule['type']
    if t == 'replace_value':
        outcome = ReplaceValue(rule, data)
    else:
        if t == 'rename_key':
            outcome = RenameKey(rule, data)
        else:
            if t == 'merge_data':
                outcome = MergeData(rule, path, data)
            else:
                if t == 'pattern_replace':
                    outcome = PatternReplace(rule, data)
                else:
                    if t == 'template_string':
                        outcome = TemplateString(rule, data)
                    else:
                        if t == 'conditional_replace':
                            outcome = ConditionalReplace(rule, data)
                        else:
                            outcome = Skipped(data)
                            assert isinstance(outcome, dict), 'ApplyRule: isinstance(outcome, dict)'
    return outcome


def Skipped(data):
    outcome = {'applied': False, 'data': data}
    return outcome


def Applied(data):
    outcome = {'applied': True, 'data': data}
    return outcome


def SplitKey(key):
    parts = key.split('.')
    return parts


def HasPath(d, parts):
    if len(parts) == 0:
        ok = True
    else:
        if isinstance(d, dict) and isinstance(parts[0], str) and (parts[0] in d):
            ok = HasPath(d[parts[0]], parts[1:])
        else:
            if isinstance(d, list) and isinstance(parts[0], int) and (not isinstance(parts[0], bool)) and (0 <= parts[0]) and (parts[0] < len(d)):
                ok = HasPath(d[parts[0]], parts[1:])
            else:
                ok = False
    return ok


def GetAt(d, parts):
    if len(parts) == 0:
        v = d
    else:
        v = GetAt(d[parts[0]], parts[1:])
    return v


def SetAt(d, parts, value):
    if len(parts) == 0:
        d2 = value
    else:
        if isinstance(d, list):
            d2 = d[:parts[0]] + [SetAt(d[parts[0]], parts[1:], value)] + d[parts[0] + 1:]
        else:
            if len(parts) == 1:
                d2 = {**d, parts[0]: value}
            else:
                d2 = {**d, parts[0]: SetAt(d[parts[0]], parts[1:], value)}
    return d2


def ReplaceValue(rule, data):
    parts = SplitKey(rule['key'])
    if HasPath(data, parts):
        outcome = Applied(SetAt(data, parts, rule['value']))
    else:
        outcome = Skipped(data)
    return outcome


def RenameKey(rule, data):
    old = SplitKey(rule['old_key'])
    new = SplitKey(rule['new_key'])
    if not HasPath(data, old):
        outcome = Skipped(data)
    else:
        if old[:-1] == new[:-1]:
            parent = GetAt(data, old[:-1])
            renamed = {**{k: v for k, v in parent.items() if k != old[-1]}, new[-1]: parent[old[-1]]}
            outcome = Applied(SetAt(data, old[:-1], renamed))
        else:
            removed = SetAt(data, old[:-1], {k: v for k, v in GetAt(data, old[:-1]).items() if k != old[-1]})
            if HasPath(removed, new[:-1]) and isinstance(GetAt(removed, new[:-1]), dict):
                outcome = Applied(SetAt(removed, new, GetAt(data, old)))
            else:
                outcome = Skipped(data)
            assert isinstance(outcome, dict), 'RenameKey: isinstance(outcome, dict)'
    return outcome


def MergeGlobMatches(rule, path):
    if 'glob' in rule:
        m = GlobMatches(rule['glob'], path)
    else:
        m = True
        assert path != 'config.json' or m == True, "MergeGlobMatches: path != 'config.json' or m == True"
    return m


def DeepMerge(base, extra):
    if isinstance(base, dict) and isinstance(extra, dict):
        merged = {**base, **{k: DeepMerge(base[k], v) if k in base else v for k, v in extra.items()}}
    else:
        merged = extra
    return merged


def MergeData(rule, path, data):
    if not MergeGlobMatches(rule, path):
        outcome = Skipped(data)
    else:
        if isinstance(data, dict) and isinstance(rule['data'], dict):
            outcome = Applied(DeepMerge(data, rule['data']))
        else:
            outcome = Skipped(data)
            assert isinstance(outcome, dict), 'MergeData: isinstance(outcome, dict)'
    return outcome


def Substitute(t, vars):
    i = t.find('${')
    if i == -1:
        s = t
    else:
        j = t.find('}', i + 2)
        if j == -1:
            s = t
            assert isinstance(s, str), 'Substitute: isinstance(s, str)'
        else:
            name = t[i + 2:j]
            if name in vars:
                s = t[:i] + vars[name] + Substitute(t[j + 1:], vars)
            else:
                s = t[:j + 1] + Substitute(t[j + 1:], vars)
                assert isinstance(s, str), 'Substitute: isinstance(s, str)'
    return s


def ComponentMatches(c, k):
    if not (c == '*' or c.startswith('$') or c == str(k)): return False
    return True


def Bind(vars, c, k):
    if c.startswith('$'):
        v2 = {**vars, c[1:]: k}
    else:
        v2 = vars
    return v2


def AnchoredMatches(pattern, node, prefix, vars):
    if len(pattern) == 0:
        ms = [{'path': prefix, 'vars': vars}]
    else:
        c = pattern[0]
        rest = pattern[1:]
        if isinstance(node, dict):
            ms = [m for k in node.keys() if c == '*' or c.startswith('$') or c == k for m in AnchoredMatches(rest, node[k], prefix + [k], Bind(vars, c, k))]
        else:
            if isinstance(node, list) and (c == '*' or c.startswith('$')):
                ms = [m for i in range(len(node)) for m in AnchoredMatches(rest, node[i], prefix + [i], Bind(vars, c, str(i)))]
            else:
                ms = []
    return ms


def PatternMatches(pattern, data):
    matches = AnchoredMatches(pattern, data, [], {})
    assert all((m in matches for m in AnchoredMatches(pattern, data, [], {}))), 'PatternMatches: all((m in matches for m in AnchoredMatches(pattern, data, [], {})))'
    assert all((HasPath(data, m['path']) for m in matches)), "PatternMatches: all((HasPath(data, m['path']) for m in matches))"
    assert all((len(m['path']) >= len(pattern) and all((ComponentMatches(c, k) for c, k in zip(pattern, m['path'][len(m['path']) - len(pattern):]))) and (m['vars'] == {c[1:]: str(k) for c, k in zip(pattern, m['path'][len(m['path']) - len(pattern):]) if c.startswith('$')}) for m in matches)), "PatternMatches: all((len(m['path']) >= len(pattern) and all((ComponentMatches(c, k) for c, k in zip(pattern, m['path'][len(m['path']) - len(pattern):]))) and (m['vars'] == {c[1:]: str(k) for c, k in zip(pattern, m['path'][len(m['path']) - len(pattern):]) if c.startswith('$')}) for m in matches))"
    assert len(set((tuple(m['path']) for m in matches))) == len(matches), "PatternMatches: len(set((tuple(m['path']) for m in matches))) == len(matches)"
    return matches


def PatternValue(value, vars):
    if isinstance(value, str):
        v = Substitute(value, vars)
    else:
        if not isinstance(value, list) and (not isinstance(value, dict)):
            v = value
        else:
            v = value
            assert v == v, 'PatternValue: v == v'
    return v


def PatternReplace(rule, data):
    pattern = rule['key_pattern'].split('.')
    matches = PatternMatches(pattern, data)
    if len(matches) == 0:
        outcome = Skipped(data)
    else:
        outcome = Applied(Fold(lambda d, m: SetAt(d, m['path'], PatternValue(rule['value'], m['vars'])), data, matches))
    return outcome


def TemplateString(rule, data):
    parts = SplitKey(rule['key'])
    var_paths = rule['variables']
    if not HasPath(data, parts):
        outcome = Skipped(data)
    else:
        if not isinstance(GetAt(data, parts), str):
            outcome = Skipped(data)
        else:
            if not all((HasPath(data, SplitKey(p)) for p in var_paths.values())):
                outcome = Skipped(data)
            else:
                values = {name: GetAt(data, SplitKey(p)) for name, p in var_paths.items()}
                if all((isinstance(v, str) or (isinstance(v, int) and (not isinstance(v, bool))) for v in values.values())):
                    outcome = Applied(SetAt(data, parts, Substitute(rule['template'], {n: str(v) for n, v in values.items()})))
                else:
                    outcome = Applied(SetAt(data, parts, Substitute(rule['template'], {n: str(v) for n, v in values.items()})))
                    assert outcome['applied'] == True, "TemplateString: outcome['applied'] == True"
                    assert HasPath(outcome['data'], parts), "TemplateString: HasPath(outcome['data'], parts)"
                    assert isinstance(GetAt(outcome['data'], parts), str), "TemplateString: isinstance(GetAt(outcome['data'], parts), str)"
                    assert outcome['data'] == SetAt(data, parts, GetAt(outcome['data'], parts)), "TemplateString: outcome['data'] == SetAt(data, parts, GetAt(outcome['data'], parts))"
    return outcome


def Kind(x):
    k = 'bool' if isinstance(x, bool) else 'int' if isinstance(x, int) else 'float' if isinstance(x, float) else 'str' if isinstance(x, str) else 'list' if isinstance(x, list) else 'dict' if isinstance(x, dict) else 'none'
    return k


def ValuesEqual(a, b):
    if a != b:
        eq = False
    else:
        if Kind(a) == Kind(b):
            eq = True
        else:
            eq = False
            assert isinstance(eq, bool), 'ValuesEqual: isinstance(eq, bool)'
    return eq


def RegexCondition(pattern, current):
    if isinstance(current, str) or (isinstance(current, int) and (not isinstance(current, bool))):
        text = str(current)
        if not RegexMatches(pattern, text):
            h = False
        else:
            if RegexMatches('\\A(?:' + pattern + ')\\Z', text):
                h = True
            else:
                h = True
                assert isinstance(h, bool), 'RegexCondition: isinstance(h, bool)'
    else:
        h = RegexMatches(pattern, str(current))
        assert isinstance(h, bool), 'RegexCondition: isinstance(h, bool)'
    return h


def ConditionHolds(kind, expected, current):
    if kind == 'current_value_equals':
        h = ValuesEqual(current, expected)
    else:
        if kind == 'current_value_not_equals':
            h = not ValuesEqual(current, expected)
        else:
            h = RegexCondition(expected, current)
    return h


def ConditionalReplace(rule, data):
    parts = SplitKey(rule['key'])
    if not HasPath(data, parts):
        outcome = Skipped(data)
    else:
        current = GetAt(data, parts)
        cond = rule['condition']
        results = [ConditionHolds(kind, cond[kind], current) for kind in ['current_value_equals', 'current_value_not_equals', 'current_value_matches'] if kind in cond]
        if all((r == True for r in results)):
            outcome = Applied(SetAt(data, parts, rule['value']))
        else:
            if all((r == False for r in results)):
                outcome = Skipped(data)
            else:
                outcome = Skipped(data)
                assert isinstance(outcome, dict), 'ConditionalReplace: isinstance(outcome, dict)'
    return outcome


def ConditionValid(rule):
    ok = 'condition' in rule and isinstance(rule['condition'], dict) and any((k in rule['condition'] for k in ['current_value_equals', 'current_value_not_equals', 'current_value_matches'])) and ('current_value_matches' not in rule['condition'] or (isinstance(rule['condition']['current_value_matches'], str) and RegexValid(rule['condition']['current_value_matches'])))
    return ok


def RuleValid(rule):
    t = rule.get('type')
    if t == 'pattern_replace':
        if 'key_pattern' not in rule:
            ok = False
        else:
            if isinstance(rule['key_pattern'], str) and 'value' in rule:
                ok = True
            else:
                ok = False
                assert isinstance(ok, bool), 'RuleValid: isinstance(ok, bool)'
    else:
        if t == 'template_string':
            listed_ok = 'template' in rule and isinstance(rule['template'], str) and ('variables' in rule) and isinstance(rule['variables'], dict) and all((isinstance(v, str) for v in rule['variables'].values()))
            if not listed_ok:
                ok = False
            else:
                if 'key' in rule and isinstance(rule['key'], str):
                    ok = True
                else:
                    ok = False
                    assert isinstance(ok, bool), 'RuleValid: isinstance(ok, bool)'
        else:
            if t == 'conditional_replace':
                if not ConditionValid(rule):
                    ok = False
                else:
                    if 'key' in rule and isinstance(rule['key'], str) and ('value' in rule):
                        ok = True
                    else:
                        ok = False
                        assert isinstance(ok, bool), 'RuleValid: isinstance(ok, bool)'
            else:
                if t == 'replace_value' and isinstance(rule.get('key'), str) and ('value' in rule):
                    ok = True
                else:
                    if t == 'rename_key' and isinstance(rule.get('old_key'), str) and isinstance(rule.get('new_key'), str):
                        ok = True
                    else:
                        if t == 'merge_data' and isinstance(rule.get('data'), dict) and ('glob' not in rule or isinstance(rule['glob'], str)):
                            ok = True
                        else:
                            ok = False
                            assert isinstance(ok, bool), 'RuleValid: isinstance(ok, bool)'
    return ok


def ValidateRules(rules):
    bad = [n for n in sorted(rules.keys()) if not RuleValid(rules[n])]
    errors = [f"Invalid rule '{n}': {RuleProblem(rules[n])}" for n in bad]
    assert isinstance(errors, list), 'ValidateRules: isinstance(errors, list)'
    assert all((isinstance(e, str) for e in errors)), 'ValidateRules: all((isinstance(e, str) for e in errors))'
    assert (len(errors) == 0) == (len(bad) == 0), 'ValidateRules: (len(errors) == 0) == (len(bad) == 0)'
    assert len(errors) == 0 or any((n in errors[0] for n in bad)), 'ValidateRules: len(errors) == 0 or any((n in errors[0] for n in bad))'
    return errors


def RuleProblem(rule):
    rtype = rule.get('type')
    if rtype == 'pattern_replace':
        why = 'pattern_replace requires a string key_pattern field and a value field'
    else:
        if rtype == 'template_string':
            why = 'template_string requires a string template field, a variables field whose values are all string key paths, and a string key field'
        else:
            if rtype == 'conditional_replace':
                if not ('condition' in rule and isinstance(rule['condition'], dict)):
                    why = 'conditional_replace requires a condition block'
                else:
                    if not any((k in rule['condition'] for k in ['current_value_equals', 'current_value_not_equals', 'current_value_matches'])):
                        why = 'conditional_replace condition must contain at least one condition type'
                    else:
                        if not ConditionValid(rule):
                            why = 'current_value_matches must be a valid regex pattern'
                        else:
                            why = 'conditional_replace requires a string key field and a value field'
            else:
                why = f'unknown or malformed rule of type {rtype}'
    return why
