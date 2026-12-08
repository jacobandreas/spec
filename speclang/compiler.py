"""Spec language v0: parser, enrichment check, and lowering to Python.

See LANGUAGE.md for the language. Everything here is deterministic; no LLM.

    python compiler.py enriched.spec out.py              # lower a spec
    python compiler.py enriched.spec out.py base.spec    # also check enrichment
"""
import ast
import re
import sys
from pathlib import Path

BUILTINS = set(
    "len sorted zip range enumerate all any min max sum abs reversed "
    "str int float bool list dict tuple set isinstance True False None".split()
)
PRELUDE = {"GlobMatches", "RegexValid", "RegexMatches", "Fold", "RunsIn"}
METHODS = set(
    "split join startswith endswith strip lstrip rstrip lower upper replace find "
    "count isdigit keys values items get index".split()
)
EXPR_NODES = (
    ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.BinOp, ast.Add,
    ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Compare, ast.Eq, ast.NotEq,
    ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.IfExp,
    ast.Call, ast.keyword, ast.Name, ast.Load, ast.Store, ast.Constant, ast.List,
    ast.Tuple, ast.Dict, ast.Set, ast.Starred, ast.Subscript, ast.Slice, ast.ListComp,
    ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.comprehension, ast.Lambda,
    ast.arguments, ast.arg, ast.Attribute, ast.JoinedStr, ast.FormattedValue,
)


class SpecError(Exception):
    pass


# ---------------------------------------------------------------- parsing ---

def strip_plus(text):
    """Enriched text -> (plain text with the same line numbers, set of added line numbers)."""
    lines, added = [], set()
    for i, line in enumerate(text.splitlines(), start=1):
        if line.startswith("+"):
            added.add(i)
            line = line[2:]
        lines.append(line)
    return "\n".join(lines) + "\n", added


def parse(text):
    """Plain spec text -> list of (kind, FunctionDef), kind in {'module', 'constraint'}.

    `module F(x) -> y:` and `constraint P(x):` are rewritten to Python `def`
    headers so that Python's own parser does the rest.
    """
    kinds = {}
    lines = []
    for line in text.splitlines():
        m = re.match(r"(module|constraint)\s+(\w+)", line)
        if m:
            kinds[m.group(2)] = m.group(1)
            line = "def" + line[len(m.group(1)):]
        lines.append(line)
    try:
        tree = ast.parse("\n".join(lines))
    except SyntaxError as e:
        raise SpecError(f"line {e.lineno}: syntax error: {e.msg}")
    defs = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or node.name not in kinds:
            raise SpecError(f"line {node.lineno}: only `module` and `constraint` definitions are allowed at top level")
        kind = kinds[node.name]
        if kind == "module" and not isinstance(node.returns, ast.Name):
            raise SpecError(f"line {node.lineno}: module {node.name} needs `-> output_name`")
        if kind == "constraint" and node.returns is not None:
            raise SpecError(f"line {node.lineno}: constraint {node.name} cannot have an output")
        defs.append((kind, node))
    return defs


def names_in(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def check_definition(kind, fn, arity):
    """Check that a definition only uses the allowed statements, expressions and names."""
    params = [a.arg for a in fn.args.args]
    out = fn.returns.id if kind == "module" else None
    # Every let in the definition. A module may use a let before its line (the compiler reorders).
    all_lets = {n.targets[0].id for n in ast.walk(fn) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
    lets = set()

    def check_block(stmts):
        for s in stmts:
            where = f"{fn.name}, line {s.lineno}"
            if isinstance(s, ast.Assign):
                target = s.targets[0]
                if len(s.targets) != 1 or not isinstance(target, ast.Name):
                    raise SpecError(f"{where}: a let must be `name = expression`")
                if target.id in lets or target.id in params or target.id == out:
                    raise SpecError(f"{where}: `{target.id}` is already bound")
                lets.add(target.id)
                check_expr(s.value, where)
            elif isinstance(s, ast.Expr):
                check_expr(s.value, where)
            elif isinstance(s, ast.If):
                check_expr(s.test, where)
                if out in names_in(s.test):
                    raise SpecError(f"{where}: an `if` condition cannot mention the output `{out}`")
                check_block(s.body)
                check_block(s.orelse)
            else:
                raise SpecError(f"{where}: only constraints, lets and if/elif/else are allowed")

    def check_expr(expr, where):
        bound = set()  # names bound by comprehensions and lambdas inside this expression
        for n in ast.walk(expr):
            if not isinstance(n, EXPR_NODES):
                raise SpecError(f"{where}: `{type(n).__name__}` is not allowed in expressions")
            if isinstance(n, ast.comprehension):
                bound |= names_in(n.target)
            if isinstance(n, ast.Lambda):
                bound |= {a.arg for a in n.args.args}
        method_nodes = set()
        for n in ast.walk(expr):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in arity:
                if len(n.args) != arity[n.func.id] or n.keywords or any(isinstance(a, ast.Starred) for a in n.args):
                    raise SpecError(f"{where}: `{n.func.id}` takes exactly {arity[n.func.id]} positional arguments")
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                if n.func.attr not in METHODS:
                    raise SpecError(f"{where}: method `.{n.func.attr}` is not allowed")
                method_nodes.add(n.func)
        for n in ast.walk(expr):
            if isinstance(n, ast.Attribute) and n not in method_nodes:
                raise SpecError(f"{where}: attribute access `.{n.attr}` is not allowed")
        known = set(params) | all_lets | bound | set(arity) | BUILTINS | PRELUDE | ({out} if out else set())
        for name in sorted(names_in(expr) - known):
            raise SpecError(f"{where}: unknown name `{name}`")

    check_block(fn.body)


# ------------------------------------------------------- enrichment check ---

def check_enrichment(base_text, enriched_text):
    """Check that the enriched spec only adds constraints to the base spec (rules in LANGUAGE.md)."""
    def content(lines):
        return [l.rstrip() for l in lines if l.strip()]

    kept = content(l for l in enriched_text.splitlines() if not l.startswith("+"))
    base = content(base_text.splitlines())
    for i in range(max(len(kept), len(base))):
        a = kept[i] if i < len(kept) else "<end of file>"
        b = base[i] if i < len(base) else "<end of file>"
        if a != b:
            raise SpecError(f"removing `+` lines does not give back the base spec: expected `{b}` but found `{a}`")

    plain, added = strip_plus(enriched_text)
    lines = plain.splitlines()

    for kind, fn in parse(plain):
        if fn.lineno in added:
            continue  # a whole new definition; its lines are all added because the base text matched
        out = fn.returns.id if kind == "module" else None

        def check_block(stmts, inside_added_if):
            for s in stmts:
                is_added = s.lineno in added
                where = f"{fn.name}, line {s.lineno}"
                if is_added and kind == "constraint":
                    raise SpecError(f"{where}: cannot add lines to base constraint {fn.name}")
                if isinstance(s, ast.If):
                    check_block(s.body, inside_added_if or is_added)
                    check_block(s.orelse, inside_added_if or is_added)
                elif (is_added or inside_added_if) and isinstance(s, ast.Expr) and out not in names_in(s):
                    raise SpecError(f"{where}: a constraint added to base module {fn.name} must mention its output `{out}`")
                if not isinstance(s, ast.If) and len({l in added for l in range(s.lineno, s.end_lineno + 1)}) > 1:
                    raise SpecError(f"{where}: a statement mixes base and added lines")

        check_block(fn.body, False)

    # An added elif/else must not be followed by a base elif/else of the same chain.
    for i in sorted(added):
        line = lines[i - 1]
        if not re.match(r"\s*(elif\b|else:)", line):
            continue
        indent = len(line) - len(line.lstrip())
        for j in range(i + 1, len(lines) + 1):
            later = lines[j - 1]
            if not later.strip():
                continue
            later_indent = len(later) - len(later.lstrip())
            if later_indent < indent:
                break
            if later_indent == indent:
                if not re.match(r"\s*(elif\b|else:)", later):
                    break
                if j not in added:
                    raise SpecError(f"line {i}: an added elif/else cannot come before a base elif/else")


# ---------------------------------------------------------------- lowering ---

def check(text):
    """Parse plain spec text and check every definition is well formed. Returns the definitions."""
    defs = parse(text)
    arity = {fn.name: len(fn.args.args) for _, fn in defs}
    if len(arity) != len(defs):
        raise SpecError("two definitions share a name")
    for kind, fn in defs:
        check_definition(kind, fn, arity)
    return defs


def lower(text):
    """Plain spec text -> Python source. Raises SpecError if a module is not compilable."""
    chunks = [(Path(__file__).parent / "prelude.py").read_text()]
    for kind, fn in check(text):
        params = ", ".join(a.arg for a in fn.args.args)
        body = lower_constraint(fn) if kind == "constraint" else lower_module(fn)
        chunks.append(f"def {fn.name}({params}):\n" + "\n".join(body) + "\n")
    return "\n\n".join(chunks)


def lower_constraint(fn):
    """A constraint becomes a function returning True iff every statement holds."""
    def block(stmts, depth):
        pad = "    " * depth
        lines = []
        for s in stmts:
            if isinstance(s, ast.Assign):
                lines.append(pad + ast.unparse(s))
            elif isinstance(s, ast.Expr):
                lines.append(pad + f"if not ({ast.unparse(s.value)}): return False")
            else:
                lines.append(pad + f"if {ast.unparse(s.test)}:")
                lines += block(s.body, depth + 1)
                if s.orelse:
                    lines.append(pad + "else:")
                    lines += block(s.orelse, depth + 1)
        return lines or [pad + "pass"]

    return block(fn.body, 1) + ["    return True"]


def lower_module(fn):
    """A module becomes: checks on the inputs, the defining constraint, checks on the output."""
    out = fn.returns.id

    # Names that depend on the output: the output itself plus lets computed from it.
    tainted = {out}
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and names_in(n.value) & tainted:
            tainted.add(n.targets[0].id)

    def uses_output(s):
        return bool(names_in(s) & tainted)

    def definition(s):
        """If `s` is `out == expr` (or `expr == out`) with expr free of the output, return expr."""
        if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Compare)):
            return None
        c = s.value
        if len(c.ops) != 1 or not isinstance(c.ops[0], ast.Eq):
            return None
        for target, expr in [(c.left, c.comparators[0]), (c.comparators[0], c.left)]:
            if isinstance(target, ast.Name) and target.id == out and not names_in(expr) & tainted:
                return expr
        return None

    def defines(s):
        """Does statement `s` define the output on every path through it?"""
        if definition(s) is not None:
            return True
        return isinstance(s, ast.If) and bool(s.orelse) and any(map(defines, s.body)) and any(map(defines, s.orelse))

    def check(s, depth):
        """Lower a statement that is only a runtime check (or a let)."""
        pad = "    " * depth
        if isinstance(s, ast.Assign):
            return [pad + ast.unparse(s)]
        if isinstance(s, ast.Expr):
            src = ast.unparse(s.value)
            return [pad + f"assert {src}, {(fn.name + ': ' + src)!r}"]
        lines = [pad + f"if {ast.unparse(s.test)}:"]
        lines += [l for t in s.body for l in check(t, depth + 1)]
        if s.orelse:
            lines.append(pad + "else:")
            lines += [l for t in s.orelse for l in check(t, depth + 1)]
        return lines

    def block(stmts, depth, must_define):
        """Lower a block: statements free of the output, then the definition, then the rest."""
        pad = "    " * depth
        before = [s for s in stmts if not uses_output(s)]
        after = [s for s in stmts if uses_output(s)]
        definer = next((s for s in after if defines(s)), None)
        if must_define and definer is None:
            raise SpecError(
                f"module {fn.name} (line {fn.lineno}): the output `{out}` is not defined on every path; "
                f"each path needs a constraint of the form `{out} == <expression without {out}>`"
            )
        lines = [l for s in before for l in check(s, depth)]
        if definer is not None and (expr := definition(definer)) is not None:
            lines.append(pad + f"{out} = {ast.unparse(expr)}")
        elif definer is not None:
            lines.append(pad + f"if {ast.unparse(definer.test)}:")
            lines += block(definer.body, depth + 1, True)
            lines.append(pad + "else:")
            lines += block(definer.orelse, depth + 1, True)
        lines += [l for s in after if s is not definer for l in check(s, depth)]
        return lines or [pad + "pass"]

    return block(fn.body, 1, True) + [f"    return {out}"]


if __name__ == "__main__":
    enriched = Path(sys.argv[1]).read_text()
    if len(sys.argv) > 3:
        check_enrichment(Path(sys.argv[3]).read_text(), enriched)
    Path(sys.argv[2]).write_text(lower(strip_plus(enriched)[0]))
