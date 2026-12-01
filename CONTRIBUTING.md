# 投稿 MAS 插件或人格模板

1. 把项目发布到公开 GitHub 仓库。插件使用 MAS 的插件接口，在入口定义 `metadata = PluginMetadata(...)`。在 README 写明配置、使用方式，以及浏览器或外部服务的准备步骤。
2. 选择稳定 Release 或指定分支。运行需要的文件应包含在对应提交中。MAS 优先读取 `pyproject.toml` 中的 `[project].dependencies`。该字段缺失时读取根目录 `requirements.txt`。依赖使用标准 Python 依赖声明。
3. 使用 [新增条目表单](https://github.com/MuikaAI/MAS-Plugins-Index/issues/new/choose) 投稿。人格模板填写 Jinja2 文件路径。插件只有偏离目录约定时才填写入口。需要预配置才能加载时，在测试配置栏填写可公开的键值。
4. 等待 CI 检查最新 MAS 正式版。失败时根据 Issue 和日志修正，然后回复 `/retest`。通过后机器人创建 PR，维护者审查合并。

日常发布只需更新 Release 或指定分支。变更仓库、发行方式、分支或入口时使用「变更索引条目」表单。收录对应项目，测试提交记录留在审查线程。

## 部署检查

- 启用 Issues 与 Actions。安装用于投稿的 GitHub App，授予本仓库 Contents 和 Pull requests 的写权限。设置 `APP_ID` 和 `APP_PRIVATE_KEY` 仓库 Secrets。
- 在 `MAS_MARKET_TOOLING_REF` 仓库变量中指定可信 MAS 提交，且该提交包含 `muika/plugin/market`。检查工作流固定使用该提交的安装规则，加载与模板渲染来自最新 MAS 正式发行版。
- 对 `main` 配置必需的 `validate` 检查和维护者审批。投稿合并后，Actions 将目录和索引发布到 `index` 分支。
