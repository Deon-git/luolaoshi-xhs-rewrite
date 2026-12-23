# 罗老师小红书二创

> 小红书图文笔记二创技能（Agent Skill）：解析公开笔记 → 图生图重绘 → 存入创作者中心草稿箱（只存草稿，不发布）。

作者：**罗老师** ｜ 版本：1.2.0 ｜ 适用：WorkBuddy / Codex / Claude Code 等支持 `SKILL.md` 的 Agent

## 这个技能做什么

给它一条公开的小红书图文笔记链接，它会：

1. 用你本机已登录的 Chrome 解析笔记原文与配图（不碰你的日常浏览器 profile）
2. 按笔记类型现选画风，调用内置 ImageGen（混元）重绘配图
3. 按八步结构改写文案，生成标题备选
4. 把图文写进**你自己账号**的小红书创作者中心草稿箱，由你确认后手动发布

铁律：只用本机 Chrome（CDP 9222）、只用内置 ImageGen、**只存草稿不发布**。

## 安装

### 方式一：导入技能包（推荐）

1. 在 [Releases](../../releases) 下载 `luolaoshi-xhs-rewrite-v1.2.0.zip`
2. 打开 WorkBuddy → 技能中心 → 上传/导入，选择该 zip
3. 新建会话即可触发

### 方式二：克隆到技能目录

```bash
git clone https://github.com/Deon-git/luolaoshi-xhs-rewrite.git
# 把整个文件夹放到你的技能目录，例如 WorkBuddy：
#   %USERPROFILE%\.workbuddy\skills\luolaoshi-xhs-rewrite
```

### 方式三：对话安装

把本仓库地址发给你的 Agent，让它按 `SKILL.md` 安装到技能目录。

## 前置条件

- Windows / macOS，本机已装 Chrome 与 Python 3.10+
- 已登录小红书创作者中心（按技能内 `scripts/start_chrome_debug.bat` 启动独立 Chrome 窗口扫码，**窗口不要关**）
- 生图使用 WorkBuddy 内置 ImageGen（混元），无需额外 API Key

## 快速开始

```bash
cd "<技能根目录>"
bash scripts/bootstrap.sh            # 建 .venv 并安装依赖
bash scripts/xhs.sh --preflight      # 预检 6 步（含登录态）
bash scripts/xhs.sh --note-url "<笔记链接>"   # 第一段：解析 + 改写 + 生图
bash scripts/xhs.sh --resume-run "outputs/<时间戳>"  # 第二段：存草稿
```

完整流程、参数与排错见 [`SKILL.md`](./SKILL.md)。

## 目录结构

```
SKILL.md                 技能说明（Agent 读取的入口）
main.py                  CLI 入口
prompts/                 改写与重绘提示词模板
scripts/                 引导、预检、监控、一键包装脚本
xhs_auto/                解析、改写、生图、草稿、隐私/水印处理
.env.example             运行配置示例
```

## 免责声明

本技能仅用于个人学习与创作辅助，重绘与改写后的内容版权与合规责任由使用者自行承担；请遵守小红书社区规范，勿搬运侵权内容。

## 许可证

MIT License。基于 `xhs-note-auto-workflow`（MIT）改造，原版权声明见 [LICENSE](./LICENSE)。
