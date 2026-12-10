"""고시 원문 → 조항 단위 스냅샷(reference_data/legal/KCS-2026-53.yaml).

두 단계로 나뉜다.
  fetch : 법제처 OPEN API(행정규칙 본문, XML)를 내려받아 raw/law/KCS-2026-53/ 에 저장. LAW_OPEN_API_OC 필요
  build : 저장된 원본 XML만 읽어 스냅샷을 만든다. 네트워크·키 불필요. 같은 원본이면 항상 같은 결과

어떤 조항을 스냅샷할지는 rules/catalog.yaml 의 cites + 이 파일의 EXTRA_LOCATORS 로 정한다.

사용:
  python3 reference_data/scripts/build_legal_snapshot.py fetch   # 원본 갱신(RefreshLegalSource)
  python3 reference_data/scripts/build_legal_snapshot.py build   # 스냅샷 생성
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "reference_data" / "raw" / "law" / "KCS-2026-53"
OUT = ROOT / "reference_data" / "legal" / "KCS-2026-53.yaml"
CATALOG = ROOT / "src" / "manifest_builder" / "rules" / "catalog.yaml"

NOTICE_NAME = "보세화물 입출항 하선 하기 및 적재에 관한 고시"
SOURCE_PREFIX = "KCS-2026-53"
LAW_URL = "https://www.law.go.kr/행정규칙/" + NOTICE_NAME.replace(" ", "")

# 규칙 cites 외에 스냅샷해 둘 위치(근거리 그룹 등 참조코드의 근거, 설명용)
EXTRA_LOCATORS = [
    "KCS-2026-53:art9(1)",        # 해상 적재화물목록 서식(별지 제2호)
    "KCS-2026-53:art22(1)",       # 항공 적재화물목록 서식(별지 제6호)
    "KCS-2026-53:art2.3",         # 적재화물목록 작성책임자(하우스 = 포워더)
    "KCS-2026-53:art48",          # 작성·제출 자격(업체부호 등록 포워더)
    "KCS-2026-53-ANNEX1:general4",  # TYPE/SIZE/조건 표기 설명
]

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


# ── fetch ─────────────────────────────────────────────────────────────
def _get(url: str, params: dict[str, str]) -> bytes:
    q = urllib.parse.urlencode(params)
    with urllib.request.urlopen(f"{url}?{q}", timeout=60) as resp:  # noqa: S310 (고정 공공 URL)
        return resp.read()


def fetch() -> None:
    oc = os.environ.get("LAW_OPEN_API_OC")
    if not oc:
        sys.exit("LAW_OPEN_API_OC 가 없습니다(.env 참고)")
    found = _get("https://www.law.go.kr/DRF/lawSearch.do", {"OC": oc, "target": "admrul", "type": "XML", "query": NOTICE_NAME})
    root = ET.fromstring(found)
    hits = [e for e in root.iter("admrul") if (e.findtext("행정규칙명") or "").strip() == NOTICE_NAME and e.findtext("현행연혁구분") == "현행"]
    if len(hits) != 1:
        sys.exit(f"현행 고시를 하나로 특정하지 못했습니다({len(hits)}건)")
    serial = hits[0].findtext("행정규칙일련번호")
    body = _get("https://www.law.go.kr/DRF/lawService.do", {"OC": oc, "target": "admrul", "type": "XML", "ID": serial})
    if oc.encode() in body:
        sys.exit("응답에 인증값이 포함돼 있어 저장하지 않습니다")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    xml_path = RAW_DIR / f"admrul_{serial}.xml"
    xml_path.write_bytes(body)
    meta = {
        "admrul_serial": serial,
        "file": xml_path.name,
        "sha256": hashlib.sha256(body).hexdigest(),
        "fetched_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "api": "https://www.law.go.kr/DRF/lawService.do?target=admrul&type=XML&ID=<serial>",
    }
    (RAW_DIR / "fetch_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"saved {xml_path.relative_to(ROOT)} ({len(body):,} bytes)")


# ── 파싱 도구 ─────────────────────────────────────────────────────────
def _norm_ws(s: str) -> str:
    return re.sub(r"[ \t\u3000]+", " ", s).strip()


def parse_articles(root: ET.Element) -> dict[str, str]:
    arts: dict[str, str] = {}
    for e in root.findall("조문내용"):
        text = e.text or ""
        m = re.match(r"\s*제(\d+)조(?:의(\d+))?\(", text)
        if m:
            key = m.group(1) + (f"-{m.group(2)}" if m.group(2) else "")
            arts[key] = text.strip("\n")
    return arts


def _split_paragraphs(article: str) -> tuple[str, dict[int, str]]:
    """조 → (머리 문장, {항 번호: 항 텍스트}). 항이 없으면 빈 dict."""
    idx = [(m.start(), CIRCLED.index(m.group(0)) + 1) for m in re.finditer(f"[{CIRCLED}]", article)]
    if not idx:
        return article, {}
    head = article[: idx[0][0]]
    paras = {}
    for i, (pos, num) in enumerate(idx):
        end = idx[i + 1][0] if i + 1 < len(idx) else len(article)
        paras[num] = article[pos:end]
    return head, paras


def _items(text: str) -> tuple[str, dict[str, str]]:
    """항(또는 항 없는 조) → (머리, {호 번호: 호 텍스트})."""
    lines = text.splitlines()
    lead, items, cur = [], {}, None
    for ln in lines:
        m = re.match(r"\s*(\d+)\.\s", ln)
        if m:
            cur = m.group(1)
            items[cur] = ln
        elif cur:
            items[cur] += "\n" + ln
        else:
            lead.append(ln)
    return "\n".join(lead), items


def article_text(arts: dict[str, str], loc: str) -> tuple[str, str]:
    """art8(1) / art13(1)4 / art2.3 / art48 → (조항 표시, 텍스트)"""
    m = re.fullmatch(r"art(\d+)(?:-(\d+))?(?:\((\d+)\))?(?:\.?(\d+))?", loc)
    if not m:
        raise ValueError(f"조항 위치 형식 오류: {loc}")
    jo, gaji, hang, ho = m.group(1), m.group(2), m.group(3), m.group(4)
    key = jo + (f"-{gaji}" if gaji else "")
    if key not in arts:
        raise KeyError(f"원문에 제{jo}조가 없습니다")
    art = arts[key]
    title = re.match(r"\s*(제\d+조(?:의\d+)?\([^)]*\))", art).group(1)  # type: ignore[union-attr]
    label = f"제{jo}조" + (f"의{gaji}" if gaji else "")
    head, paras = _split_paragraphs(art)
    if hang:
        h = int(hang)
        if h not in paras:
            raise KeyError(f"{label}에 제{h}항이 없습니다")
        unit, label = paras[h], label + f"제{h}항"
        prefix = title + " "
    else:
        unit, prefix = art, ""
    if ho:
        lead, items = _items(unit)
        if ho not in items:
            raise KeyError(f"{label}에 제{ho}호가 없습니다")
        label += f"제{ho}호"
        if not hang:
            lead = title + "\n" + lead.split(")", 1)[-1] if lead.strip().startswith("제") else lead
        text = (prefix + lead.strip() + "\n" + items[ho].strip()).strip()
    else:
        text = unit.strip() if hang is None else prefix + unit.strip()
    return label, "\n".join(_norm_ws(x) for x in text.splitlines() if x.strip())


def _clean_row(line: str) -> str:
    cells = [_norm_ws(c) for c in line.replace("┃", "│").split("│")]
    return " | ".join(c for c in cells if c and not re.fullmatch(r"[─━┌┐└┘├┤┬┴┼┏┓┗┛┠┨┯┷┺┹ ]+", c))


def _is_rule(line: str) -> bool:
    return bool(re.fullmatch(r"[\s─━┌┐└┘├┤┬┴┼┏┓┗┛┠┨┯┷┺┹┳┻╋]+", line)) if line.strip() else False


def form_block(text: str, anchor: str) -> list[str]:
    lines = text.splitlines()
    guide_start = next(i for i, ln in enumerate(lines) if "기재요령" in ln)  # 서식 그림 부분은 건너뜀
    start = next((i for i, ln in enumerate(lines) if i > guide_start and re.search(anchor, ln)), None)
    if start is None:
        raise KeyError(f"서식에서 '{anchor}'를 찾지 못했습니다")
    out = []
    for ln in lines[start:]:
        if out and (ln.lstrip().startswith(("├", "└")) or _is_rule(ln)):
            break
        row = _clean_row(ln)
        if row:
            out.append(row)
    return out


def form_guide(text: str) -> list[str]:
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if "기재요령" in ln)
    return [r for r in (_clean_row(ln) for ln in lines[start:] if not _is_rule(ln)) if r]


FORM_ANCHORS = {
    # 별지 제1호(마스터, 해상입항): 하우스 서식이 "마스터 작성요령 참조"로 위임하는 항목
    ("FORM1", "품명"): r"│\s*17\.\s*품명",
    ("FORM1", "포장개수"): r"│\s*18\.\s*포장개수",
    ("FORM1", "총중량"): r"│\s*19\.\s*1\)\s*총중량",
    ("FORM1", "특수화물코드"): r"│\s*20\.\s*특수화물코드",
    ("FORM1", "적재항"): r"│\s*21\.\s*적재항\s",
    ("FORM1", "컨테이너번호"): r"│\s*16\.\s*컨테이너번호",
    # 별지 제2호(하우스, 해상입항)
    ("FORM2", "선하증권번호"): r"│\s*9\.\s*선하증권번호",
    ("FORM2", "수하인"): r"│\s*12\.\s*수하인",
    ("FORM2", "통지처"): r"│\s*통지처\s",
    ("FORM2", "송하인"): r"│\s*송하인\s",
    ("FORM2", "포장개수"): r"│\s*15\.\s*포장개수",
    # 별지 제6호(하우스, 항공입항)
    ("FORM6", "송하인"): r"│\s*12\.\s*송하인",
    ("FORM6", "수하인"): r"│\s*13\.\s*수하인",
    ("FORM6", "포장개수"): r"│\s*15\.\s*포장개수",
}
FORM_NUMBERS = {"FORM1": "0001", "FORM2": "0002", "FORM6": "0006"}
FORM_TITLES = {"FORM1": "별지 제1호서식 마스터적재화물목록(해상입항) 기재요령",
               "FORM2": "별지 제2호서식 하우스적재화물목록(해상입항) 기재요령",
               "FORM6": "별지 제6호서식 하우스적재화물목록(항공입항) 기재요령"}


def annex1_right_column(text: str, start_pat: str, end_pat: str) -> list[str]:
    lines = text.splitlines()
    s = next(i for i, ln in enumerate(lines) if re.search(start_pat, ln))
    out = []
    for ln in lines[s:]:
        cells = ln.split("│")
        right = "│".join(cells[2:]) if len(cells) >= 3 else ""
        row = _clean_row("│" + right) if right else ""
        if row:
            out.append(row)
        if re.search(end_pat, ln):
            break
    return out


# ── build ─────────────────────────────────────────────────────────────
def _wanted_locators() -> list[str]:
    cat = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    locs = {c for r in cat["rules"] for c in r["cites"] if c.startswith(SOURCE_PREFIX)}
    return sorted(locs | set(EXTRA_LOCATORS))


def build() -> None:
    meta = json.loads((RAW_DIR / "fetch_meta.json").read_text(encoding="utf-8"))
    raw = (RAW_DIR / meta["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
        sys.exit("원본 XML 해시가 fetch_meta.json과 다릅니다")
    root = ET.fromstring(raw)
    info = root.find("행정규칙기본정보")
    assert info is not None
    number = f"관세청고시 제{info.findtext('발령번호')}호"
    effective = datetime.strptime(info.findtext("시행일자") or "", "%Y%m%d").date().isoformat()
    promulgated = datetime.strptime(info.findtext("발령일자") or "", "%Y%m%d").date().isoformat()
    if info.findtext("발령번호") != "2026-53":
        sys.exit(f"원본 고시 번호가 바뀌었습니다: {number}. 규칙 카탈로그의 source_id부터 갱신하세요")

    arts = parse_articles(root)
    bylaws = {(b.findtext("별표구분"), b.findtext("별표번호"), b.findtext("별표가지번호")): b for b in root.iter("별표단위")}
    annex1 = bylaws[("별표", "0001", "00")].findtext("별표내용") or ""
    forms = {k: bylaws[("별지", n, "00")].findtext("별표내용") or "" for k, n in FORM_NUMBERS.items()}

    common = {"issuer": "관세청", "number": number, "effective_from": effective, "url": LAW_URL, "fetched_at": meta["fetched_at"]}
    records = []
    for sid in _wanted_locators():
        doc, loc = sid.split(":", 1)
        if doc == SOURCE_PREFIX:
            if loc == "header":
                article = "고시 기본정보"
                text = f"{NOTICE_NAME}\n{number}\n발령일자 {promulgated}\n시행일자 {effective}\n소관 {info.findtext('담당부서기관명')}"
                kind = "NOTICE"
            else:
                article, text = article_text(arts, loc)
                kind = "NOTICE"
            title = NOTICE_NAME
        elif doc == f"{SOURCE_PREFIX}-ANNEX1":
            kind, title = "ANNEX", "별표 1 적재화물목록 기재요령"
            if loc == "general6":
                article, rows = "일반사항 6", annex1_right_column(annex1, r"6\.품명", r"식별할 수 없도록")
            elif loc == "general4":
                article, rows = "일반사항 4(작성기준 설명)", annex1_right_column(annex1, r"4\. 작성기준 설명", r"SIZE는 콤마")
            else:
                raise KeyError(sid)
            text = "\n".join(rows)
        elif doc.startswith(f"{SOURCE_PREFIX}-FORM"):
            form = doc.rsplit("-", 1)[1]
            kind, title = "FORM_GUIDE", FORM_TITLES[form]
            if loc == "all":
                article, rows = "기재요령 전체", form_guide(forms[form])
            else:
                article, rows = f"항목 '{loc}'", form_block(forms[form], FORM_ANCHORS[(form, loc)])
            text = "\n".join(rows)
        else:
            continue  # 국제 표준 등은 standards.yaml(수기 관리)
        records.append({
            "source_id": sid, "kind": kind, "title": title, "article": article, **common,
            "snapshot_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "text_snapshot": text,
        })

    doc = {
        "generated_by": "reference_data/scripts/build_legal_snapshot.py build",
        "raw_file": f"reference_data/raw/law/KCS-2026-53/{meta['file']}",
        "raw_sha256": meta["sha256"],
        "notice": {"title": NOTICE_NAME, "number": number, "promulgated": promulgated, "effective_from": effective,
                   "admrul_serial": meta["admrul_serial"]},
        "records": records,
    }

    class _Dumper(yaml.SafeDumper):
        pass

    def _str(d: yaml.SafeDumper, s: str):  # 여러 줄은 블록 스칼라로(사람이 diff 검토하기 쉽게)
        return d.represent_scalar("tag:yaml.org,2002:str", s, style="|" if "\n" in s else None)

    _Dumper.add_representer(str, _str)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    header = "# 자동 생성 파일. 직접 고치지 말고 build_legal_snapshot.py 를 다시 실행한다.\n"
    OUT.write_text(header + yaml.dump(doc, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000), encoding="utf-8")
    print(f"{len(records)} records -> {OUT}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    {"fetch": fetch, "build": build}[cmd]()
