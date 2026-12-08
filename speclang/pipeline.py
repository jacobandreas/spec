"""Natural-language documentation -> base spec -> enriched spec -> Python.

    python pipeline.py --doc checkpoint_1.md --interface interface.md --out outdir

Steps:
  1. translate (LLM): documentation -> base spec. States what the documentation says.
  2. enrich (LLM):    base spec -> enriched spec. Only adds `+` lines, until every module is compilable.
  3. lower (compiler.py, no LLM): enriched spec -> Python.

After each LLM step the result is checked by the compiler; on an error the
error message is sent back and the model tries again, up to MAX_ROUNDS times.
"""
import argparse
import json
import re
from pathlib import Path

import anthropic

import compiler

MODEL = "claude-opus-5-5"
PRICE_PER_MTOK = {"input": 4.00, "output": 20.00}  # USD, claude-opus-5-5
MAX_ROUNDS = 5
HERE = Path(__file__).parent

TRANSLATE = """\
You are translating natural-language software documentation into a formal specification language.

<language_reference>
{language}
</language_reference>

<interface>
{interface}
</interface>

<documentation>
{doc}
</documentation>

Write the base spec for the documentation above. The base spec is the record of what the documentation's \
author asked for, and a person will read it to check that it matches their intent. So:

- Cover every input-output behaviour the documentation states, including behaviour shown only in its examples.
- Do not decide anything the documentation leaves open. Where it is silent or ambiguous, leave the behaviour \
unconstrained, and say so in a `#` comment. A later step fills these gaps and marks what it added.
- Modules do not need to be compilable at this stage. State constraints in whatever form is clearest.
- Split the spec into small named modules and constraints, and use `#` comments to tie parts of the spec back \
to the documentation.
- Leave out everything the interface description says the wrapper handles.
- Do not use `+` lines; those are for the later step.

Reply with the complete spec in one fenced code block."""

ENRICH = """\
You are completing a formal specification so that it can be compiled.

<language_reference>
{language}
</language_reference>

<interface>
{interface}
</interface>

<base_spec>
{base}
</base_spec>

The base spec above records what a person asked for. It may leave behaviour open, and some of its modules may \
not be compilable. Produce the enriched spec: the base spec, unchanged, plus added `+` lines, such that every \
module is compilable (see "What makes a module compilable" and "Enriched specs" in the language reference).

- Keep every base line exactly as it is, in the same order. Only add lines, each starting with `+ `.
- Where the base spec leaves a choice open, make the simplest reasonable choice and note it in a `#` comment \
on an added line.
- The base constraints stay in force as runtime checks on the compiled code, so the definitions you add must \
satisfy them on every valid input.
- Compiled modules run as ordinary Python functions. Make sure expressions cannot raise on valid inputs \
(missing keys, wrong types, empty lists).

Reply with the complete enriched spec in one fenced code block."""

RETRY = """\
The compiler rejected that spec:

{error}

Fix this, look for other instances of the same problem, and reply with the complete corrected spec in one \
fenced code block."""


def ask(client, messages, log):
    """One model call. Appends the reply to `messages` and returns the last fenced code block in it."""
    with client.messages.stream(
        model=MODEL,
        max_tokens=64000,
        output_config={"effort": "high"},
        messages=messages,
    ) as stream:
        response = stream.get_final_message()
    messages.append({"role": "assistant", "content": response.content})
    text = "".join(block.text for block in response.content if block.type == "text")
    log.append({"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens, "reply": text})
    blocks = re.findall(r"```[^\n]*\n(.*?)```", text, re.DOTALL)
    return blocks[-1]


def ask_until_valid(client, prompt, validate, out, name, log):
    """Ask for a spec, sending compiler errors back until `validate` accepts it."""
    messages = [{"role": "user", "content": prompt}]
    for round in range(1, MAX_ROUNDS + 1):
        spec = ask(client, messages, log)
        (out / f"{name}.round{round}.spec").write_text(spec)
        try:
            validate(spec)
            return spec
        except compiler.SpecError as error:
            print(f"  {name} round {round} rejected: {error}")
            log[-1]["error"] = str(error)
            messages.append({"role": "user", "content": RETRY.format(error=error)})
    raise SystemExit(f"{name}: no valid spec after {MAX_ROUNDS} rounds")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", nargs="+", required=True, help="documentation files, concatenated in order")
    parser.add_argument("--interface", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    language = (HERE / "LANGUAGE.md").read_text()
    interface = Path(args.interface).read_text()
    doc = "\n\n".join(Path(p).read_text() for p in args.doc)
    client = anthropic.Anthropic()
    log = []

    print("1. translate")
    base = ask_until_valid(
        client, TRANSLATE.format(language=language, interface=interface, doc=doc),
        compiler.check, out, "base", log,
    )
    (out / "base.spec").write_text(base)

    print("2. enrich")
    def validate_enriched(spec):
        compiler.check_enrichment(base, spec)
        compiler.lower(compiler.strip_plus(spec)[0])
    enriched = ask_until_valid(
        client, ENRICH.format(language=language, interface=interface, base=base),
        validate_enriched, out, "enriched", log,
    )
    (out / "enriched.spec").write_text(enriched)

    print("3. lower")
    (out / "spec_generated.py").write_text(compiler.lower(compiler.strip_plus(enriched)[0]))

    tokens_in = sum(call["input_tokens"] for call in log)
    tokens_out = sum(call["output_tokens"] for call in log)
    cost = (tokens_in * PRICE_PER_MTOK["input"] + tokens_out * PRICE_PER_MTOK["output"]) / 1e6
    (out / "log.json").write_text(json.dumps({"model": MODEL, "cost_usd": cost, "calls": log}, indent=2))
    added = sum(line.startswith("+") for line in enriched.splitlines())
    print(f"done: {len(log)} model calls, {tokens_in} input + {tokens_out} output tokens, ${cost:.2f}")
    print(f"base spec {len(base.splitlines())} lines; enriched spec adds {added} lines")


if __name__ == "__main__":
    main()
