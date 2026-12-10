"""ontology/*.yaml → 열거형·Pydantic 모델·링크 규격.

YAML이 온톨로지의 단일 원본이다. 코드에 객체 정의를 중복해서 쓰지 않는다.
YAML 자체의 오류(없는 타입, 없는 enum, 상속 대상 없음 등)는 모아서 한 번에 OntologyError로 알린다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any, ClassVar

import yaml
from pydantic import BaseModel, ConfigDict, create_model, field_validator, model_validator

ONTOLOGY_DIR = Path(__file__).resolve().parent.parent / "ontology"

_SCALARS: dict[str, Any] = {
    "str": str,
    "int": int,
    "decimal": Decimal,
    "bool": bool,
    "date": date,
    "datetime": datetime,
    "dict": dict[str, Any],
    "any": Any,
}
_CARDINALITIES = {"1:1", "1:N", "N:1", "N:M"}
_TYPE_RE = re.compile(r"^(list\[)?(enum:)?([A-Za-z_][A-Za-z0-9_]*)(\])?(!)?$")


class OntologyError(ValueError):
    """온톨로지 YAML이 잘못됨. problems에 모든 문제를 담는다."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("온톨로지 정의 오류:\n- " + "\n- ".join(problems))


class OntologyObject(BaseModel):
    """모든 온톨로지 객체의 공통 부모."""

    model_config = ConfigDict(extra="forbid", frozen=False, validate_assignment=True)

    __ontology_type__: ClassVar[str] = "OntologyObject"
    __ontology_root__: ClassVar[str] = "OntologyObject"
    __ontology_key__: ClassVar[str] = ""
    __ontology_abstract__: ClassVar[bool] = True

    @model_validator(mode="before")
    @classmethod
    def _no_abstract(cls, data: Any) -> Any:
        if cls.__ontology_abstract__:
            raise ValueError(f"{cls.__ontology_type__}는 추상 타입이라 직접 만들 수 없습니다")
        return data

    @property
    def key(self) -> str:
        return str(getattr(self, self.__ontology_key__))

    @property
    def node_id(self) -> str:
        """그래프 ID. 상속 계층의 최상위 타입을 이름공간으로 쓴다(Document:C01-HBL)."""
        return f"{self.__ontology_root__}:{self.key}"


def _reject_float_for_decimal(v: Any) -> Any:
    # float → Decimal 변환은 이진 오차를 숨길 수 있으므로 거부(P2 결정론). 문자열·int·Decimal만 허용
    if isinstance(v, float):
        raise ValueError("decimal 속성에 float를 넣을 수 없습니다. 문자열이나 Decimal로 넣으세요")
    if isinstance(v, list):
        return [_reject_float_for_decimal(x) for x in v]
    return v


@dataclass(frozen=True)
class PropertySpec:
    name: str
    type_text: str
    py_type: Any
    required: bool
    is_list: bool
    base: str  # str, decimal, enum:<Name> ...


@dataclass
class ObjectSpec:
    name: str
    group: str
    key: str
    abstract: bool
    extends: str | None
    cq: list[str]
    own_properties: dict[str, PropertySpec]
    properties: dict[str, PropertySpec] = field(default_factory=dict)  # 상속 포함


@dataclass
class LinkSpec:
    name: str
    sources: tuple[str, ...]
    targets: tuple[str, ...]
    cardinality: str
    max_per_source: int | None
    properties: dict[str, PropertySpec]
    unique_per: tuple[str, ...]
    purpose: str
    added_in: str | None
    props_model: type[BaseModel] | None = None


@dataclass
class ActionSpec:
    name: str
    actors: tuple[str, ...]
    from_states: tuple[str, ...] | None  # None = 상태 전이 없음
    to_states: tuple[str, ...]
    preconditions: tuple[str, ...]


@dataclass
class Ontology:
    enums: dict[str, type[Enum]]
    enum_ordered: dict[str, bool]
    objects: dict[str, ObjectSpec]
    models: dict[str, type[OntologyObject]]
    links: dict[str, LinkSpec]
    actions: dict[str, ActionSpec]
    state_machine: dict[str, Any]

    def model(self, name: str) -> type[OntologyObject]:
        return self.models[name]

    def new(self, type_name: str, **values: Any) -> OntologyObject:
        return self.models[type_name](**values)

    def is_a(self, type_name: str, ancestor: str) -> bool:
        t: str | None = type_name
        while t is not None:
            if t == ancestor:
                return True
            t = self.objects[t].extends
        return False

    def rank(self, member: Enum) -> int:
        """순서 있는 열거형(Severity 등)의 순위. INFO=0 < WARN=1 < ERROR=2"""
        enum_name = type(member).__name__
        if not self.enum_ordered.get(enum_name):
            raise TypeError(f"{enum_name}는 순서 없는 열거형입니다")
        return list(type(member)).index(member)


def _read(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise OntologyError([f"{path.name}: 최상위가 매핑이 아닙니다"])
    return data


def _parse_type(text: str, enums: dict[str, type[Enum]], where: str, problems: list[str]) -> PropertySpec | None:
    m = _TYPE_RE.match(str(text).strip())
    if not m or bool(m.group(1)) != bool(m.group(4)):
        problems.append(f"{where}: 타입 표기를 해석할 수 없습니다: {text!r}")
        return None
    is_list, is_enum, name, required = bool(m.group(1)), bool(m.group(2)), m.group(3), bool(m.group(5))
    if is_enum:
        if name not in enums:
            problems.append(f"{where}: 없는 열거형 enum:{name}")
            return None
        base_type: Any = enums[name]
        base = f"enum:{name}"
    else:
        if name not in _SCALARS:
            problems.append(f"{where}: 없는 기본 타입 {name}")
            return None
        base_type = _SCALARS[name]
        base = name
    py_type = list[base_type] if is_list else base_type
    return PropertySpec(where.rsplit(".", 1)[-1], str(text), py_type, required, is_list, base)


def _build_enums(raw: dict[str, Any], problems: list[str]) -> tuple[dict[str, type[Enum]], dict[str, bool]]:
    enums: dict[str, type[Enum]] = {}
    ordered: dict[str, bool] = {}
    for name, spec in raw.items():
        values = (spec or {}).get("values")
        if not values or len(set(values)) != len(values):
            problems.append(f"enums.{name}: values가 비었거나 중복이 있습니다")
            continue
        enums[name] = Enum(name, {str(v): str(v) for v in values}, type=str)  # type: ignore[misc]
        ordered[name] = bool(spec.get("ordered", False))
    return enums, ordered


def _build_objects(raw: dict[str, Any], enums: dict[str, type[Enum]], problems: list[str]) -> dict[str, ObjectSpec]:
    specs: dict[str, ObjectSpec] = {}
    for name, spec in raw.items():
        spec = spec or {}
        props: dict[str, PropertySpec] = {}
        for pname, ptext in (spec.get("properties") or {}).items():
            ps = _parse_type(ptext, enums, f"objects.{name}.{pname}", problems)
            if ps:
                props[pname] = ps
        specs[name] = ObjectSpec(
            name=name,
            group=str(spec.get("group", "")),
            key=str(spec.get("key", "")),
            abstract=bool(spec.get("abstract", False)),
            extends=spec.get("extends"),
            cq=list(spec.get("cq") or []),
            own_properties=props,
        )
    # 상속 해석(순환 검사 포함)
    for name, s in specs.items():
        chain, t = [], name
        while t is not None:
            if t in chain:
                problems.append(f"objects.{name}: 상속 순환 {' → '.join(chain + [t])}")
                break
            if t not in specs:
                problems.append(f"objects.{chain[-1]}: 상속 대상 {t}가 없습니다")
                break
            chain.append(t)
            t = specs[t].extends
        merged: dict[str, PropertySpec] = {}
        for t in reversed(chain):
            if t in specs:
                for pname, ps in specs[t].own_properties.items():
                    if pname in merged and t != chain[-1]:
                        problems.append(f"objects.{t}.{pname}: 상위 타입 속성을 다시 정의했습니다")
                    merged[pname] = ps
        s.properties = merged
        if not s.key:
            s.key = next((specs[t].key for t in chain if t in specs and specs[t].key), "")
        if not s.key or s.key not in merged:
            problems.append(f"objects.{name}: key({s.key or '없음'})가 속성에 없습니다")
        elif not merged[s.key].required or merged[s.key].is_list:
            problems.append(f"objects.{name}: key 속성 {s.key}는 필수 단일 값이어야 합니다")
        for cq in s.cq:
            if not re.fullmatch(r"CQ(1[0-5]|[1-9])", str(cq)):
                problems.append(f"objects.{name}: 없는 역량 질문 {cq}")
    return specs


def _root(specs: dict[str, ObjectSpec], name: str) -> str:
    while specs[name].extends and specs[name].extends in specs:
        name = specs[name].extends  # type: ignore[assignment]
    return name


def _field_args(props: dict[str, PropertySpec]) -> dict[str, Any]:
    args: dict[str, Any] = {}
    for pname, ps in props.items():
        args[pname] = (ps.py_type, ...) if ps.required else (ps.py_type | None, None)
    return args


def _decimal_guard(props: dict[str, PropertySpec]) -> dict[str, Any]:
    names = [p for p, ps in props.items() if ps.base == "decimal"]
    if not names:
        return {}
    return {"_no_float": field_validator(*names, mode="before")(_reject_float_for_decimal)}


def _build_models(specs: dict[str, ObjectSpec]) -> dict[str, type[OntologyObject]]:
    models: dict[str, type[OntologyObject]] = {}

    def build(name: str) -> type[OntologyObject]:
        if name in models:
            return models[name]
        s = specs[name]
        parent = build(s.extends) if s.extends else OntologyObject
        own = {p: ps for p, ps in s.own_properties.items()}
        model = create_model(  # type: ignore[call-overload]
            name,
            __base__=parent,
            __module__=__name__,
            __validators__=_decimal_guard(own),
            **_field_args(own),
        )
        model.__ontology_type__ = name
        model.__ontology_root__ = _root(specs, name)
        model.__ontology_key__ = s.key
        model.__ontology_abstract__ = s.abstract
        models[name] = model
        return model

    for name in specs:
        build(name)
    return models


def _as_tuple(v: Any) -> tuple[str, ...]:
    if v is None:
        return ()
    return tuple(v) if isinstance(v, list) else (v,)


def _build_links(raw: dict[str, Any], specs: dict[str, ObjectSpec], enums: dict[str, type[Enum]], problems: list[str]) -> dict[str, LinkSpec]:
    links: dict[str, LinkSpec] = {}
    for name, spec in raw.items():
        spec = spec or {}
        sources, targets = _as_tuple(spec.get("from")), _as_tuple(spec.get("to"))
        for t in sources + targets:
            if t not in specs:
                problems.append(f"links.{name}: 없는 객체 {t}")
        card = str(spec.get("cardinality", ""))
        if card not in _CARDINALITIES:
            problems.append(f"links.{name}: cardinality {card!r}는 1:1, 1:N, N:1, N:M 중 하나여야 합니다")
        props: dict[str, PropertySpec] = {}
        for pname, ptext in (spec.get("properties") or {}).items():
            ps = _parse_type(ptext, enums, f"links.{name}.{pname}", problems)
            if ps:
                props[pname] = ps
        unique_per = _as_tuple(spec.get("unique_per"))
        for u in unique_per:
            if u not in props:
                problems.append(f"links.{name}: unique_per {u}가 링크 속성에 없습니다")
        mps = spec.get("max_per_source")
        ls = LinkSpec(
            name=name,
            sources=sources,
            targets=targets,
            cardinality=card,
            max_per_source=int(mps) if mps is not None else None,
            properties=props,
            unique_per=unique_per,
            purpose=str(spec.get("purpose", "")),
            added_in=spec.get("added_in"),
        )
        if props:
            ls.props_model = create_model(  # type: ignore[call-overload]
                f"{name}Props", __config__=ConfigDict(extra="forbid"), **_field_args(props)
            )
        links[name] = ls
    return links


def _build_actions(raw: dict[str, Any], enums: dict[str, type[Enum]], problems: list[str]) -> tuple[dict[str, ActionSpec], dict[str, Any]]:
    sm = raw.get("state_machine") or {}
    actions: dict[str, ActionSpec] = {}
    actor_values = {m.value for m in enums.get("Actor", [])}  # type: ignore[arg-type]
    status_enum_name = "ShipmentStatus"
    states = {m.value for m in enums.get(status_enum_name, [])}  # type: ignore[arg-type]
    for st in [sm.get("initial"), *(sm.get("terminal") or [])]:
        if st not in states:
            problems.append(f"actions.state_machine: 없는 상태 {st}")
    for name, spec in (raw.get("actions") or {}).items():
        spec = spec or {}
        actors = _as_tuple(spec.get("actors"))
        if not actors or any(a not in actor_values for a in actors):
            problems.append(f"actions.{name}: actors {actors}가 Actor 열거형과 맞지 않습니다")
        tr = spec.get("transition")
        from_states = to_states = None
        if tr is not None:
            from_states = _as_tuple(tr.get("from"))
            to_states = _as_tuple(tr.get("to"))
            for st in from_states + to_states:
                if st not in states:
                    problems.append(f"actions.{name}: 없는 상태 {st}")
        actions[name] = ActionSpec(name, actors, from_states, to_states or (), _as_tuple(spec.get("preconditions")))
    return actions, sm


def load_ontology(directory: Path | str = ONTOLOGY_DIR) -> Ontology:
    d = Path(directory)
    problems: list[str] = []
    enums, ordered = _build_enums(_read(d / "enums.yaml"), problems)
    objects = _build_objects(_read(d / "objects.yaml"), enums, problems)
    links = _build_links(_read(d / "links.yaml"), objects, enums, problems)
    actions, sm = _build_actions(_read(d / "actions.yaml"), enums, problems)
    if problems:
        raise OntologyError(problems)
    models = _build_models(objects)
    return Ontology(enums, ordered, objects, models, links, actions, sm)


@lru_cache(maxsize=1)
def default_ontology() -> Ontology:
    return load_ontology()
