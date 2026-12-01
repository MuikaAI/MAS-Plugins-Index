"""使用 MAS 正式版检查投稿，或用原模板生成 README。"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from jinja2 import Environment, FileSystemLoader


def render_readme(root: Path) -> None:
    """使用现有索引和 Jinja 模板生成 README。"""
    plugins = json.loads((root / "plugins.json").read_text(encoding="utf-8"))
    environment = Environment(
        loader=FileSystemLoader(root), trim_blocks=True, lstrip_blocks=True
    )
    rendered = environment.get_template("README.md.jinja2").render(plugins=plugins)

    (root / "README.md").write_text(rendered, encoding="utf-8")


async def validate_submission(input_path: Path) -> None:
    """下载投稿指定提交，并试加载插件或渲染模板。"""
    import aiohttp
    from dotenv import dotenv_values
    from muika.core.state import MuikaState
    from muika.template.model import PromptTemplatesData

    try:
        from muika.plugin.market.catalog import (
            Entry,
            download_archive,
            find_plugin_entry,
            module_stem,
            relative_entry,
            resolve_source,
            unpack_archive,
        )
        from muika.plugin.market.dependencies import install_dependencies, run_python
    except ModuleNotFoundError as exc:
        if not (exc.name or "").startswith("muika.plugin.market"):
            raise
        raise RuntimeError("最新 MAS 正式版尚未包含插件索引检查模块。") from exc

    request = json.loads(input_path.read_text(encoding="utf-8"))
    record = request["record"]
    fields = {
        **record,
        "id": request["id"],
        "repository": record["repo"].removeprefix("https://github.com/"),
    }
    if record["module"]:
        fields["entry"] = record["module"]

    entry = Entry.from_dict(fields)
    if entry.withdrawn:
        print("MAS_CHECK=withdrawn")
        return

    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=90)
    ) as session:
        _, sha = await resolve_source(session, entry)
        archive = await download_archive(session, entry.repository, sha)

    with TemporaryDirectory(prefix="mas-submission-") as temporary:
        work = Path(temporary)
        source = unpack_archive(archive, work / "source")

        if entry.kind == "template":
            assert entry.entry is not None
            template_path = source.joinpath(*relative_entry(entry.entry).parts)
            if not template_path.is_file():
                raise ValueError(f"未找到模板文件 {entry.entry}。")

            environment = Environment(loader=FileSystemLoader(source), autoescape=True)
            template = environment.get_template(entry.entry)

            for first_session in (True, False):
                context = PromptTemplatesData(
                    event_type="session_bootstrap",
                    state=MuikaState(),
                    is_chat=True,
                    is_first_session=first_session,
                )
                template.render(context.model_dump())

        else:
            plugin = find_plugin_entry(source, entry)
            await install_dependencies(source, work)

            name = module_stem(entry.id)
            candidate = work / (f"{name}.py" if plugin.is_file() else name)
            plugin.rename(candidate)

            config = work / ".env"
            config.write_text(request["config"], encoding="utf-8")
            public_values = {
                key: value
                for key, value in dotenv_values(config).items()
                if value is not None
            }
            environment = {
                **os.environ,
                **public_values,
                "DATA_DIR": str(work / "data"),
            }

            status, output = await run_python(
                "-m",
                "muika.plugin.market.check",
                f"plugins.{name}",
                str(candidate),
                cwd=work,
                env=environment,
                timeout=60,
            )
            print(output, end="")
            if status or "MAS_MARKET_PROBE_OK" not in output.splitlines():
                raise RuntimeError(f"MAS 探针退出码 {status}。")

    print(f"MAS_CHECK={sha}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--check", type=Path)
    operation.add_argument("--render", type=Path)
    args = parser.parse_args()

    if args.check:
        asyncio.run(validate_submission(args.check))
    else:
        render_readme(args.render)
