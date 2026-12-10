"""인메모리 객체 그래프. 링크를 추가할 때 links.yaml의 타입·기수성·속성 규칙을 검사한다.

반복 순서는 항상 추가 순서(결정론). 정렬이 필요하면 호출하는 쪽에서 키로 정렬한다.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterator

from .loader import Ontology, OntologyObject


class GraphError(ValueError):
    pass


@dataclass(frozen=True)
class Edge:
    link: str
    source: str  # node_id
    target: str  # node_id
    props: tuple[tuple[str, Any], ...] = ()

    def prop(self, name: str) -> Any:
        return dict(self.props).get(name)


class OntologyGraph:
    def __init__(self, ontology: Ontology):
        self.ont = ontology
        self._nodes: dict[str, OntologyObject] = {}
        self._edges: list[Edge] = []

    # ── 노드 ──────────────────────────────────────────
    def add(self, obj: OntologyObject) -> OntologyObject:
        nid = obj.node_id
        if nid in self._nodes:
            raise GraphError(f"이미 있는 객체입니다: {nid}")
        self._nodes[nid] = obj
        return obj

    def new(self, type_name: str, **values: Any) -> OntologyObject:
        return self.add(self.ont.new(type_name, **values))

    def get(self, node_id: str) -> OntologyObject:
        return self._nodes[node_id]

    def nodes(self, type_name: str | None = None) -> Iterator[OntologyObject]:
        for obj in self._nodes.values():
            if type_name is None or self.ont.is_a(obj.__ontology_type__, type_name):
                yield obj

    def __len__(self) -> int:
        return len(self._nodes)

    # ── 링크 ──────────────────────────────────────────
    def link(self, link_name: str, source: OntologyObject, target: OntologyObject, **props: Any) -> Edge:
        spec = self.ont.links.get(link_name)
        if spec is None:
            raise GraphError(f"없는 링크 타입: {link_name}")
        for obj in (source, target):
            if obj.node_id not in self._nodes or self._nodes[obj.node_id] is not obj:
                raise GraphError(f"그래프에 추가되지 않은 객체: {obj.node_id}")
        st, tt = source.__ontology_type__, target.__ontology_type__
        if not any(self.ont.is_a(st, s) for s in spec.sources):
            raise GraphError(f"{link_name}: 출발 타입 {st}는 허용되지 않습니다(허용: {', '.join(spec.sources)})")
        if not any(self.ont.is_a(tt, t) for t in spec.targets):
            raise GraphError(f"{link_name}: 도착 타입 {tt}는 허용되지 않습니다(허용: {', '.join(spec.targets)})")

        if spec.props_model is not None:
            validated = spec.props_model(**props).model_dump()
            # 열거형은 값 문자열로 저장(비교·출력·해시가 단순해짐)
            prop_items = tuple(sorted((k, v.value if isinstance(v, Enum) else v) for k, v in validated.items()))
        elif props:
            raise GraphError(f"{link_name}: 링크 속성이 정의되지 않았는데 {sorted(props)}를 받았습니다")
        else:
            prop_items = ()

        edge = Edge(link_name, source.node_id, target.node_id, prop_items)
        same = [e for e in self._edges if e.link == link_name]
        if edge in same:
            raise GraphError(f"{link_name}: 같은 링크가 이미 있습니다 {source.node_id} → {target.node_id}")
        out = [e for e in same if e.source == edge.source]
        inc = [e for e in same if e.target == edge.target]
        card = spec.cardinality
        if card in ("1:1", "N:1") and out:
            raise GraphError(f"{link_name}({card}): {source.node_id}는 이미 {out[0].target}에 연결돼 있습니다")
        if card in ("1:1", "1:N") and inc:
            raise GraphError(f"{link_name}({card}): {target.node_id}는 이미 {inc[0].source}에서 연결돼 있습니다")
        if spec.max_per_source is not None and len(out) >= spec.max_per_source:
            raise GraphError(f"{link_name}: {source.node_id}의 링크가 최대 {spec.max_per_source}개를 넘습니다")
        for u in spec.unique_per:
            if any(e.prop(u) == edge.prop(u) for e in out):
                raise GraphError(f"{link_name}: {source.node_id}에 {u}={edge.prop(u)} 링크가 이미 있습니다")
        self._edges.append(edge)
        return edge

    def edges(self, link_name: str | None = None) -> list[Edge]:
        return [e for e in self._edges if link_name is None or e.link == link_name]

    def targets(self, source: OntologyObject, link_name: str, **where: Any) -> list[OntologyObject]:
        return [
            self._nodes[e.target]
            for e in self._edges
            if e.link == link_name and e.source == source.node_id and all(e.prop(k) == v for k, v in where.items())
        ]

    def target(self, source: OntologyObject, link_name: str, **where: Any) -> OntologyObject | None:
        found = self.targets(source, link_name, **where)
        if len(found) > 1:
            raise GraphError(f"{link_name}: {source.node_id}의 도착이 {len(found)}개입니다")
        return found[0] if found else None

    def sources(self, target: OntologyObject, link_name: str) -> list[OntologyObject]:
        return [self._nodes[e.source] for e in self._edges if e.link == link_name and e.target == target.node_id]
