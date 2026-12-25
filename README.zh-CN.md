<a id="readme-top"></a>

<div align="center">

<!-- logo-family -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/logo-dark.svg">
  <img src="docs/assets/brand/logo.svg" alt="anywhere-agents" width="340">
</picture>

# Claude Code 和 Codex 共用一套 Harness

</div>

> [!IMPORTANT]
> **高度个性化（Highly personalized）。** 这是 [Yue Zhao](https://yzhao062.github.io) 在南加州大学日常使用的工作流，包含他的写作规则、Shell 权限、模型选择和审查流程。**即使只在测试仓库中应用，也会修改你主目录下的设置。** 运行前请先[检查默认设置](#应用前先检查)。

<div align="center">

[![PyPI](https://img.shields.io/pypi/v/anywhere-agents?color=8b2635&label=PyPI)](https://pypi.org/project/anywhere-agents/)
[![npm](https://img.shields.io/npm/v/anywhere-agents?color=8b2635&label=npm)](https://www.npmjs.com/package/anywhere-agents)
[![License](https://img.shields.io/badge/License-Apache_2.0-8b2635.svg)](LICENSE)
[![CI](https://github.com/yzhao062/anywhere-agents/actions/workflows/validate.yml/badge.svg)](https://github.com/yzhao062/anywhere-agents/actions/workflows/validate.yml)
[![GitHub stars](https://img.shields.io/github/stars/yzhao062/anywhere-agents?style=social&cacheSeconds=300)](https://github.com/yzhao062/anywhere-agents)

**[English](README.md) · 中文** · [安装](#安装) · [试做一个任务](#试做一个任务) · [自定义](#自定义) · [文档](https://anywhere-agents.readthedocs.io/en/latest/)

</div>

切换智能体时，项目规则保持不变。Claude Code 和 Codex 都能主导任务，根据你要的交付物选择技能，并请对方独立审查结果。

![示例：Claude Code 修复了处理空列表时的错误。Codex 对照项目规则检查暂存的改动，发现缺少回归测试，要求补上。](docs/hero.png)

## 应用前先检查

在项目根目录用 [pipx](https://pipx.pypa.io/) 预览启动器会执行的操作。

```bash
pipx run anywhere-agents --dry-run
```

这条命令只打印初始化脚本的下载地址、保存位置和执行命令，**不会**列出文件改动。pipx 可能会下载命令行工具（CLI）。实际应用时，启动器会从 `main` 分支获取脚本，因此即使固定了启动器版本，规则和技能仍可能更新。

| 检查项 | 会有哪些变化 |
|---|---|
| [项目文件](https://anywhere-agents.readthedocs.io/en/latest/install/#project-files) | 初始化脚本会替换 `AGENTS.md`。请先备份现有文件，把自己的指令移到 `AGENTS.local.md`，并检查[项目权限](.claude/settings.json)。 |
| [用户设置](user/settings.json) | Claude Code 的默认配置允许 `Bash(*)` 和 `PowerShell(*)`，会安装钩子和状态栏，也可能替换已有的钩子列表。这些设置会影响其他项目。 |
| [模型](user/agent-models.json) | 初始化脚本会设置 Claude Code 的默认值，也能同步 Codex 和 Antigravity 的设置。Claude 的顾问模型可读取对话，可能额外消耗额度或点数。 |
| [本机改动及控制选项](https://anywhere-agents.readthedocs.io/en/latest/install/#user-settings-and-permissions) | 请按需备份 `~/.claude/`、`~/.claude.json`、`~/.codex/` 和 `~/.gemini/antigravity-cli/settings.json`。初始化脚本可能会更改自动更新设置，更新通过 npm 全局安装的 Codex 和已有的 Grok CLI。 |

如需隔离试用，请使用临时账户或虚拟机。只想用某个技能，可以先检查依赖，再单独复制该技能。如果要修改跨项目共用的权限，请在首次应用前[先 Fork 再自定义](#先-fork-再自定义)。

## 安装

准备好 Git 2.25 或更高版本、Python 3.9 或更高版本和 PyYAML。macOS 或 Linux 用户使用 Bash，Windows 用户使用 PowerShell。请另行安装并登录你要使用的智能体。以下命令在目标项目根目录运行，请勿在 `anywhere-agents` 源码仓库中运行。

```bash
pipx install anywhere-agents
anywhere-agents
anywhere-agents pack verify
```

三条命令依次安装 Python CLI、应用配置、检查部署结果。首次按默认设置安装后，应能看到 `agent-style` 和 `aa-core-skills`。`pack list` 显示用户配置和项目配置中明确选择的包，即使两个默认包都已安装，列表也可能为空。

检查最新的 `.agent-config/last-run.json`，确认 `completed: true` 和 `last_phase: finalize`，然后查看 CLI 的最终输出。Shell 脚本执行完后，Python 启动器还会根据配置核对和同步已部署的包。

**首次启动 Codex 前**，在 `~/.codex/config.toml` 顶层设置 `project_doc_max_bytes = 262144`，因为合并后的规则可能超过默认的 32 KiB。Bash 安装脚本可在已有的 Codex 配置目录中注册[防护钩子](https://anywhere-agents.readthedocs.io/en/latest/guard-hook/)，请检查命令后再决定是否信任。PowerShell 安装脚本不会注册该钩子。推送和发布时，Claude Code 可以通过钩子请求确认，[Codex](https://anywhere-agents.readthedocs.io/en/latest/codex/) 则依赖对话中的批准。

重新开启智能体会话。如果缺少预期的技能，请[查看会话启动信息](https://anywhere-agents.readthedocs.io/en/latest/session-banner/)。

<details>
<summary>其他启动方式、刷新和卸载</summary>

单次运行可用 `pipx run anywhere-agents`，也可以用 `uv tool install anywhere-agents` 安装 CLI。使用 Node.js 14 或更高版本时，先用 `npx anywhere-agents --dry-run` 预览 Shell 脚本的执行方式，再用 `npx anywhere-agents` 执行。管理配置包和卸载时需要 Python CLI。环境要求、直接运行脚本的方法和故障排查见[安装指南](https://anywhere-agents.readthedocs.io/en/latest/install/)。

Claude Code 通过 SessionStart 钩子刷新已配置的项目。Codex 按 `AGENTS.md` 中的指令操作。运行 `anywhere-agents` 可手动刷新。升级软件包会更新启动器，初始化脚本则从配置的上游获取内容，默认上游是本仓库。

运行 `anywhere-agents uninstall --all` 前，请先了解[卸载范围](https://anywhere-agents.readthedocs.io/en/latest/install/#uninstalling)。删除部署记录中的文件无法还原所有旧设置和权限。

</details>

## 试做一个任务

把下面这条约定写进 `AGENTS.local.md`，要求每次修复错误都补一项回归测试。下次刷新时，这条约定会保留。

```markdown
For every bug fix, add a regression test.
```

让任意一个智能体修复一个错误。改好后，运行 `git diff --cached`，确认要审查的文件都已暂存。在 Claude Code 中用 `/vet`，或在 Codex 中用 `$implement-review` 请求审查。默认情况下，你需要把准备好的提示词转交给另一个智能体。例如，代码改成对空列表返回 `None` 后，审查方可以指出还需要专门验证这个返回值的测试。

### 选择审查方

主导任务的智能体负责核实审查意见、修改并再次送审，直到没有需要继续修正的问题。你也可以在动手实现前先请对方审查方案。

| 主导方 | 默认审查方 | 使用 `auto both` | 使用 `auto all` |
|---|---|---|---|
| Claude Code | Codex | Codex 和 Agy | Codex、Agy 和 Grok |
| Codex | Claude Code | Claude Code 和 Agy | Claude Code、Agy 和 Grok |

例如，`/vet auto both` 或 `$implement-review auto both` 会启动两个独立审查方。Agy 通过 Antigravity CLI 调用 Gemini。请先安装各审查方的 CLI 并完成身份验证。你可以更改[默认审查方式和审查方](https://anywhere-agents.readthedocs.io/en/latest/skills/implement-review/)。

**自动审查前请核对访问权限。** 审查方可以在无人确认的情况下执行 Shell 命令，并消耗付费额度。Codex 在当前工作区运行。Claude Code、Agy 和 Grok 可以看到整个 Git 索引的快照，包括本次改动之外的已跟踪文件。快照不会限制对本机的访问。请只向各审查方提供其有权查看的材料。

### 拆分独立任务

使用 `/prun` 或 `$prun` 分派独立任务。例如，可以同时启动多个 Agy 分组核对资料，另一家负责复核有争议的结论。如果没有额外授权，未指定执行方时只使用 Agy。显式指定执行方会替换默认组合，例如 `/prun agy claude`。如需自动分派，请在个人指令中写明允许使用的账户、工具和材料。主导方核对并整合结果。[执行子任务的智能体](https://anywhere-agents.readthedocs.io/en/latest/skills/prun/)不计入独立审查方。

## 内置技能

默认配置包 `agent-style` 提供写作规则，`aa-core-skills` 提供下列技能。路由器会根据你要执行的操作、预期交付物和项目指令选择技能。

| 想做的事 | 技能 |
|---|---|
| 选择工作流，包括未在路由表中登记的本地技能 | [`my-router`](https://anywhere-agents.readthedocs.io/en/latest/skills/my-router/) |
| 审查方案或已暂存的改动 | [`implement-review`](https://anywhere-agents.readthedocs.io/en/latest/skills/implement-review/) |
| 拆分可独立完成的调研或编辑任务 | [`prun`](https://anywhere-agents.readthedocs.io/en/latest/skills/prun/) |
| 检查某个角色使用的模型和推理强度 | [`agent-models`](https://anywhere-agents.readthedocs.io/en/latest/skills/agent-models/) |
| 根据数据绘制消融实验图，并提供绘图代码 | [`programmatic-figure`](https://anywhere-agents.readthedocs.io/en/latest/skills/programmatic-figure/) |
| 制作可编辑的 PowerPoint 图示，使用桌面版 PowerPoint 验证 | [`editable-figure`](https://anywhere-agents.readthedocs.io/en/latest/skills/editable-figure/) |
| 截取 HTML 原型图或绘制 TikZ 图 | [`ci-mockup-figure`](https://anywhere-agents.readthedocs.io/en/latest/skills/ci-mockup-figure/) |
| 调整 README 的结构、徽章和配图 | [`readme-polish`](https://anywhere-agents.readthedocs.io/en/latest/skills/readme-polish/) |

## 自定义

| 要改什么 | 在哪里改 |
|---|---|
| 项目约定 | `AGENTS.local.md` |
| 技能或路由例外 | 在 `skills/<name>/SKILL.md` 中定义技能，按需在 `routing-table.local.md` 或 `AGENTS.local.md` 的 `## Routing` 一节中补充路由规则 |
| 团队共用的配置包 | `agent-config.yaml` 中的 `packs:` |
| 仅用于当前工作区的配置包 | `agent-config.local.yaml` |
| 跨项目共用的权限、钩子和默认模型 | 自己 Fork 的仓库中的[用户设置](user/settings.json)和[模型注册表](user/agent-models.json) |

### 用命令行管理配置包

规则包会添加指令。主动型配置包还可以安装可执行技能、命令、钩子或权限。添加前请先检查来源。[agent-pack 示例](https://github.com/yzhao062/agent-pack)包含维护者的个人资料和学术工作流，你可以 Fork 后改成自己的版本。

```bash
anywhere-agents pack list
anywhere-agents pack list --drift
anywhere-agents pack verify
```

运行 `anywhere-agents pack add --help` 查看如何指定配置包和版本。添加包含多个包的仓库时，若不指定 `--pack`，可能会安装其中所有包。CLI 会保存用户的选择，也可能更新当前项目。应用前请查看[更新策略](https://anywhere-agents.readthedocs.io/en/latest/rule-pack-composition/)。即使策略名是 `prompt`，也可能直接应用更新，不会停下来等待确认。

### 先 Fork 再自定义

如需修改共用配置，请先 Fork 本仓库，在自己的副本中修改默认值。按照[初始化说明](https://anywhere-agents.readthedocs.io/en/latest/install/#raw-shell)操作时，请换用自己仓库里的脚本地址。首次运行脚本时传入 `OWNER/REPO`，拉取后检查 `.agent-config/upstream`。项目专用的内容请写在生成文件之外。

<details>
<summary>文件说明、相关项目和支持范围</summary>

[文件指南](https://anywhere-agents.readthedocs.io/en/latest/agents-md/)介绍了初始化脚本如何生成 `AGENTS.md`、`CLAUDE.md` 和 `agents/codex.md`。默认的 [agent-style](https://github.com/yzhao062/agent-style) 配置包由独立项目维护。其他工具也可以读取 `AGENTS.md`，本项目测试的是由 Claude Code 和 Codex 分别主导任务的流程。

Yue Zhao 在南加州大学（USC）的研究和软件开发中使用这套配置，包括 [PyOD](https://github.com/yzhao062/pyod) 的开发。有关支持范围，请参阅[贡献指南](CONTRIBUTING.md)。已发布和未发布的改动见[更新日志](CHANGELOG.md)。

</details>

## 许可证

[Apache 2.0](LICENSE) · [返回顶部](#readme-top)
