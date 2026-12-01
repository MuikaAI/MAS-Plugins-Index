"""在隔离环境用最新 MAS 正式版验证投稿。"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import aiohttp
from dotenv import dotenv_values
from jinja2 import Environment, FileSystemLoader
from muika.core.state import MuikaState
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
from muika.template.model import PromptTemplatesData


async def check(submission: Path) -> None:
    data = json.loads(submission.read_text(encoding="utf-8"))
    entry = Entry.from_dict(data["entry"])
    if entry.withdrawn:
        print("MAS_CHECK_WITHDRAWAL")
        return
    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=90), trust_env=True
    ) as session:
        _, sha = await resolve_source(session, entry)
        payload = await download_archive(session, entry.repository, sha)
    with TemporaryDirectory(prefix="mas-submission-") as directory:
        work = Path(directory)
        source = unpack_archive(payload, work / "source")
        env_file = work / ".env"
        env_file.write_text(data["config"], encoding="utf-8")
        if entry.kind == "template":
            assert entry.entry is not None
            template_path = source.joinpath(*relative_entry(entry.entry).parts)
            if not template_path.is_file() or template_path.suffix not in {
                ".j2",
                ".jinja2",
            }:
                raise ValueError("未找到 Jinja2 人格模板。")
            loader = FileSystemLoader(source)
            template = Environment(loader=loader, autoescape=True).get_template(
                entry.entry
            )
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
            public_config = {
                key: value
                for key, value in dotenv_values(env_file).items()
                if value is not None
            }
            env = {**os.environ, **public_config, "DATA_DIR": str(work / "data")}
            status, output = await run_python(
                "-m",
                "muika.plugin.market.check",
                f"plugins.{name}",
                str(candidate),
                cwd=work,
                env=env,
                timeout=60,
            )
            print(output, end="")
            if status or "MAS_MARKET_PROBE_OK" not in output.splitlines():
                raise RuntimeError(f"MAS 探针退出码 {status}")
    print(f"MAS_CHECK_COMMIT={sha}", flush=True)


if __name__ == "__main__":
    asyncio.run(check(Path(sys.argv[1])))
