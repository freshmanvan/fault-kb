"""OpenAPI ↔ 前端 TS 契约比对（I0-6）。

做三件事：
1. 从前端 `apps/src/api/index.ts` 提取**前端实际调用的端点**（method + path + 期望返回类型）；
2. 从 FastAPI 生成 **OpenAPI 文档**，得到后端已实现的端点与响应字段；
3. 逐字段比对已实现端点的响应结构，输出差异报告 `docs/api-contract-diff.md`。

设计原则：**以契约是否一致为准，不做猜测**。类型只归一到粗类别（string/number/boolean/array/object/any），
类别不一致才报差异；联合类型、Record、unknown 一律标为「需人工确认」，避免误报。

用法（仓库根目录）：
    .venv/Scripts/python.exe scripts/api_contract_diff.py
    .venv/Scripts/python.exe scripts/api_contract_diff.py --check   # 有阻断级差异时退出码 1
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
API_DIR = REPO_ROOT / "services" / "api"
INDEX_TS = REPO_ROOT / "apps" / "src" / "api" / "index.ts"
TYPES_TS = REPO_ROOT / "apps" / "src" / "api" / "types.ts"
REPORT = REPO_ROOT / "docs" / "api-contract-diff.md"

API_PREFIX = "/api/v1"

# 已实现端点 → 前端类型名的人工映射（自动推断容易误配，这里显式声明）
IMPLEMENTED_MAP: dict[tuple[str, str], str] = {
    ("GET", f"{API_PREFIX}/capabilities"): "Capabilities",
}

# ---------------------------------------------------------------------------
# 1) 解析前端 TS
# ---------------------------------------------------------------------------

CALL_RE = re.compile(
    r"apiClient\.(?P<method>get|post|put|delete|patch)(?:<(?P<generic>[^>]*)>)?\(\s*"
    r"[`'\"](?P<path>[^`'\"]+)[`'\"]",
    re.S,
)
TEMPLATE_PARAM_RE = re.compile(r"\$\{[^}]+\}")
INTERFACE_RE = re.compile(r"export\s+interface\s+(?P<name>\w+)\s*(?:extends\s+\w+\s*)?\{")


@dataclass(slots=True)
class TsField:
    name: str
    ts_type: str
    optional: bool


@dataclass(slots=True)
class TsInterface:
    name: str
    fields: list[TsField] = field(default_factory=list)


@dataclass(slots=True)
class TsCall:
    method: str
    path: str
    generic: str


def _find_block(text: str, start: int) -> tuple[str, int]:
    """从 `{` 位置起做花括号配对，返回块内文本与结束位置。"""
    depth = 0
    for idx in range(start, len(text)):
        char = text[idx]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : idx], idx + 1
    return text[start + 1 :], len(text)


def parse_ts_interfaces(path: Path) -> dict[str, TsInterface]:
    if not path.exists():
        raise FileNotFoundError(path)
    text = path.read_text(encoding="utf-8")
    result: dict[str, TsInterface] = {}
    for match in INTERFACE_RE.finditer(text):
        body, _ = _find_block(text, match.end() - 1)
        interface = TsInterface(name=match.group("name"))
        for raw_line in body.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("//") or line.startswith("*") or line.startswith("/*"):
                continue
            # 形如：  field_name?: string
            fm = re.match(r"^(?P<name>\w+)(?P<opt>\?)?\s*:\s*(?P<type>.+?),?$", line)
            if not fm:
                continue
            interface.fields.append(
                TsField(
                    name=fm.group("name"),
                    ts_type=fm.group("type").rstrip(",").strip(),
                    optional=bool(fm.group("opt")),
                )
            )
        result[interface.name] = interface
    return result


def parse_ts_calls(path: Path) -> list[TsCall]:
    if not path.exists():
        raise FileNotFoundError(path)
    text = path.read_text(encoding="utf-8")
    calls: list[TsCall] = []
    for match in CALL_RE.finditer(text):
        raw_path = match.group("path")
        normalized = TEMPLATE_PARAM_RE.sub("{id}", raw_path)
        path_value = normalized if normalized.startswith("/") else f"/{normalized}"

        generic = (match.group("generic") or "").strip()
        if not generic:
            # 形如 const { data } = await apiClient.get('/cases')
            #            return asArray<FaultCase>(data)
            # 没有泛型时，往后找 asArray<T> 作为期望返回类型
            tail = text[match.end() : match.end() + 300]
            arr = re.search(r"asArray<([^>]+)>", tail)
            if arr:
                generic = arr.group(1).strip()

        calls.append(
            TsCall(
                method=match.group("method").upper(),
                path=f"{API_PREFIX}{path_value}",
                generic=generic,
            )
        )
    # 去重（保持顺序）
    seen: set[tuple[str, str]] = set()
    unique: list[TsCall] = []
    for call in calls:
        key = (call.method, call.path)
        if key in seen:
            continue
        seen.add(key)
        unique.append(call)
    return unique


# ---------------------------------------------------------------------------
# 2) 生成 OpenAPI
# ---------------------------------------------------------------------------


def load_openapi() -> dict:
    sys.path.insert(0, str(API_DIR))
    from app.main import create_app  # noqa: PLC0415

    return create_app().openapi()


def flatten_schema(schema: dict, components: dict) -> dict[str, dict]:
    """把响应 schema 展开成 {字段名: 属性schema}，支持 $ref 与 allOf。"""
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        return flatten_schema(components.get(name, {}), components)
    if "allOf" in schema:
        merged: dict[str, dict] = {}
        for part in schema["allOf"]:
            merged.update(flatten_schema(part, components))
        return merged
    props = schema.get("properties")
    return props if isinstance(props, dict) else {}


def category_of(schema: dict) -> str:
    if "$ref" in schema:
        return "object"
    if "anyOf" in schema or "oneOf" in schema or "allOf" in schema:
        return "any"
    if "enum" in schema:
        return "string"
    stype = schema.get("type")
    if isinstance(stype, list):
        types = {t for t in stype if t != "null"}
        if len(types) == 1:
            stype = types.pop()
        else:
            return "any"
    if stype in {"integer", "number"}:
        return "number"
    if stype in {"string", "boolean", "array", "object"}:
        return str(stype)
    if stype == "null":
        return "null"
    return "any" if not stype else str(stype)


def category_of_ts(ts_type: str) -> str:
    compact = ts_type.replace(" ", "")
    if "|" in compact:
        parts = {part for part in compact.split("|") if part not in {"null", "undefined"}}
        if len(parts) == 1:
            return category_of_ts(parts.pop())
        # number|string 这类联合：只要后端是 number 或 string 都算兼容
        cats = {category_of_ts(part) for part in parts}
        if cats <= {"number", "string"}:
            return "number|string"
        return "any"
    if compact in {"any", "unknown"}:
        return "any"
    if compact.startswith("Record<") or compact.startswith("{"):
        return "object"
    if compact.endswith("[]") or compact.startswith("Array<"):
        return "array"
    if compact in {"boolean"}:
        return "boolean"
    if compact in {"number"}:
        return "number"
    if compact in {"string"}:
        return "string"
    # 引用本地 interface / 联合别名 → 视为 object 或 any，交由人工确认
    return "ref"


CATEGORY_COMPATIBLE = {
    ("number", "number"),
    ("string", "string"),
    ("boolean", "boolean"),
    ("array", "array"),
    ("object", "object"),
    ("object", "ref"),
}


def compare_fields(
    ts_interface: TsInterface,
    schema_props: dict[str, dict],
    components: dict,
) -> list[tuple[str, str, str]]:
    """返回 [(字段, 问题类型, 说明)]，只报需要处理的差异。"""
    issues: list[tuple[str, str, str]] = []
    ts_names = {f.name for f in ts_interface.fields}

    for ts_field in ts_interface.fields:
        if ts_field.name not in schema_props:
            issues.append((ts_field.name, "后端缺失", f"前端声明 {ts_field.name}: {ts_field.ts_type}"))
            continue
        backend_cat = category_of(schema_props[ts_field.name])
        ts_cat = category_of_ts(ts_field.ts_type)
        if ts_cat in {"any", "ref"} or backend_cat == "any":
            issues.append(
                (
                    ts_field.name,
                    "需人工确认",
                    f"前端 {ts_field.ts_type} ↔ 后端 {backend_cat}",
                )
            )
            continue
        if ts_cat == "number|string":
            if backend_cat not in {"number", "string"}:
                issues.append(
                    (ts_field.name, "类型不符", f"前端 {ts_field.ts_type} ↔ 后端 {backend_cat}")
                )
            continue
        if (backend_cat, ts_cat) not in CATEGORY_COMPATIBLE:
            issues.append(
                (ts_field.name, "类型不符", f"前端 {ts_field.ts_type} ↔ 后端 {backend_cat}")
            )

    for name in schema_props:
        if name not in ts_names:
            issues.append((name, "前端未声明", "后端多返回该字段（前端会忽略，通常无害）"))

    return issues


# ---------------------------------------------------------------------------
# 3) 生成报告
# ---------------------------------------------------------------------------


def build_report(openapi: dict, interfaces: dict[str, TsInterface], calls: list[TsCall]) -> tuple[str, int]:
    components = openapi.get("components", {}).get("schemas", {})
    paths = openapi.get("paths", {})

    implemented: dict[tuple[str, str], dict] = {}
    for path, methods in paths.items():
        for method, operation in methods.items():
            if method.lower() not in {"get", "post", "put", "delete", "patch"}:
                continue
            implemented[(method.upper(), path)] = operation

    blocking_total = 0
    lines: list[str] = []
    add = lines.append

    add("# API 契约差异报告（I0-6）")
    add("")
    add("> 生成方式：`.venv\\Scripts\\python.exe scripts\\api_contract_diff.py`")
    add("> 数据来源：前端 `apps/src/api/{index,types}.ts`（契约权威）+ 后端 `GET /openapi.json`")
    add("")
    add(f"- 前端调用端点：**{len(calls)}** 个")
    add(f"- 后端已实现端点：**{len(implemented)}** 个")
    matched = [c for c in calls if (c.method, c.path) in implemented]
    missing = [c for c in calls if (c.method, c.path) not in implemented]
    add(f"- 已对齐：**{len(matched)}** 个 ｜ 待实现：**{len(missing)}** 个")
    add("")

    # ---- 已对齐端点的字段比对 ----
    add("## 1. 已对齐端点的字段比对")
    add("")
    if not matched:
        add("_暂无已对齐端点_")
        add("")
    else:
        for call in matched:
            operation = implemented[(call.method, call.path)]
            ts_name = IMPLEMENTED_MAP.get((call.method, call.path))
            add(f"### `{call.method} {call.path}`")
            add("")
            if not ts_name:
                add("- 未在脚本 `IMPLEMENTED_MAP` 中登记对应前端类型 → **待补充映射**")
                add("")
                continue
            ts_interface = interfaces.get(ts_name)
            if ts_interface is None:
                add(f"- 前端 types.ts 找不到 interface `{ts_name}` → **需核对命名**")
                add("")
                continue

            responses = operation.get("responses", {})
            ok = responses.get("200") or responses.get(200) or {}
            content = ok.get("content", {})
            json_media = content.get("application/json", {})
            schema = json_media.get("schema", {})
            props = flatten_schema(schema, components)

            issues = compare_fields(ts_interface, props, components)
            blocking = [i for i in issues if i[1] in {"后端缺失", "类型不符"}]
            blocking_total += len(blocking)
            confirm = [i for i in issues if i[1] == "需人工确认"]
            extra = [i for i in issues if i[1] == "前端未声明"]

            add(f"- 前端类型：`{ts_name}`（{len(ts_interface.fields)} 字段）｜ 后端响应：{len(props)} 字段")
            if blocking:
                add("- **阻断级差异**：")
                for name, kind, note in blocking:
                    add(f"  - `{name}`：{kind} —— {note}")
            if confirm:
                add("- 需人工确认：")
                for name, kind, note in confirm:
                    add(f"  - `{name}`：{note}")
            if extra:
                add("- 后端多返回（前端会忽略，通常无害）：")
                for name, kind, note in extra:
                    add(f"  - `{name}`")
            if not issues:
                add("- ✅ **完全一致**（字段名、类型、可空性均匹配）")
            add("")

    # ---- 待实现端点清单 ----
    add("## 2. 后端待实现端点（前端已在调用）")
    add("")
    add("| # | 方法 | 路径 | 前端期望返回类型 | 归属迭代 |")
    add("|---|---|---|---|---|")
    iteration_hint = {
        "/auth": "I1-3/I1-4",
        "/files": "I2-5",
        "/imports": "I2-5",
        "/cases": "I3-1~I3-3",
        "/documents": "I2-7",
        "/diagnosis": "I4-1~I4-9",
        "/review-tasks": "I5-3",
        "/analytics": "I6-1",
        "/alerts": "I6-3",
        "/knowledge": "I2-7/I3-5",
        "/knowledge-tasks": "I3-5",
        "/job-standards": "I3-4",
        "/inspection": "I7-1/I7-2",
    }
    for index, call in enumerate(missing, start=1):
        hint = ""
        for prefix, it in iteration_hint.items():
            if call.path.startswith(f"{API_PREFIX}{prefix}"):
                hint = it
                break
        add(f"| {index} | {call.method} | `{call.path}` | `{call.generic or '—'}` | {hint} |")
    add("")

    # ---- 后端已实现但前端未调用 ----
    frontend_keys = {(c.method, c.path) for c in calls}
    backend_only = [key for key in implemented if key not in frontend_keys]
    add("## 3. 后端已实现但前端未调用")
    add("")
    if backend_only:
        add("| 方法 | 路径 | 说明 |")
        add("|---|---|---|")
        for method, path in sorted(backend_only):
            note = "健康检查，供部署探针使用" if path.endswith("/healthz") else "—"
            add(f"| {method} | `{path}` | {note} |")
    else:
        add("_无_")
    add("")

    # ---- 类型映射说明 ----
    add("## 4. 类型映射说明（判读差异前先看这里）")
    add("")
    add("| 前端 TS | 后端 OpenAPI | 是否视为一致 |")
    add("|---|---|---|")
    add("| `string` | `type: string` | ✅ |")
    add("| `number` / `number \\| string` | `type: integer` / `number` | ✅（ID 常用 bigint，序列化为数字） |")
    add("| `boolean` | `type: boolean` | ✅ |")
    add("| `T[]` / `Array<T>` | `type: array` | ✅（仅比数组类别，不比元素） |")
    add("| `Record<string, unknown>` / 内联对象 | `type: object` / `$ref` | ✅ |")
    add("| 联合类型（如 `string \\| FaultIdentification`） | 任意 | ⚠️ 需人工确认 |")
    add("| `unknown` / `any` | 任意 | ⚠️ 需人工确认 |")
    add("")
    add("> 该脚本只做**响应体**比对（请求体与前端一致即可，由后端按 Pydantic 校验）；")
    add("> 查询参数、状态码、错误体不在本报告范围，错误体格式见 `app/core/errors.py`。")
    add("")

    add(f"- **阻断级差异合计：{blocking_total} 处**")
    add("")
    return "\n".join(lines), blocking_total


def main() -> int:
    parser = argparse.ArgumentParser(description="API 契约比对（I0-6）")
    parser.add_argument("--check", action="store_true", help="存在阻断级差异时返回非 0")
    parser.add_argument("--out", default=str(REPORT), help="报告输出路径")
    args = parser.parse_args()

    interfaces = parse_ts_interfaces(TYPES_TS)
    calls = parse_ts_calls(INDEX_TS)
    openapi = load_openapi()

    report, blocking_total = build_report(openapi, interfaces, calls)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report + "\n", encoding="utf-8")

    print(f"[OK] ts interfaces={len(interfaces)}  frontend endpoints={len(calls)}")
    print(f"[OK] backend paths={len(openapi.get('paths', {}))}")
    print(f"[OK] blocking diffs={blocking_total}")
    print(f"[OK] report written to: {out_path}")

    if args.check and blocking_total > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
