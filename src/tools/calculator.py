"""Calculator tool — safe arithmetic for the LLM.

The curriculum version uses ``eval(expression, {"__builtins__": {}}, {})``.
That is *not* safe: expressions like ``().__class__.__base__.__subclasses__()``
escape the empty builtins. Since the input comes from an LLM (which may be
steered by text inside a scraped article), we parse the expression with
``ast`` and only allow numbers and arithmetic operators.
"""

from __future__ import annotations

import ast
import math
import operator
from typing import Any

_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {"abs": abs, "round": round, "sqrt": math.sqrt, "min": min, "max": max}
_CONSTANTS = {"pi": math.pi, "e": math.e}

MAX_EXPRESSION_LENGTH = 200
MAX_EXPONENT = 100  # keeps 9**9**9-style inputs from hanging the process


def _evaluate(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _evaluate(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value  # type: ignore[return-value]  # pyright can't narrow `type(x) in (...)`
    if isinstance(node, ast.Name) and node.id in _CONSTANTS:
        return _CONSTANTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError(f"exponent too large (max {MAX_EXPONENT})")
        return _BINARY_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_evaluate(node.operand))
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _FUNCTIONS
        and not node.keywords
    ):
        return _FUNCTIONS[node.func.id](*(_evaluate(arg) for arg in node.args))
    raise ValueError(f"unsupported expression element: {type(node).__name__}")


def calculator(expression: str) -> dict[str, Any]:
    """Evaluate an arithmetic expression such as ``"(2 + 3) * 4"`` or ``"sqrt(16)"``."""
    try:
        if len(expression) > MAX_EXPRESSION_LENGTH:
            raise ValueError(f"expression longer than {MAX_EXPRESSION_LENGTH} characters")
        result = _evaluate(ast.parse(expression, mode="eval"))
        return {"success": True, "result": result, "expression": expression}
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError) as exc:
        return {"success": False, "error": str(exc) or type(exc).__name__, "expression": expression}


# Tool schema for the LLM — OpenAI / LiteLLM format
CALCULATOR_SCHEMA = {
    "type": "function",
    "function": {
        "name": "calculator",
        "description": (
            "Evaluate arithmetic expressions (+ - * / // % **, parentheses, "
            "abs, round, sqrt, min, max, pi, e). Use for any calculation."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": (
                        "Expression to evaluate, e.g. '2 + 2' or '(1500 - 1200) / 1200 * 100'"
                    ),
                }
            },
            "required": ["expression"],
        },
    },
}


if __name__ == "__main__":
    print(calculator("2 + 2"))
    print(calculator("10 * 5 + 3"))
    print(calculator("invalid"))
