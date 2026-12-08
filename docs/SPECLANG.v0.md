Initial notes on a specification language:

- The basic unit of analysis in this language is a module. Initially let's just
  think about modules as constraints on pure functions x |-> y.

- Every module will eventually be associated with one top-level function and
  one or more subroutines in code generated from the spec.

- A module can impose constraints on:
    - inputs, outputs, and their relations
    - implementations (at the level of either abstrct features like big-O
      runtime or more granular things like "invokes a sub-module")

- Initially let's consider only constraints that can be expressed in FOL.

- We get typing as a special case of assertions about inputs or outputs alone.

- So we need a little DSL that we can use to specify these constraints.

- Thinking about a concrete example: https://www.scbench.ai/problems/migrate_configs

  For now let's set aside the IO question here and assume we have loaded a string containing
  rules.json and each of the provided configs. Then we have something like:

  ```
  module Migrate(rules, configs) -> updated_configs:
      RulesFormatted(rules)

      Seq(configs)
      all(IsConfigFormatted(config) for config in configs)

      Seq(updated_configs)
      all(IsConfigFormatted(config) for config in updated_configs)

      len(configs) == len(updated_configs)
      all(uc = UpdatedConfig(c, rules) for c, uc in zip(configs, updated_configs))

      nR = len(rules)
      nC = len(configs)
      RunsIn(nR * nC)

  constraint IsRulesFormatted(rules):
      SatisfiesJsonSchema(rules, ...)

  constraint IsConfigFormatted(config):
      or(
          JsonFormatted(config),
          YamlFormatted(config),
          ...
      )

  module UpdatedConfig(config, rules) -> updated_config:
    ...
  ```

  (Leaving large parts of the spec out.) This is a Pythonic version of a spec
  language (we will almost certainly want a better substrate later)---it
  includes modules and a small subset of native Python syntax (variable
  definitions, list comprehensions, logic) Initially we would like to be able to
  take this spec, and it to a "compiler", and obtain a complete executable
  python program as a result. In the longer term, we would also like this to
  come with a machine-checkable proof that the generated program satisfies the
  spec.

- It will almost certainly be the case that a spec reflecting the human
  intention still leaves way too much unspecified for a non-AI compiler to
  complete the translation process. So we actually envision a process by which
  - human writes text or spec
  - text is translated into spec by LLM
  - LLM "enriches" spec until it has enough detail for the compiler

- So from a spec file, we should derive an enriched spec file which marks
  which parts of the spec came from a human / were underspecified and inserted
  by the AI. It should be possible to verify that the enriched spec only adds
  constraints to the base spec, and thus that any piece of code satisfying the
  enriched spec also satisfies the base spec.

- There's almost certainly a bunch of nice syntactic sugar we can add here (you
  can think of the "module calling" syntax as already sugaring "I call this
  submodule internally" and "the submodule's input-output constraints are
  propagated up to my input-output constraints".
