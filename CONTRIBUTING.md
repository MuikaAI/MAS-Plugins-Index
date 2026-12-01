# 插件贡献指南(Beta)

首先非常感谢您为 MAS 贡献插件⭐本指南旨在指导您如何科学规范地提交插件

## 前提条件

- 插件依赖中需要加入 MAS 并指定版本号区间以避免版本兼容性问题
- 插件的入口模块需要提供 `metadata`（`muika.plugin.models.PluginMetadata`）才能通过工作流审核
- **不需要**发布到 PyPI。MAS 直接从 GitHub 检出源码归档，如需保证版本稳定性，建议另开一个开发分支并使用稳定 Release

## 提交条目

提交 [Issue 表单](https://github.com/MuikaAI/MAS-Plugins-Index/issues/new/choose)：

- **发布插件**：新增插件或人格模板。填写 owner/repo、描述、类型和发行方式
- **更新条目**：修改已收录条目的描述、仓库、类型、发行方式或入口
- **下架条目**：从索引移除条目，或恢复已下架的条目

提交后工作流会自动在隔离环境中检查插件加载或模板渲染，通过后由 MuiceAI Bot 创建 Pull Request。Issue 会按类型打上 `Plugin` / `Template` 标签，按动作打上 `Add` / `Update` / `Withdraw` 标签。

> [!TIP]
>
> 若检查未通过或信息有误，不必关闭当前 Issue。修正后在该 Issue 线程中回复 `/retest` 即可重新检查。

MAS 维护团队 (@MuikaAI/bot) 和一些插件开发者会初步检查插件代码，帮助减少该插件的问题。

## 发行方式

- **release**：跟随仓库的最新稳定 Release，适合有正式发版流程的项目
- **branch**：跟随指定分支的最新提交，适合没有 Release 的项目

日常发版只需要在上游发布 Release 或推送分支，不需要回到索引仓库更新条目。
