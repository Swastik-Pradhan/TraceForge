"""Tests for Python AST, JS/TS Tree-sitter parsers, and cross-file relationship resolution."""

from app.services.git_ingestion import stage_sample_repository
from app.services.parser.analyzer import analyze_repository
from app.services.parser.js_ts_parser import parse_js_ts_file
from app.services.parser.python_parser import parse_python_file


def test_python_parser_extracts_symbols_and_syntax_errors():
    src = '''
import os
from decimal import Decimal

class OrderService:
    def compute(self, x: int) -> int:
        return helper(x)

def helper(val: int) -> int:
    return val + 1
'''
    parsed = parse_python_file("src/orders.py", src)
    assert parsed.parse_status == "parsed"
    assert [c.name for c in parsed.classes] == ["OrderService"]
    assert {f.name for f in parsed.functions} == {"compute", "helper"}
    assert len(parsed.imports) == 2
    assert any(c.callee_name == "helper" for c in parsed.calls)

    broken = parse_python_file("src/broken.py", "def broken(:\n  pass")
    assert broken.parse_status == "error"
    assert broken.error_message is not None


def test_js_ts_tree_sitter_parser():
    ts_src = '''
import { formatCurrency } from "./cart_utils";

export class CartController {
  renderTotal(amount: number): string {
    return formatCurrency(amount);
  }
}

export const quickSum = (a: number, b: number) => a + b;
'''
    parsed = parse_js_ts_file("web/controller.ts", ts_src)
    assert parsed.parse_status == "parsed"
    assert parsed.language == "typescript"
    assert [c.name for c in parsed.classes] == ["CartController"]
    assert {f.name for f in parsed.functions} == {"renderTotal", "quickSum"}
    assert parsed.imports[0].module_name == "./cart_utils"
    assert any(c.callee_name == "formatCurrency" for c in parsed.calls)


def test_sample_repository_cross_file_resolution():
    meta = stage_sample_repository("pulse_commerce")
    result = analyze_repository(meta, is_sample=True)

    assert result.languages["python"] >= 8
    assert result.languages["typescript"] >= 3
    assert len(result.resolved_calls) > 0
    assert len(result.resolved_tests) > 0

    # Verify src/pricing.py resolves import to src/tax.py
    pricing_file = next(f for f in result.files if f.path == "src/pricing.py")
    assert any(imp.resolved_file_path == "src/tax.py" for imp in pricing_file.imports)
    assert any(imp.resolved_file_path == "src/discounts.py" for imp in pricing_file.imports)

    # Verify tests/test_pricing.py resolves TESTS edge onto src/pricing.py / src/tax.py
    assert any("src/pricing.py" in te.reason or "calculate_tax" in te.reason for te in result.resolved_tests)
