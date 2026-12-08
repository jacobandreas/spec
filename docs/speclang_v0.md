# Spec language v0: implementation notes

This is a first, minimal implementation of the ideas in `SPECLANG.v0.md`, built
only to handle the pure (non-I/O) part of the `migrate_configs` task.

## Files

| File | What it is |
|---|---|
| `speclang/LANGUAGE.md` | The language reference. It is also pasted into both LLM prompts. |
| `speclang/compiler.py` | Parser, enrichment check, and lowering to Python. No LLM. About 300 lines. |
| `speclang/prelude.py` | Five library functions that specs may call (`GlobMatches`, `RegexValid`, `RegexMatches`, `Fold`, `RunsIn`). |
| `speclang/pipeline.py` | The three steps: translate (LLM), enrich (LLM), lower (compiler). |
| `speclang/examples/` | A tiny hand-written base and enriched spec. |
| `tasks/migrate_configs/interface.md` | Tells the LLM what the I/O wrapper passes in and expects back. |
| `tasks/migrate_configs/scaffold.py` | Hand-written I/O wrapper: arguments, file discovery, parsing, writing, events, exit codes. |
| `cluster/run_speclang.sh` | SLURM job: run the pipeline, assemble the program, evaluate with the benchmark tests. |

## The pipeline

1. **Translate.** The LLM gets the language reference, the interface description and the task documentation,
   and writes a *base spec*. It is asked to record what the documentation says and to leave open what it
   leaves open. The result must parse and use only allowed names; it need not be compilable.
2. **Enrich.** The LLM gets the language reference, the interface description and the base spec, and returns
   the base spec with added lines, each marked `+` in column 0, until every module is compilable.
3. **Lower.** `compiler.py` turns the enriched spec into one Python file.

After steps 1 and 2 the compiler checks the result. On an error, the message goes back to the model, which
tries again (at most 5 rounds per step).

## Design decisions

**The language is a subset of Python expressions.** As in the notes, a spec is a set of `module`s (constraints on
a pure function) and `constraint`s (named predicates). Bodies are boolean Python expressions, lets, and
`if/elif/else` case splits. Quantifiers are `all(...)` / `any(...)` over finite collections. The parser rewrites
`module`/`constraint` headers to `def` and uses Python's own `ast` module for the rest.

**The compiler does no search.** A module is compilable only if, on every path through its case splits, some
constraint has the form `out == expression`. That constraint becomes the implementation. This pushes all
synthesis into the enrichment step, and keeps the compiler small and predictable. The module in the notes that
is specified by `len(configs) == len(updated_configs)` plus a pointwise `all(...)` is therefore *not* compilable
as written; the enrichment step has to add `updated_configs == [UpdatedConfig(c, rules) for c in configs]`.

**Every other constraint becomes a runtime check.** Constraints that do not mention the output are asserted
before the output is computed (preconditions); those that do are asserted after (postconditions). This stands in
for formal verification, which is out of scope: the base spec's constraints are checked on every call, so a wrong
enrichment shows up as an `AssertionError` rather than as silently wrong output.

**Purity is enforced by a whitelist.** Expressions may only use a fixed set of AST node types, builtins, methods
and library functions (listed in `LANGUAGE.md`). There is no way to write I/O or mutation. The compiler also
rejects unknown names and calls to spec definitions with the wrong number of arguments.

**Enrichment is checked syntactically.** `check_enrichment` verifies that deleting the `+` lines gives back the
base spec exactly, and then applies four rules so that added lines can only narrow what an implementation may do:
no added lines inside a base `constraint` (it might be used as a precondition); an added line in a base module
must be a let or mention the output (so it cannot narrow the accepted inputs); an added `elif`/`else` cannot come
before a base `elif`/`else` (that would change the meaning of the base branch); and a statement cannot mix base
and added lines. Lets cannot be rebound, so an added let cannot change the meaning of a base line.
This is a syntactic argument, not a proof.

**The enrichment step does not see the documentation.** It sees only the base spec and the interface. The
base spec is meant to be the complete, human-auditable record of intent, so anything the translator drops should
show up as a failure rather than be quietly recovered from the original text.

**I/O is a hand-written wrapper with a fixed interface.** For `migrate_configs` the wrapper parses every config
file to plain data, calls `Migrate(rules, files) -> results`, writes changed files and prints events. An optional
`ValidateRules(rules) -> errors` module covers rule validation. The interface description is an input to both LLM
steps. Config inheritance (checkpoint 3) and file relocation (checkpoint 4) need I/O the wrapper does not have.

**Library functions.** Glob and regex matching are provided as trusted library functions rather than specified
in the language. `GlobMatches` uses path-aware semantics (`*` stays within a path component, `**` spans
components), which is one reading of the task's "Unix shell-style glob".

**`RunsIn(n)`** is accepted and recorded but not checked.

**Model.** Both LLM steps use `claude-opus-5-5` at effort `high`, streaming, with no fallback model, so a run
is always one model.

## Known gaps

- The compiler reports one error at a time, so fixing a spec can take several rounds.
- Runtime errors in compiled code (a missing key, a type error) are not fed back to the LLM; the pipeline never
  runs the code it produces.
- Constraint checks run on every call, including inside recursion, so compiled code can be slow.
- Nothing checks that the base spec matches the documentation; that is the human's job.
