"""Strict allowlisted AST expression validator and SymPy builder (WP2 §8.2)."""

import ast
import math
from typing import Any, Dict, Set
import sympy as sp
from app.reasoning.errors import ReasoningError, ReasoningStatusCode

MAX_EXPR_LENGTH = 500
MAX_AST_DEPTH = 12
MAX_AST_NODES = 80
MAX_EXPONENT = 100.0

ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)
ALLOWED_UNARYOPS = (ast.UAdd, ast.USub)
ALLOWED_FUNCS: Dict[str, Any] = {
    "exp": sp.exp,
    "log": sp.log,
    "ln": sp.log,
    "sqrt": sp.sqrt,
    "sin": sp.sin,
    "cos": sp.cos,
    "abs": sp.Abs,
}
ALLOWED_CONSTANTS: Dict[str, sp.Expr] = {
    "e": sp.E,
    "E": sp.E,
    "pi": sp.pi,
}


def _check_ast_limits(node: ast.AST, depth: int = 1) -> int:
    if depth > MAX_AST_DEPTH:
        raise ReasoningError(
            ReasoningStatusCode.UNSUPPORTED_MODEL,
            f"Expression exceeds maximum nesting depth ({MAX_AST_DEPTH}).",
        )
    count = 1
    for child in ast.iter_child_nodes(node):
        count += _check_ast_limits(child, depth + 1)
        if count > MAX_AST_NODES:
            raise ReasoningError(
                ReasoningStatusCode.UNSUPPORTED_MODEL,
                f"Expression exceeds maximum AST node count ({MAX_AST_NODES}).",
            )
    return count


def validate_and_compile_expression(
    expr_str: str,
    allowed_symbols: Set[str],
) -> sp.Expr:
    """
    Parse an algebraic expression via Python `ast.parse(mode='eval')` using ONLY
    allowlisted AST nodes, operators, functions, and declared symbols.
    Never invokes `eval`, `exec`, or raw `sympy.sympify`.
    """
    raw = (expr_str or "").strip()
    if not raw:
        raise ReasoningError(ReasoningStatusCode.UNSUPPORTED_MODEL, "Empty expression.")
    if len(raw) > MAX_EXPR_LENGTH:
        raise ReasoningError(
            ReasoningStatusCode.UNSUPPORTED_MODEL,
            f"Expression exceeds max length ({MAX_EXPR_LENGTH} chars).",
        )
    if "__" in raw:
        raise ReasoningError(
            ReasoningStatusCode.UNSUPPORTED_MODEL,
            "Expression rejected: dunder tokens are forbidden.",
        )

    # Allow standard caret exponent notation in engineering formulas
    normalized = raw.replace("^", "**")
    try:
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise ReasoningError(
            ReasoningStatusCode.UNSUPPORTED_MODEL,
            f"Malformed expression syntax: {exc}",
        ) from exc

    _check_ast_limits(tree)
    sym_map = {s: sp.Symbol(s, real=True) for s in allowed_symbols}

    def _compile(node: ast.AST) -> sp.Expr:
        if isinstance(node, ast.Expression):
            return _compile(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ReasoningError(
                    ReasoningStatusCode.UNSUPPORTED_MODEL,
                    f"Unsupported constant type: {type(node.value).__name__}",
                )
            if not math.isfinite(float(node.value)):
                raise ReasoningError(
                    ReasoningStatusCode.INVALID_DOMAIN,
                    "Non-finite constant in expression.",
                )
            if isinstance(node.value, int):
                return sp.Integer(node.value)
            return sp.Float(node.value)
        if isinstance(node, ast.Name):
            if node.id in sym_map:
                return sym_map[node.id]
            if node.id in ALLOWED_CONSTANTS:
                return ALLOWED_CONSTANTS[node.id]
            raise ReasoningError(
                ReasoningStatusCode.UNSUPPORTED_MODEL,
                f"Undeclared or forbidden symbol '{node.id}' in expression.",
            )
        if isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, ALLOWED_UNARYOPS):
                raise ReasoningError(
                    ReasoningStatusCode.UNSUPPORTED_MODEL,
                    f"Unsupported unary operator: {type(node.op).__name__}",
                )
            operand = _compile(node.operand)
            return operand if isinstance(node.op, ast.UAdd) else -operand
        if isinstance(node, ast.BinOp):
            if not isinstance(node.op, ALLOWED_BINOPS):
                raise ReasoningError(
                    ReasoningStatusCode.UNSUPPORTED_MODEL,
                    f"Unsupported binary operator: {type(node.op).__name__}",
                )
            left = _compile(node.left)
            right = _compile(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Pow):
                if right.is_Number and abs(float(right)) > MAX_EXPONENT:
                    raise ReasoningError(
                        ReasoningStatusCode.UNSUPPORTED_MODEL,
                        f"Exponent magnitude exceeds safe limit ({MAX_EXPONENT}).",
                    )
                return sp.Pow(left, right)
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCS:
                func_name = getattr(node.func, "id", type(node.func).__name__)
                raise ReasoningError(
                    ReasoningStatusCode.UNSUPPORTED_MODEL,
                    f"Function '{func_name}' is not in the allowlisted math functions.",
                )
            if node.keywords or len(node.args) != 1:
                raise ReasoningError(
                    ReasoningStatusCode.UNSUPPORTED_MODEL,
                    f"Function '{node.func.id}' must take exactly 1 positional argument.",
                )
            arg = _compile(node.args[0])
            return ALLOWED_FUNCS[node.func.id](arg)

        raise ReasoningError(
            ReasoningStatusCode.UNSUPPORTED_MODEL,
            f"Forbidden AST node '{type(node).__name__}' in expression.",
        )

    return _compile(tree)
