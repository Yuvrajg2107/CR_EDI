"""Render simple publisher MathML as explicit arithmetic for evidence matching."""

import re
from xml.etree import ElementTree


_MATH = re.compile(r"<(?:mml:)?math\b[^>]*>.*?</(?:mml:)?math\s*>", re.DOTALL)
_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_OPERATORS = {"−": "-", "×": "*", "·": "*", "⋅": "*", "\u2062": "*"}


def _render_row(nodes):
    parts = []
    previous_operand = False
    for node in nodes:
        value = _render(node)
        if not value:
            continue
        operand = node.tag != "mo"
        if operand and previous_operand:
            parts.append("*")
        if node.tag == "mrow" and "=" not in value and any(child.tag == "mo" for child in node):
            value = f"({value})"
        parts.append(value)
        previous_operand = operand or value == ")"
    return "".join(parts)


def _render(node):
    tag = node.tag
    children = list(node)
    token = (node.text or "").strip()
    if tag in {"math", "mrow", "mstyle"}:
        return _render_row(children)
    if tag == "semantics" and children:
        return _render(children[0])
    if tag in {"mi", "mn"} and ({"mi": _IDENTIFIER, "mn": _NUMBER}[tag]).fullmatch(token):
        return token
    if tag == "mo":
        operator = _OPERATORS.get(token, token)
        if operator and operator in {"+", "-", "*", "/", "=", "(", ")"}:
            return operator
    if tag in {"mfrac", "msup"} and len(children) == 2:
        left, right = map(_render, children)
        if left and right:
            if tag == "mfrac":
                numerator = left if _NUMBER.fullmatch(left) or _IDENTIFIER.fullmatch(left) else f"({left})"
                denominator = right if _NUMBER.fullmatch(right) or _IDENTIFIER.fullmatch(right) else f"({right})"
                return f"({numerator}/{denominator})"
            return f"({left})**({right})"
    if tag in {"msub", "msubsup"} and len(children) == (2 if tag == "msub" else 3):
        base, subscript = map(_render, children[:2])
        if _IDENTIFIER.fullmatch(base) and (not subscript or re.fullmatch(r"[A-Za-z0-9]+", subscript)):
            symbol = f"{base}_{subscript}" if subscript else base
            if tag == "msub":
                return symbol
            return f"{symbol}**({_render(children[2])})"
    if tag == "msqrt" and children:
        return f"sqrt({_render_row(children)})"
    if tag == "mfenced" and len(children) == 1 and node.get("open", "(") == "(" and node.get("close", ")") == ")":
        return f"({_render(children[0])})"
    raise ValueError(f"Unsupported MathML element: {tag}")


def replace_mathml(text):
    """Keep unsupported expressions in their original form for text extraction."""
    def replace(match):
        markup = match[0]
        if len(markup) > 12000:
            return markup
        try:
            markup_without_prefix = re.sub(r"(<\/?)(?:mml:)", r"\1", markup)
            root = ElementTree.fromstring(markup_without_prefix)
            for node in root.iter():
                node.tag = node.tag.rsplit("}", 1)[-1]
            formula = _render(root)
        except (ElementTree.ParseError, ValueError, RecursionError):
            return markup
        if formula.count("=") == 1 and _IDENTIFIER.fullmatch(formula.partition("=")[0]):
            return " [Source equation] " + formula + " "
        if _IDENTIFIER.fullmatch(formula):
            return " " + formula + " "
        return markup

    return _MATH.sub(replace, text)
