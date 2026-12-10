"""카드 조건식(`when`) 컴파일러와 해석기(설계 3-6-3, _SCHEMA.md 3장).

- `eval`을 쓰지 않는다. `ast`로 파싱하고 허용한 노드·필드·함수만 통과시킨다.
- 숫자 리터럴은 소스 글자 그대로 Decimal로 읽는다(0.05가 float 오차를 갖지 않게).
- 3값 논리: 필드 값이 없으면 UNKNOWN. UNKNOWN은 참/거짓으로 추측하지 않고 끝까지 전파된다(Kleene 논리).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol


class _Unknown:
    _inst = None

    def __new__(cls):
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __repr__(self) -> str:
        return "UNKNOWN"

    def __bool__(self) -> bool:  # 실수로 if UNKNOWN: 을 쓰면 바로 드러나게
        raise TypeError("UNKNOWN은 참/거짓으로 쓸 수 없습니다")


UNKNOWN = _Unknown()

# 카드에서 쓸 수 있는 필드(_SCHEMA.md 3장 표). 값: (온톨로지 객체 후보, 속성) – 테스트가 온톨로지에 실제로 있는지 확인
FIELDS: dict[str, tuple[tuple[str, ...], str]] = {
    "shipment.mode": (("Shipment",), "mode"),
    "shipment.load_type": (("Shipment",), "load_type"),
    "shipment.direction": (("Shipment",), "direction"),
    "shipment.pol_country": (("Location",), "country"),          # 파생: LOADED_AT → Location.country
    "shipment.partner_id": (("Partner",), "partner_id"),          # 파생: 운송서류 ISSUED_BY → Partner
    "transport_doc.gross_kg": (("HouseBL", "HouseAWB"), "gross_kg"),
    "transport_doc.packages": (("HouseBL", "HouseAWB"), "packages"),
    "transport_doc.package_unit": (("HouseBL", "HouseAWB"), "package_unit"),
    "transport_doc.description": (("HouseBL", "HouseAWB"), "description"),
    "transport_doc.description_head": (("HouseBL", "HouseAWB"), "description_head"),
    "transport_doc.dg_declared": (("HouseBL", "HouseAWB"), "dg_declared"),
    "transport_doc.consignee_name": (("Party",), "name"),         # 파생: PARTY_ROLE(consignee)
    "packing_list.gross_kg": (("PackingList",), "gross_kg"),
    "packing_list.packages": (("PackingList",), "packages"),
    "packing_list.package_unit": (("PackingList",), "package_unit"),
    "invoice.consignee_name": (("Party",), "name"),               # 파생: CI PARTY_ROLE(consignee)
    "line.description": (("LineItem",), "description"),
    "line.hs_code": (("LineItem",), "hs_code"),
    "line.package_unit": (("LineItem",), "package_unit"),
}
ROOTS = {p.split(".")[0] for p in FIELDS}

# 함수 이름 → 인자 개수
FUNCTIONS: dict[str, int] = {
    "weight_diff_ratio": 2,
    "any_line": 1,
    "contains_any": 2,
    "contains_word": 2,
    "hs_startswith": 2,
    "vocab": 1,
    "normalized": 1,
    "mentions_any_line_item": 1,
}

_CMP = {ast.Eq, ast.NotEq, ast.Gt, ast.GtE, ast.Lt, ast.LtE, ast.In, ast.NotIn}


class ExprError(ValueError):
    pass


class EvalContext(Protocol):
    def field(self, path: str, line: Any | None) -> Any: ...
    def lines(self) -> list[Any]: ...
    def call(self, name: str, args: list[Any]) -> Any: ...


@dataclass(frozen=True)
class CompiledExpr:
    source: str
    tree: ast.Expression
    fields: frozenset[str]
    vocab_refs: frozenset[str]

    def evaluate(self, ctx: EvalContext) -> Any:
        return _Eval(self.source, ctx).run(self.tree.body)


def compile_expr(source: str) -> CompiledExpr:
    if not isinstance(source, str) or not source.strip():
        raise ExprError("조건식이 비어 있습니다")
    try:
        tree = ast.parse(source.strip(), mode="eval")
    except SyntaxError as exc:
        raise ExprError(f"문법 오류: {exc.msg}") from None
    checker = _Checker(source.strip())
    checker.visit_node(tree.body, in_line=False)
    return CompiledExpr(source.strip(), tree, frozenset(checker.fields), frozenset(checker.vocab_refs))


def _path(node: ast.AST) -> str | None:
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return f"{node.value.id}.{node.attr}"
    return None


class _Checker:
    def __init__(self, source: str):
        self.source = source
        self.fields: set[str] = set()
        self.vocab_refs: set[str] = set()

    def fail(self, node: ast.AST, msg: str) -> None:
        seg = ast.get_source_segment(self.source, node) or type(node).__name__
        raise ExprError(f"{msg}: `{seg}`")

    def visit_node(self, n: ast.AST, in_line: bool) -> None:
        if isinstance(n, ast.BoolOp):
            for v in n.values:
                self.visit_node(v, in_line)
        elif isinstance(n, ast.UnaryOp):
            if not isinstance(n.op, ast.Not):
                self.fail(n, "허용되지 않은 연산자")
            self.visit_node(n.operand, in_line)
        elif isinstance(n, ast.Compare):
            if any(type(op) not in _CMP for op in n.ops):
                self.fail(n, "허용되지 않은 비교 연산자")
            self.visit_node(n.left, in_line)
            for c in n.comparators:
                self.visit_node(c, in_line)
        elif isinstance(n, ast.Call):
            if not isinstance(n.func, ast.Name) or n.func.id not in FUNCTIONS:
                self.fail(n, "허용되지 않은 함수")
            name = n.func.id  # type: ignore[union-attr]
            if n.keywords or len(n.args) != FUNCTIONS[name]:
                self.fail(n, f"{name}의 인자는 {FUNCTIONS[name]}개(이름 붙인 인자 불가)")
            if name == "vocab":
                a = n.args[0]
                if not (isinstance(a, ast.Constant) and isinstance(a.value, str)):
                    self.fail(n, 'vocab의 인자는 카드 ID 문자열이어야 합니다(예: vocab("DK-DESC-001"))')
                self.vocab_refs.add(a.value)  # type: ignore[union-attr]
                return
            if name == "any_line":
                if in_line:
                    self.fail(n, "any_line 안에 any_line을 쓸 수 없습니다")
                self.visit_node(n.args[0], in_line=True)
                return
            for a in n.args:
                self.visit_node(a, in_line)
        elif isinstance(n, ast.Attribute):
            p = _path(n)
            if p is None or p not in FIELDS:
                self.fail(n, "사용할 수 없는 필드")
            if p.startswith("line.") and not in_line:
                self.fail(n, "line.* 필드는 any_line(...) 안에서만 쓸 수 있습니다")
            self.fields.add(p)  # type: ignore[arg-type]
        elif isinstance(n, ast.Constant):
            if not (n.value is None or isinstance(n.value, (str, int, float, bool))):
                self.fail(n, "허용되지 않은 값")
            if isinstance(n.value, float) and not ast.get_source_segment(self.source, n):
                self.fail(n, "숫자를 읽을 수 없습니다")
        elif isinstance(n, (ast.List, ast.Tuple)):
            for e in n.elts:
                if not isinstance(e, ast.Constant) or not isinstance(e.value, (str, int, float)):
                    self.fail(n, "목록에는 문자열·숫자만 넣을 수 있습니다")
                self.visit_node(e, in_line)
        elif isinstance(n, ast.Name):
            self.fail(n, "필드는 shipment.mode 처럼 '<대상>.<항목>' 형식이어야 합니다" if n.id in ROOTS else "허용되지 않은 이름")
        else:
            self.fail(n, "허용되지 않은 문법")


def _and(vals: list[Any]) -> Any:
    if any(v is False for v in vals):
        return False
    return UNKNOWN if any(v is UNKNOWN for v in vals) else True


def _or(vals: list[Any]) -> Any:
    if any(v is True for v in vals):
        return True
    return UNKNOWN if any(v is UNKNOWN for v in vals) else False


def _not(v: Any) -> Any:
    return UNKNOWN if v is UNKNOWN else (not v)


class _Eval:
    def __init__(self, source: str, ctx: EvalContext):
        self.source, self.ctx = source, ctx

    def run(self, n: ast.AST, line: Any | None = None) -> Any:
        if isinstance(n, ast.BoolOp):
            vals = []
            for v in n.values:  # 단락 평가: 결론이 나면 멈춘다(결과는 같음)
                r = self._as_bool(self.run(v, line))
                vals.append(r)
                if isinstance(n.op, ast.And) and r is False:
                    return False
                if isinstance(n.op, ast.Or) and r is True:
                    return True
            return _and(vals) if isinstance(n.op, ast.And) else _or(vals)
        if isinstance(n, ast.UnaryOp):
            return _not(self._as_bool(self.run(n.operand, line)))
        if isinstance(n, ast.Compare):
            results, left = [], self.run(n.left, line)
            for op, c in zip(n.ops, n.comparators):
                right = self.run(c, line)
                results.append(self._cmp(op, left, right))
                left = right
            return _and(results)
        if isinstance(n, ast.Call):
            name = n.func.id  # type: ignore[union-attr]
            if name == "any_line":
                return _or([self._as_bool(self.run(n.args[0], li)) for li in self.ctx.lines()])
            return self.ctx.call(name, [self.run(a, line) for a in n.args])
        if isinstance(n, ast.Attribute):
            v = self.ctx.field(_path(n), line)  # type: ignore[arg-type]
            return UNKNOWN if v is None else v
        if isinstance(n, ast.Constant):
            if isinstance(n.value, bool) or n.value is None or isinstance(n.value, str):
                return n.value
            return Decimal(ast.get_source_segment(self.source, n))  # type: ignore[arg-type]
        if isinstance(n, (ast.List, ast.Tuple)):
            return [self.run(e, line) for e in n.elts]
        raise ExprError(f"평가할 수 없는 노드: {type(n).__name__}")

    @staticmethod
    def _as_bool(v: Any) -> Any:
        if v is UNKNOWN or isinstance(v, bool):
            return v
        raise ExprError(f"참/거짓이 아닌 값이 논리식에 쓰였습니다: {v!r}")

    @staticmethod
    def _cmp(op: ast.cmpop, a: Any, b: Any) -> Any:
        if a is UNKNOWN or b is UNKNOWN:
            return UNKNOWN
        if isinstance(op, (ast.In, ast.NotIn)):
            r = a in b
            return r if isinstance(op, ast.In) else not r
        if isinstance(a, bool) or isinstance(b, bool):
            if not isinstance(op, (ast.Eq, ast.NotEq)):
                raise ExprError("참/거짓 값은 == 또는 != 로만 비교할 수 있습니다")
        if isinstance(a, int) and not isinstance(a, bool):
            a = Decimal(a)
        if isinstance(b, int) and not isinstance(b, bool):
            b = Decimal(b)
        return {
            ast.Eq: lambda: a == b, ast.NotEq: lambda: a != b, ast.Gt: lambda: a > b,
            ast.GtE: lambda: a >= b, ast.Lt: lambda: a < b, ast.LtE: lambda: a <= b,
        }[type(op)]()
