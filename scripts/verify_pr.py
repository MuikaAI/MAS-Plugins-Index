"""检查投稿 PR 关联的 Issue 是否在检查后有变化。"""

import json
import os
import re
import subprocess
from pathlib import Path

from index import issue_digest

event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
pull = event["pull_request"]
marker = re.search(
    r"<!-- mas-submission:([0-9]+):([0-9a-f]{64}) -->", pull["body"] or ""
)
if marker is None or pull["head"]["ref"] != f"submission/issue-{marker[1]}":
    raise SystemExit("投稿 PR 缺少当前 Issue 检查记录。")
path = f"repos/{os.environ['GITHUB_REPOSITORY']}/issues/{marker[1]}"
issue = json.loads(subprocess.check_output(["gh", "api", path], encoding="utf-8"))
if issue["state"] != "open" or issue_digest(issue) != marker[2]:
    raise SystemExit("Issue 在检查后发生变化，或已关闭。请重新运行投稿检查。")
