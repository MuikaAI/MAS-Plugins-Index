"""将 CI 原始输出作为文本回传到 Issue。"""

import html
import os
import sys
from pathlib import Path

print("检查未通过。修正问题后，在本 Issue 回复 `/retest`。\n")
repository = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"
print(f"[完整工作流日志]({repository}/actions/runs/{os.environ['GITHUB_RUN_ID']})")
log = Path(sys.argv[1])
if log.is_file():
    output = log.read_text(encoding="utf-8", errors="replace")[-8_000:]
    print(f"\n<pre>{html.escape(output)}</pre>")
