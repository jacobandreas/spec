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


def IsRule(rule):
    if not (isinstance(rule, dict)): return False
    if not ('type' in rule): return False
    if not (isinstance(rule['type'], str)): return False
    return True


def IsReplaceValueRule(rule):
    if not (isinstance(rule, dict)): return False
    if not (rule['type'] == 'replace_value'): return False
    if not (isinstance(rule['key'], str)): return False
    if not ('value' in rule): return False
    return True


def IsRenameKeyRule(rule):
    if not (isinstance(rule, dict)): return False
    if not (rule['type'] == 'rename_key'): return False
    if not (isinstance(rule['old_key'], str)): return False
    if not (isinstance(rule['new_key'], str)): return False
    return True


def IsMergeDataRule(rule):
    if not (isinstance(rule, dict)): return False
    if not (rule['type'] == 'merge_data'): return False
    if not (isinstance(rule['glob'], str)): return False
    if not (isinstance(rule['data'], dict)): return False
    return True


def IsConfigFile(f):
    if not (isinstance(f, dict)): return False
    if not (sorted(f.keys()) == ['data', 'format', 'path']): return False
    if not (isinstance(f['path'], str)): return False
    if not (f['format'] in ['json', 'yaml', 'toml', 'ini']): return False
    return True


def IsFileResult(r):
    if not (isinstance(r, dict)): return False
    if not (sorted(r.keys()) == ['data', 'rules_applied']): return False
    if not (isinstance(r['rules_applied'], list)): return False
    if not (all((isinstance(n, str) for n in r['rules_applied']))): return False
    return True


def IsRuleOutcome(o):
    if not (isinstance(o, dict)): return False
    if not (sorted(o.keys()) == ['applied', 'data']): return False
    if not (isinstance(o['applied'], bool)): return False
    return True


def Migrate(rules, files):
    assert isinstance(rules, dict), 'Migrate: isinstance(rules, dict)'
    assert all((isinstance(name, str) for name in rules.keys())), 'Migrate: all((isinstance(name, str) for name in rules.keys()))'
    assert all((IsRule(r) for r in rules.values())), 'Migrate: all((IsRule(r) for r in rules.values()))'
    assert isinstance(files, list), 'Migrate: isinstance(files, list)'
    assert all((IsConfigFile(f) for f in files)), 'Migrate: all((IsConfigFile(f) for f in files))'
    results = [MigrateFile(rules, f) for f in files]
    assert len(results) == len(files), 'Migrate: len(results) == len(files)'
    assert all((IsFileResult(r) for r in results)), 'Migrate: all((IsFileResult(r) for r in results))'
    return results


def MigrateFile(rules, f):
    order = sorted(rules.keys())
    result = Fold(lambda step, name: ApplyRule(name, rules[name], f['path'], step), {'data': f['data'], 'rules_applied': []}, order)
    return result


def ApplyRule(name, rule, path, step):
    assert isinstance(step, dict), 'ApplyRule: isinstance(step, dict)'
    if rule['type'] == 'replace_value':
        outcome1 = ReplaceValue(rule, step['data'])
        next = {'data': outcome1['data'], 'rules_applied': step['rules_applied'] + ([name] if outcome1['applied'] else [])}
    else:
        if rule['type'] == 'rename_key':
            outcome2 = RenameKey(rule, step['data'])
            next = {'data': outcome2['data'], 'rules_applied': step['rules_applied'] + ([name] if outcome2['applied'] else [])}
        else:
            if rule['type'] == 'merge_data':
                outcome3 = MergeData(rule, path, step['data'])
                next = {'data': outcome3['data'], 'rules_applied': step['rules_applied'] + ([name] if outcome3['applied'] else [])}
            else:
                next = step
                assert isinstance(next, dict), 'ApplyRule: isinstance(next, dict)'
    assert sorted(next.keys()) == ['data', 'rules_applied'], "ApplyRule: sorted(next.keys()) == ['data', 'rules_applied']"
    return next


def SplitPath(key):
    assert isinstance(key, str), 'SplitPath: isinstance(key, str)'
    parts = key.split('.')
    return parts


def PathExists(data, parts):
    if not (len(parts) >= 1): return False
    if not (isinstance(data, dict)): return False
    if not (parts[0] in data): return False
    if not (len(parts) == 1 or PathExists(data[parts[0]], parts[1:])): return False
    return True


def GetAt(data, parts):
    assert PathExists(data, parts), 'GetAt: PathExists(data, parts)'
    if len(parts) == 1:
        value = data[parts[0]]
    else:
        value = GetAt(data[parts[0]], parts[1:])
    return value


def SetAt(data, parts, value):
    assert PathExists(data, parts), 'SetAt: PathExists(data, parts)'
    if len(parts) == 1:
        updated = {**data, parts[0]: value}
    else:
        updated = {**data, parts[0]: SetAt(data[parts[0]], parts[1:], value)}
    assert list(updated.keys()) == list(data.keys()), 'SetAt: list(updated.keys()) == list(data.keys())'
    return updated


def RenameAt(data, parts, new_name):
    assert PathExists(data, parts), 'RenameAt: PathExists(data, parts)'
    if len(parts) == 1:
        updated = {new_name if k == parts[0] else k: v for k, v in data.items()}
        assert list(updated.keys()) == [new_name if k == parts[0] else k for k in data.keys()], 'RenameAt: list(updated.keys()) == [new_name if k == parts[0] else k for k in data.keys()]'
    else:
        updated = {**data, parts[0]: RenameAt(data[parts[0]], parts[1:], new_name)}
        assert list(updated.keys()) == list(data.keys()), 'RenameAt: list(updated.keys()) == list(data.keys())'
    return updated


def ReplaceValue(rule, data):
    assert IsReplaceValueRule(rule), 'ReplaceValue: IsReplaceValueRule(rule)'
    parts = SplitPath(rule['key'])
    if PathExists(data, parts):
        replaced = SetAt(data, parts, rule['value'])
        if replaced != data:
            outcome = {'data': replaced, 'applied': True}
        else:
            outcome = {'data': data, 'applied': False}
            assert outcome['data'] == data, "ReplaceValue: outcome['data'] == data"
    else:
        outcome = {'data': data, 'applied': False}
    assert IsRuleOutcome(outcome), 'ReplaceValue: IsRuleOutcome(outcome)'
    return outcome


def RenameKey(rule, data):
    assert IsRenameKeyRule(rule), 'RenameKey: IsRenameKeyRule(rule)'
    old = SplitPath(rule['old_key'])
    new = SplitPath(rule['new_key'])
    if not PathExists(data, old):
        outcome = {'data': data, 'applied': False}
    else:
        if old[:-1] == new[:-1]:
            parent = data if len(old) == 1 else GetAt(data, old[:-1])
            if old == new:
                outcome = {'data': data, 'applied': False}
                assert outcome['data'] == data, "RenameKey: outcome['data'] == data"
            else:
                if new[-1] in parent:
                    outcome = {'data': data, 'applied': False}
                    assert isinstance(outcome, dict), 'RenameKey: isinstance(outcome, dict)'
                else:
                    outcome = {'data': RenameAt(data, old, new[-1]), 'applied': True}
        else:
            outcome = {'data': data, 'applied': False}
            assert isinstance(outcome, dict), 'RenameKey: isinstance(outcome, dict)'
    assert IsRuleOutcome(outcome), 'RenameKey: IsRuleOutcome(outcome)'
    return outcome


def DeepMerge(base, over):
    assert isinstance(base, dict), 'DeepMerge: isinstance(base, dict)'
    assert isinstance(over, dict), 'DeepMerge: isinstance(over, dict)'
    merged = {j: DeepMerge(base[j], over[j]) if j in base and j in over and isinstance(base[j], dict) and isinstance(over[j], dict) else over[j] if j in over else base[j] for j in list(base.keys()) + [m for m in over.keys() if m not in base]}
    assert list(merged.keys()) == list(base.keys()) + [k for k in over.keys() if k not in base], 'DeepMerge: list(merged.keys()) == list(base.keys()) + [k for k in over.keys() if k not in base]'
    assert all((merged[k] == base[k] for k in base.keys() if k not in over)), 'DeepMerge: all((merged[k] == base[k] for k in base.keys() if k not in over))'
    assert all((merged[k] == (DeepMerge(base[k], over[k]) if k in base and isinstance(base[k], dict) and isinstance(over[k], dict) else over[k]) for k in over.keys())), 'DeepMerge: all((merged[k] == (DeepMerge(base[k], over[k]) if k in base and isinstance(base[k], dict) and isinstance(over[k], dict) else over[k]) for k in over.keys()))'
    return merged


def MergeData(rule, path, data):
    assert IsMergeDataRule(rule), 'MergeData: IsMergeDataRule(rule)'
    if not GlobMatches(rule['glob'], path):
        outcome = {'data': data, 'applied': False}
    else:
        if not isinstance(data, dict):
            outcome = {'data': data, 'applied': False}
            assert isinstance(outcome, dict), 'MergeData: isinstance(outcome, dict)'
        else:
            merged = DeepMerge(data, rule['data'])
            if merged != data:
                outcome = {'data': merged, 'applied': True}
            else:
                outcome = {'data': data, 'applied': False}
                assert outcome['data'] == data, "MergeData: outcome['data'] == data"
    assert IsRuleOutcome(outcome), 'MergeData: IsRuleOutcome(outcome)'
    return outcome
