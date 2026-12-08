# Spec language v0

A spec is a list of **modules** and **constraints**. A module constrains a pure
function from inputs to one output. A constraint is a named predicate. Bodies
are written in a small subset of Python expression syntax.

```
constraint IsPoint(p):
    isinstance(p, dict)
    sorted(p.keys()) == ["x", "y"]
    all(isinstance(v, int) for v in p.values())

module Shift(points, dx) -> shifted:
    all(IsPoint(p) for p in points)
    isinstance(dx, int)
    len(shifted) == len(points)
    all(IsPoint(p) for p in shifted)
    shifted == [ShiftOne(p, dx) for p in points]

module ShiftOne(p, dx) -> q:
    q == {**p, "x": p["x"] + dx}
```

## Definitions

- `module Name(in1, in2, ...) -> out:` declares a function. Its body is a list
  of statements, all of which must hold (logical AND).
- `constraint Name(arg1, ...):` declares a predicate. It is true when every
  statement in its body is true. Statements are checked top to bottom and
  checking stops at the first false one, so an earlier line may guard a later
  one (check `isinstance(p, dict)` before `p.keys()`).

## Statements

1. **Constraint**: any boolean expression, one per statement. Parenthesised
   expressions may span several lines.
2. **Let**: `name = expression`. Names a value for later lines. A name can be
   bound only once and cannot reuse a parameter name.
3. **Case split**:
   ```
   if cond:
       statements
   elif cond2:
       statements
   else:
       statements
   ```
   Statements in a branch only have to hold when that branch is the one
   selected. Conditions must not mention the module's output.

## Expressions

A pure subset of Python expressions:

- literals, names, `[...]`, `(...)`, `{...}` lists/tuples/dicts/sets, including
  `*xs` and `**d` unpacking; f-strings
- `and or not`, comparisons (`== != < <= > >= in, not in, is None, is not None`)
- `+ - * / // %`, indexing `x[i]`, slicing `x[i:j]`
- `a if cond else b`
- list / dict / set comprehensions and generator expressions
- `lambda` (e.g. as a `key=` argument)
- calls to modules and constraints defined in the spec (recursion is allowed)
- calls to these builtins:
  `len sorted zip range enumerate all any min max sum abs reversed
  str int float bool list dict tuple set isinstance`
  (`isinstance` takes the type names `str int float bool list dict tuple set`)
- these methods: on strings `split join startswith endswith strip lstrip rstrip
  lower upper replace find count isdigit`; on dicts `keys values items get`;
  on lists `index count`
- these library predicates and functions:
  - `GlobMatches(pattern, path)`: `path` and `pattern` are `/`-separated. `*`
    matches within one path component, `?` one character, and `**` any number
    of whole components, including none (`**/*` matches `a.json` and `x/y/a.json`).
  - `RegexValid(pattern)`: `pattern` is a valid regular expression.
  - `RegexMatches(pattern, text)`: `pattern` matches somewhere in `text` (search, not full match).
  - `Fold(F, init, xs)`: `F(...F(F(init, xs[0]), xs[1])..., xs[-1])`, where `F` is a module name or lambda.
  - `RunsIn(n)`: the implementation runs in O(n) time. Recorded but not checked.

Nothing else is allowed: no statements other than the three above, no
assignment to subscripts, no mutation methods, no imports, no I/O.

## What makes a module compilable

The compiler does no search. A module is compilable when, on every path
through its case splits, some constraint has the form

```
out == expression        # expression does not mention out
```

That constraint becomes the implementation. Every other constraint is kept as
a runtime check: constraints that do not mention the output are checked before
the output is computed, the rest after. A module with no such defining
constraint is a valid spec but cannot be compiled.

If a case split defines the output in one branch it must define it in every
branch, and it needs an `else`.

## Enriched specs

An enriched spec is a base spec plus added lines. Every added line starts with
`+` in column 0, followed by a space, followed by the line as it would
normally be written (including its indentation):

```
module Shift(points, dx) -> shifted:
    all(IsPoint(p) for p in points)
    len(shifted) == len(points)
+     shifted == [ShiftOne(p, dx) for p in points]

+ module ShiftOne(p, dx) -> q:
+     q == {**p, "x": p["x"] + dx}
```

Deleting the `+` lines must give back the base spec exactly. So that added
lines can only narrow what an implementation may do, added lines must follow
these rules:

- No added lines inside a `constraint` that exists in the base spec.
- An added line directly inside a base module must be a let, or a constraint
  that mentions the module's output (possibly inside an added `if`).
- An added `elif` or `else` may only extend an added `if`.
- Whole new modules and constraints may be added freely.
