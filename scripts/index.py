"""校验并生成索引，或由 Issue 内容准备单个条目。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = ROOT / "entries"
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,38}/[a-z0-9_.-]{1,100}", re.ASCII)
FIELDS = {
    "类型": "kind",
    "GitHub 仓库": "repository",
    "显示名": "name",
    "简介": "description",
    "发行方式": "source",
    "指定分支": "branch",
    "入口": "entry",
    "下架原因": "withdrawn",
}


def normalize_id(value: str) -> str:
    value = value.strip().lower()
    if not ID.fullmatch(value) or value.split("/")[1] in {".", ".."}:
        raise ValueError(f"无效的条目 ID 或 GitHub 仓库 {value!r}")
    return value


def entry_path(item_id: str) -> Path:
    owner, name = normalize_id(item_id).split("/")
    return ENTRIES / owner / f"{name}.json"


def validate_entry(entry: dict) -> None:
    required = {"id", "repository", "kind", "name", "description", "source"}
    optional = {"entry", "branch", "withdrawn"}
    if not required <= entry.keys() or entry.keys() - required - optional:
        raise ValueError("条目字段有缺失或未知字段。")
    if any(not isinstance(value, str) or not value.strip() for value in entry.values()):
        raise ValueError("条目字段应为非空字符串。")
    for field in ("id", "repository"):
        if entry[field] != normalize_id(entry[field]):
            raise ValueError(f"{field} 必须使用规范化的小写名称。")
    if entry["kind"] not in {"plugin", "template"} or entry["source"] not in {
        "release",
        "branch",
    }:
        raise ValueError("请选择支持的条目类型与发行方式。")
    if (entry["source"] == "branch") != ("branch" in entry):
        raise ValueError("指定分支仅用于 branch 发行方式。")
    if "branch" in entry:
        branch = entry["branch"]
        if (
            len(branch) > 255
            or ".." in branch
            or "@{" in branch
            or branch.startswith("-")
            or re.search(r"[\x00-\x20\x7f~^:?*\[\\]", branch)
            or any(
                not part or part.startswith(".") or part.endswith((".", ".lock"))
                for part in branch.split("/")
            )
        ):
            raise ValueError("分支名称无效。")
    if entry["kind"] == "template" and "entry" not in entry:
        raise ValueError("人格模板需要指定入口文件。")
    if "entry" in entry and any(
        not part
        or part in {".", ".."}
        or part.endswith((" ", "."))
        or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
        for part in entry["entry"].split("/")
    ):
        raise ValueError("入口必须是归档内的相对路径。")
    if any(
        len(entry.get(key, "")) > limit
        for key, limit in (
            ("name", 80),
            ("description", 1000),
            ("entry", 250),
            ("withdrawn", 250),
        )
    ):
        raise ValueError("显示名、简介、入口或下架原因过长。")


def issue_digest(issue: dict) -> str:
    return hashlib.sha256(
        json.dumps([issue["title"], issue.get("body")], ensure_ascii=False).encode()
    ).hexdigest()


def issue_entry(issue: dict) -> tuple[dict, str]:
    sections = re.split(r"(?m)^### ([^\r\n]+)\r?\n", issue.get("body") or "")
    fields: dict[str, str] = {}
    for heading, content in zip(sections[1::2], sections[2::2]):
        value = content.strip()
        if value and value != "_No response_":
            if heading in fields:
                raise ValueError(f"字段重复：{heading}")
            fields[heading] = value
    values = {key: fields[label] for label, key in FIELDS.items() if label in fields}
    if "repository" in values:
        repository = (
            values["repository"].removeprefix("https://github.com/").rstrip("/")
        )
        values["repository"] = normalize_id(repository)
    title = issue["title"]
    if title.startswith("[新增]"):
        item_id = normalize_id(values["repository"])
        if entry_path(item_id).exists():
            raise ValueError(f"条目已存在：{item_id}。请使用变更表单。")
        entry = {"id": item_id, **values}
    elif title.startswith("[变更]"):
        item_id = normalize_id(fields["条目 ID"])
        path = entry_path(item_id)
        if not path.is_file():
            raise ValueError(f"未找到条目：{item_id}")
        previous = json.loads(path.read_text(encoding="utf-8"))
        if values.get("source") == "保持":
            del values["source"]
        entry = {**previous, **values}
        if entry.get("entry") == "auto":
            entry.pop("entry")
        if entry.get("source") == "release":
            entry.pop("branch", None)
        if entry.get("withdrawn") == "restore":
            entry.pop("withdrawn")
        if entry == previous:
            raise ValueError("条目没有变化。")
    else:
        raise ValueError("请使用新增或变更条目表单。")
    validate_entry(entry)
    config = fields.get("CI 测试配置", "")
    match = re.fullmatch(r"```[^\r\n]*\r?\n(.*)\r?\n```", config, re.DOTALL)
    return entry, match[1] if match else config


def build(output: Path) -> None:
    entries = []
    seen: set[str] = set()
    for path in sorted(ENTRIES.rglob("*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        validate_entry(entry)
        item_id = entry["id"]
        if path != entry_path(item_id) or item_id in seen:
            raise ValueError(f"条目路径不匹配或 ID 重复：{path}")
        seen.add(item_id)
        entries.append(entry)
    output.mkdir(parents=True, exist_ok=True)
    (output / "index-v1.json").write_text(
        json.dumps(
            {"schema_version": 1, "entries": entries}, ensure_ascii=False, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    rows = [
        "# MAS 插件与人格模板目录",
        "",
        "| ID | 名称 | 简介 |",
        "| --- | --- | --- |",
    ]
    for entry in entries:
        if "withdrawn" in entry:
            continue
        name, description = (
            " ".join(entry[key].split())
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace("|", "&#124;")
            for key in ("name", "description")
        )
        rows.append(
            f"| `{entry['id']}` | [{name}](https://github.com/{entry['repository']}) | {description} |"
        )
    (output / "README.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("build").add_argument("output", type=Path)
    for name in ("prepare", "apply"):
        subparser = subparsers.add_parser(name)
        subparser.add_argument("issue", type=Path)
        subparser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(args.output)
        return
    issue = json.loads(args.issue.read_text(encoding="utf-8"))
    entry, config = issue_entry(issue)
    if args.command == "prepare":
        args.candidate.write_text(
            json.dumps(
                {
                    "entry": entry,
                    "config": config,
                    "issue_digest": issue_digest(issue),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    else:
        candidate = json.loads(args.candidate.read_text(encoding="utf-8"))
        if (
            candidate["issue_digest"] != issue_digest(issue)
            or candidate["entry"] != entry
        ):
            raise ValueError("Issue 或基础条目已变化。请重新检查。")
        path = entry_path(entry["id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
