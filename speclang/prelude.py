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
