"""A small, dependency-free reader for KiCad's s-expression files.

parse() turns text into nested lists of str. Quoted strings keep their contents (unescaped) and are
wrapped in Q so a quoted "GND" can be told apart from a bare token if needed; Q is a str subclass, so
ordinary comparisons just work.
"""
from __future__ import annotations


class Q(str):
    """A quoted string token."""


def parse(text: str) -> list:
    stack: list[list] = [[]]
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "(":
            stack.append([])
            i += 1
        elif c == ")":
            node = stack.pop()
            stack[-1].append(node)
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    j += 1
                    buf.append({"n": "\n", "t": "\t"}.get(text[j], text[j]))
                else:
                    buf.append(text[j])
                j += 1
            stack[-1].append(Q("".join(buf)))
            i = j + 1
        elif c.isspace():
            i += 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '()"':
                j += 1
            stack[-1].append(text[i:j])
            i = j
    return stack[0][0] if stack[0] else []


def head(node) -> str | None:
    return node[0] if isinstance(node, list) and node and isinstance(node[0], str) else None


def children(node, name: str) -> list[list]:
    return [c for c in node[1:] if isinstance(c, list) and head(c) == name]


def child(node, name: str):
    for c in node[1:]:
        if isinstance(c, list) and head(c) == name:
            return c
    return None


def walk(node):
    """Every list node, depth first."""
    if isinstance(node, list):
        yield node
        for c in node:
            yield from walk(c)
