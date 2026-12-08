The generated code is called by a hand-written I/O wrapper. The wrapper does
all argument parsing, file discovery, file parsing and writing, printing and
exit codes. The spec covers only the pure computation in between.

The spec must define this top-level module, with exactly this signature:

    module Migrate(rules, files) -> results

- `rules`: the parsed rules file, a dict from rule name to rule object.
- `files`: a list with one entry per config file found under the target
  directory, sorted by path. Each entry is a dict
  `{"path": p, "format": f, "data": d}` where `p` is the path relative to the
  target directory with `/` separators, `f` is one of `"json"`, `"yaml"`,
  `"toml"`, `"ini"`, and `d` is the parsed file content (dicts, lists, strings,
  numbers, booleans, None). For INI files `d` is a dict from section name to a
  dict from key to string value.
- `results`: a list with the same length and order as `files`. Each entry is a
  dict `{"data": new_d, "rules_applied": names}` where `new_d` is the file
  content after migration and `names` is the list of names of the rules that
  modified this file, in the order they were applied.

Afterwards the wrapper writes each file whose data changed back in its original
format, and prints one `file_updated` event for each file whose
`rules_applied` list is non-empty.

The spec may also define this optional module:

    module ValidateRules(rules) -> errors

- `errors`: a list of error message strings, empty when the rules are valid.
  If the list is non-empty the wrapper prints `Error: ` followed by the first
  message to stderr and exits with code 1 before calling `Migrate`.

Leave out of the spec everything the wrapper already does: command-line
arguments, which files are config files, parsing and serialising formats,
errors for missing or unparseable files, and the output event format.
