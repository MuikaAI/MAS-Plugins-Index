"""使用 MAS 正式版检查投稿，或用原模板生成 README。"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from jinja2 import Environment, FileSystemLoader

MAS_PACKAGE = "muika-after-story"
LOAD_SUCCESS = "MAS_PLUGIN_LOADED"


def render_readme(root: Path) -> None:
    """按条目类型分表生成 README。"""
    entries = json.loads((root / "plugins.json").read_text(encoding="utf-8"))
    groups: dict[str, dict[str, dict]] = {"plugin": {}, "template": {}}
    for name, entry in entries.items():
        if entry.get("withdrawn"):
            continue
        kind = "template" if entry.get("kind") == "template" else "plugin"
        groups[kind][name] = entry

    environment = Environment(loader=FileSystemLoader(root), trim_blocks=True, lstrip_blocks=True)
    rendered = environment.get_template("README.md.jinja2").render(
        plugins=groups["plugin"],
        templates=groups["template"],
    )

    (root / "README.md").write_text(rendered, encoding="utf-8")


def checkout_submission(repo: str, source: str, branch: str | None, checkout: Path) -> str:
    """检出投稿指定的分支或最新正式 Release，返回实际检查的提交。"""
    match = re.fullmatch(r"https://github\.com/([a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+)", repo)
    if match is None or match[1].split("/", 1)[1] in {".", ".."}:
        raise ValueError(f"无效的 GitHub 项目链接 {repo}。")

    if source == "release":
        endpoint = f"https://api.github.com/repos/{match[1]}/releases/latest"
        request = Request(
            endpoint, headers={"User-Agent": "MAS-Plugins-Index", "Accept": "application/vnd.github+json"}
        )
        with urlopen(request, timeout=30) as response:
            tag = json.load(response)["tag_name"]
        ref = f"refs/tags/{tag}"
    elif source == "branch" and branch:
        ref = f"refs/heads/{branch}"
    else:
        raise ValueError("请指定正式 Release 或具体分支。")

    git = ["git", "-C", str(checkout)]
    checkout.mkdir()
    subprocess.run([*git, "init", "--quiet"], check=True, timeout=30)
    subprocess.run([*git, "fetch", "--quiet", "--depth", "1", "--", repo, ref], check=True, timeout=90)
    subprocess.run([*git, "checkout", "--quiet", "--detach", "FETCH_HEAD"], check=True, timeout=60)
    return subprocess.check_output([*git, "rev-parse", "HEAD"], text=True, timeout=30).strip()


def install_dependencies(source: Path, work: Path) -> None:
    """安装试加载所需的依赖，并用正式版约束保护 MAS 本体。"""
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    manifest = source / "pyproject.toml"
    requirements_file = source / "requirements.txt"
    project = tomllib.loads(manifest.read_text(encoding="utf-8")).get("project", {}) if manifest.is_file() else {}
    if not isinstance(project, dict):
        raise ValueError("pyproject.toml 的 project 必须是一个表。")

    if "dependencies" in project:
        declarations = project["dependencies"]
    elif requirements_file.is_file():
        lines = requirements_file.read_text(encoding="utf-8-sig").splitlines()
        declarations = [line.split(" #", 1)[0].strip() for line in lines]
        declarations = [line for line in declarations if line and not line.startswith("#")]
    elif "dependencies" in project.get("dynamic", []):
        raise ValueError("请在 project.dependencies 或 requirements.txt 中提供插件运行依赖。")
    else:
        return

    if not isinstance(declarations, list) or any(not isinstance(value, str) for value in declarations):
        raise ValueError("插件运行依赖必须是依赖声明字符串。")

    installed_mas = version(MAS_PACKAGE)
    packages = []
    for declaration in declarations:
        requirement = Requirement(declaration)
        if requirement.marker is not None and not requirement.marker.evaluate({"extra": ""}):
            continue
        if requirement.url:
            raise ValueError(f"请使用软件包索引中的依赖声明 {requirement.name}。")

        if canonicalize_name(requirement.name) == MAS_PACKAGE:
            if not requirement.specifier.contains(installed_mas, prereleases=True):
                raise ValueError(f"插件要求 {requirement}，当前 MAS 正式版为 {installed_mas}。")
        else:
            packages.append(str(requirement))

    if packages:
        constraints = work / "mas-constraints.txt"
        constraints.write_text(f"{MAS_PACKAGE}=={installed_mas}\n", encoding="utf-8")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-input", "--constraint", str(constraints), *packages],
            cwd=work,
            check=True,
            timeout=300,
        )


def load_submission(source: Path, module: str, config: str, work: Path) -> None:
    """在独立进程内调用 MAS 正式版的公开加载入口。"""
    from dotenv import dotenv_values

    if module:
        path = source / module
        if path.name == "__init__.py":
            path = path.parent
        elif not path.exists() and not path.suffix:
            path = path.with_suffix(".py")
    elif (source / "__init__.py").is_file():
        path = source
    else:
        raise ValueError("请填写插件模块名，或在项目根目录提供 __init__.py。")

    path = path.resolve()
    if not path.is_relative_to(source):
        raise ValueError(f"插件入口超出项目目录 {module}。")
    package = path.is_dir() and (path / "__init__.py").is_file()
    single_file = path.is_file() and path.suffix == ".py"
    if not (package or single_file):
        raise ValueError(f"找不到可加载的插件入口 {module or source.name}。请核对项目链接和插件模块名。")

    install_dependencies(source, work)

    plugins = work / "plugins"
    plugins.mkdir()
    target = plugins / ("submission" if package else "submission.py")
    if package:
        shutil.copytree(path, target, ignore=shutil.ignore_patterns(".git"))
    else:
        shutil.copyfile(path, target)

    config_path = work / ".env"
    config_path.write_text(config, encoding="utf-8")
    public_config = {key: value for key, value in dotenv_values(config_path).items() if value is not None}
    environment = {**os.environ, **public_config, "DATA_DIR": str(work / "data")}

    command = (
        "from muika.plugin import load_plugin\n"
        "load_plugin('plugins.submission')\n"
        f"print({LOAD_SUCCESS!r})"
    )
    result = subprocess.run(
        [sys.executable, "-c", command],
        cwd=work,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    print(result.stdout, end="")
    if result.returncode or LOAD_SUCCESS not in result.stdout.splitlines():
        raise RuntimeError(f"MAS 插件加载未完成，进程退出码 {result.returncode}。")


def validate_template(source: Path, module: str) -> None:
    """用首次会话和恢复会话的样例渲染人格模板。"""
    from muika.core.state import MuikaState
    from muika.template import PromptTemplatesData

    path = (source / module).resolve()
    if not path.is_relative_to(source) or not path.is_file():
        raise ValueError(f"项目内没有模板文件 {module}。")

    environment = Environment(loader=FileSystemLoader(source), autoescape=True)
    template = environment.get_template(module)
    for first_session in (True, False):
        context = PromptTemplatesData(
            event_type="session_bootstrap",
            state=MuikaState(),
            is_chat=True,
            is_first_session=first_session,
        )
        template.render(context.model_dump())


def validate_submission(input_path: Path) -> None:
    """检出投稿内容，并执行插件加载或模板渲染检查。"""
    request = json.loads(input_path.read_text(encoding="utf-8"))
    record = request["record"]
    if record.get("withdrawn"):
        print("MAS_CHECK=withdrawn")
        return

    with TemporaryDirectory(prefix="mas-submission-") as temporary:
        work = Path(temporary)
        checkout = work / "source"
        sha = checkout_submission(record["repo"], record["source"], record.get("branch"), checkout)

        if record["kind"] == "template":
            validate_template(checkout, record["module"])
        else:
            module = record["module"]
            if not module and not (checkout / "__init__.py").is_file():
                repository_name = record["repo"].rsplit("/", 1)[-1]
                module = repository_name.lower().replace("-", "_")
            load_submission(checkout, module, request["config"], work)

    print(f"MAS_CHECK={sha}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--check", type=Path)
    operation.add_argument("--render", type=Path)
    args = parser.parse_args()

    if args.check:
        validate_submission(args.check)
    else:
        render_readme(args.render)
