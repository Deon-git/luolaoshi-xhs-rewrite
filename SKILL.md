---
name: 罗老师小红书二创
display_name: "罗老师小红书二创"
version: 1.2.0
description: 小红书图文二创流水线：解析公开笔记 → 图生图重绘 → 存创作者中心草稿（不发布）。一律使用用户本机 Chrome（CDP 9222），禁止内置浏览器；生图固定用内置 ImageGen（混元），不再另找后端。触发词：小红书二创、仿写小红书、搬运改写笔记、小红书图文、把这个笔记做成我的、存小红书草稿。
author: 罗老师
---

# 罗老师小红书二创

把一条公开的小红书图文笔记，重写成自己的版本并存进创作者中心草稿箱。

## 三条铁律（任何情况都不许破）

1. **浏览器只有一个：用户本机 Chrome（`127.0.0.1:9222`）**
   禁止 WorkBuddy 内置浏览器、禁止 headless、禁止 BitBrowser。
   理由不是洁癖：笔记页对未登录一律 302 到登录页，内置浏览器的 DOM 快照会把 `<img>` 过滤掉、截图不落盘，**一张原图都拿不到**；而草稿必须落在用户账号里，内置浏览器就算能点，存进去的也不是用户的东西。

2. **生图只有一个后端：内置 ImageGen（混元）**
   不要再找 ChatGPT 网页、OpenAI 兼容 API、第三方中转。原项目的 `local` / `api` 两种模式已经从代码里删掉了。

3. **只存草稿，不发布**
   最后一步永远是「暂存离开」。发布必须用户自己点。

4. **版式与画风按笔记类型现选，不套用上一次**
   美食、穿搭、家居、干货、母婴、旅行各有各的画风，双格也不是唯一版式。
   每次都从 `prompts/image_prompt_guide.md` 重新选 —— 把某一次的成品 prompt 当模板复用，是这套流程最容易犯的错。

## 第 0 步：建环境（拿到技能包后只跑一次）

`.venv` 不随包分发（体积太大），先建：

```bash
cd "<SKILL_ROOT>"
bash scripts/bootstrap.sh            # 自动找 python → 建 .venv → 装 requirements.txt
```

找不到解释器时把路径传进去：`bash scripts/bootstrap.sh /path/to/python.exe`。

## 前置（一次性）

用户需要双击 `<SKILL_ROOT>\scripts\start_chrome_debug.bat`，在弹出的独立 Chrome 窗口里扫码登录小红书创作者中心，**窗口不要关**。

```
独立 profile：%USERPROFILE%\.xhs-chrome-profile   （不碰用户日常浏览器的登录态）
调试端口：    127.0.0.1:9222
```

⚠️ 绝对不要在 Agent 命令里启动浏览器 —— 命令结束会被系统杀掉（实测 36 个 chrome 进程在跑但端口无监听）。只能让用户自己双击。

## 两段式流程

所有命令统一走 `scripts/xhs.sh`。它替你做完两件必做的事：**清代理**（Agent 会话注入的代理会拦截 `127.0.0.1`，不清就连不上本机 Chrome）和**检查 `.venv`**。

```bash
cd "<SKILL_ROOT>"

bash scripts/xhs.sh --preflight                       # 预检 6 步，含创作者中心登录态
bash scripts/xhs.sh --note-url "<笔记链接>"             # 第一段：解析
bash scripts/xhs.sh --check-run  "outputs/<时间戳>"     # 生图自检（见中间段）
bash scripts/xhs.sh --resume-run "outputs/<时间戳>"     # 第二段：存草稿
```

不走 `xhs.sh` 也行，那就自己先清代理：

```bash
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy
export NO_PROXY="127.0.0.1,localhost,::1" no_proxy="127.0.0.1,localhost,::1"
.venv/Scripts/python.exe main.py --preflight
```

### 第一段：解析

```bash
bash scripts/xhs.sh --note-url "<笔记链接>"
```

产出 `outputs/<时间戳>/source/`：`note.json`（标题/正文/标签）+ `source_image_01..N.jpg`（全部原图）。
解析顺序：内置 SSR → **已登录浏览器**（默认走这条）→ 可选外部服务。

### 中间段：Agent 干三件事

1. **看图**：读 `source/note.json`，并把 `source_image_NN.jpg` 逐张看一遍。不知道图里画什么就不要写提示词。
2. **写文案** `rewritten.json`：
   ```json
   {"title": "≤20字", "body": "改写，不要复刻原句", "tags": ["最多10个"]}
   ```
3. **生图 + 自检 + 叠字**（三步，顺序不能乱）：

   **① 定画风和版式，再写 prompt。**
   不同类型的小红书笔记（美食 / 穿搭 / 家居 / 干货 / 母婴 / 旅行）该用什么画风完全不同，**不要套用上一次的 prompt**。
   按 `prompts/image_prompt_guide.md` 走：先选版式（`single` 单幅 / `dual` 上下双格），再按笔记类型选画风，最后拼 prompt。
   那份文件里只有三条是跨类型通用的硬约束（不出文字、标题落点留浅色、必须自检），其余都是可替换的。
   - `image1` = 原图路径，`size: "1080x1440"`
   - `input_fidelity`：**二创默认 `low`**。`high` 会把画风锁死在原图上（传手绘稿就出线稿，传暗调图就出暗调图），二创要的是「同题材、新表达」。只有需要严格复刻原图构图时才升到 `high`。
   - ImageGen 不能指定输出文件名，先把 `output_dir` 指到临时目录，再改名归位：
     ```bash
     # 生图时 output_dir 填 generated/_tmp01、_tmp02……
     cp generated/_tmp01/*.png generated/raw_01.png
     ```

   **② 自检（必须跑）。**
   ```bash
   bash scripts/xhs.sh --check-run "outputs/<时间戳>"
   ```
   它量的就是**标题实际落点的亮度**（`compose_titles` 用近黑色 `26,26,26` 写字）—— 落点位置由 `titles.json` 的 layout 决定，所以**先写 `titles.json` 再自检**。
   `dual` 版式会额外查分格线找不找得到。
   不达标就改 prompt 重新生图 —— 这时候重生成只要几积分，等图传上去才发现字看不清，整条笔记都得重来。

   **③ 叠标题。** `titles.json` 顺序对应 raw，版式写在里面：
   ```json
   {"layout": "single", "items": [{"text": "标题", "at": "top"}]}
   ```
   ```json
   {"layout": "dual", "items": [{"top": "上格标题", "bottom": "下格标题"}]}
   ```
   `at` 可选 `top`（0.07）/ `center`（0.50）/ `bottom`（0.90）。老格式 `[{"top":…,"bottom":…}]` 仍按 `dual` 处理。
   ```bash
   .venv/Scripts/python.exe scripts/compose_titles.py --run "outputs/<时间戳>"
   ```
   该脚本负责：缩放到 1080×1440 → 覆盖右下角「AI生成」角标 → 按 layout 定位 → 叠中文标题 → 输出 `note_image_NN.jpg`。
   `raw_*.png` 会保留，改字重跑不花积分。

**生图花积分（每张约 5–10 分）。开跑前把张数和提示词报给用户确认。** 用户此前明确表示过 3 张够用，除非另有要求不要自动铺满全篇。

### 第二段：先交付作品，等确认后再存草稿

**不要再自动存草稿。** 生图、叠字、自检全部完成后，先停在这里，把作品交给用户。

**第 1 步：把作品内容完整发给用户（图片 + 标题 + 文案 + 话题，缺一不可）。**
用户要求手动上传作品，所以交付物必须一次性给全，别只给图或只给文字：
- **图片**：用 `present_files` 按顺序列出 `outputs/<时间戳>/generated/note_image_NN.jpg`（叠好标题的成品图），并在回复里**逐条写出本地绝对路径**（用户要复制路径找文件）。
- **标题**：单独一行「## 标题」写出。
- **正文**：单独一节「## 正文」逐行写出（换行用独立行）。
- **话题标签**：单独一节「## 话题标签」，**每个标签一行**（不要连成一串带 # 的段落），方便直接复制到小红书的标签输入框。

这四项顺序固定：图片 → 标题 → 正文 → 话题。缺任何一项用户都没法手动上传。

**第 2 步：问用户要不要存草稿。**
用 `AskUserQuestion` 提问，二选一：
- **是** → 继续第 3 步，存进草稿箱
- **否** → 流程直接结束，不存草稿，`outputs/<时间戳>` 里的产物保留在本地，供用户自己处理

**第 3 步（用户选「是」才跑）：**

```bash
bash scripts/xhs.sh --resume-run "outputs/<时间戳>"
```

做的事：清暗水印 → 上传图片 → 填标题/正文/话题 → 点「暂存离开」→ 校验草稿（标题 + 图片数 + 话题数）。
失败可反复重试，**不会重新生图**。

⚠️ 用户选「否」就到此为止，**绝不**擅自跑 `--resume-run`。

## 踩过的坑（照做即可，别重走）

| 现象 | 原因 | 做法 |
| --- | --- | --- |
| `连不上本机 Chrome 调试端口` | 代理变量把 `127.0.0.1` 也拦了 | 每条命令前 unset 代理 + 设 `NO_PROXY` |
| 解析报 `公开页面中没有找到图文笔记数据` | 未登录被 302 到登录页 | 走已登录浏览器分支；确认 bat 开着且已登录 |
| 从 `page_source` 抠 `__INITIAL_STATE__` 解析失败 | HTML 转义 + 内嵌 `</script>` 截断 | 不要解析 HTML，改用 `execute_script` 读活对象 |
| `circular reference` | Vue 响应式代理里有环 | 不要 `JSON.stringify` 整个 state |
| `Maximum call stack size exceeded` | 状态树嵌套过深，WeakSet 去环也救不了 | **在页面内遍历，只返回扁平字段**（noteId/title/desc/tagList/imageList），再 stringify |
| 链接打开先落到 `/explore` 首页 | `/discovery/item/<id>` 会 301，有时先渲染首页 | 等 `page_source` 出现笔记数据再取，别用固定 sleep |
| 标题框点不动、`click intercepted` | 创作者中心弹出「图片可以编辑啦」引导气泡 | 已修：`_dismiss_guide_overlays()` + JS 写值兜底 |
| 草稿明明存上了却报失败 | 发布页未开草稿抽屉时 IndexedDB 是空库；编辑器把空行存成 `\n\t` | 已修：先开草稿抽屉再读，正文比对前去掉所有空白 |
| 生图出来是 1072×1440 | 模型原生输出比例 0.744 | `compose_titles.py` 统一缩到 1080×1440 |
| 中文标题变成鬼画符 | 生成模型写中文不可靠 | 图里不出字，标题一律 Pillow 叠 |
| 标题压在分隔线上 | 每张分格线位置不同 | 扫暗像素占比找分隔线，不用固定坐标 |
| 右下角有「AI生成」角标 | 混元固定水印 | 用上一带邻近像素覆盖 |
| `.venv/Scripts/python.exe: No such file or directory` | `.venv` 不随包分发 | 先跑 `bash scripts/bootstrap.sh` |
| **生图是暗调、标题看不见** | prompt 里出现「氛围感 / 光影 / 摄影 / 高级感」等词，模型自动切深色 | 想叠黑字就必须让落点亮：写明「背景明亮」+「落点留浅色空白带」；真要暗调就改 `--no-text` 不叠字 |
| **模型不画分隔线 / 加了四周黑框** | 只说「分成上下两格」不够 | prompt 写「从左边缘到右边缘的粗实线」，并加「只要这一条横线，不要四周封边」（仅 `dual` 需要） |
| 风格被原图带跑（手绘稿→出线稿） | `input_fidelity: "high"` 锁死画风 | 二创用 `low`，只有复刻构图时才用 `high` |
| **把上一次的 prompt 直接套到新笔记** | 画风/版式是按笔记类型定的，美食那套放到穿搭上就废 | 每次按 `prompts/image_prompt_guide.md` 重新选画风和版式 |
| 暗水印清理报「第 N 张清除失败」且 stderr 全空 | `wmr.exe` 遇到**含中文的绝对路径**直接崩溃（返回码 `0xC0000409` 栈溢出） | 已修：`watermark.py` 先把图复制到纯 ASCII 临时目录再交给 wmr |

⚠️ 关于「图太暗」的一个实测教训：**别用整图亮度或四角亮度判断**。真实废例的四角是 `(227,205,180)` 浅米色，看着完全正常，但下格标题落点的亮度只有 **60** —— 黑字压上去什么都看不见。
所以自检只量两个标题实际落点的窄带（`panel_check.py`），别自己凭缩略图目测。

## 目录与产物

```
<SKILL_ROOT>/
├── main.py                  # 两段式入口（含 --check-run）
├── xhs_auto/                # parser(含浏览器兜底) / draft / watermark / browser / config / panel_check
├── scripts/
│   ├── bootstrap.sh             # 首次跑：建 .venv + 装依赖
│   ├── xhs.sh                   # 统一入口：清代理 + 转发给 main.py
│   ├── start_chrome_debug.bat   # 用户双击，启动带调试端口的 Chrome
│   ├── check_raw.py             # 生图自检：标题落点亮度 + 分格线
│   └── compose_titles.py        # 生图后处理：缩放 + 去角标 + 叠标题
├── cache/wmr/v1.16.11/wmr.exe   # 暗水印清理工具（内置，不用联网下）
├── prompts/
│   ├── image_prompt_guide.md    # ★ 生图指南：按笔记类型选画风与版式（通用，别当固定模板抄）
│   └── redesign_image.txt / rewrite_note.txt   # 上游遗留参考
└── .venv/                   # 由 bootstrap.sh 生成，不随包分发
```

一次运行的产物：

```
outputs/<时间戳>/
├── source/          note.json + source_image_NN.jpg（原图）
├── generated/       raw_NN.png（模型原图）+ note_image_NN.jpg（成品）
├── clean/           note_image_NN.jpg（清过暗水印，实际上传的就是这些）
├── rewritten.json   文案
├── titles.json      标题文字
├── run_state.json   结果记录
└── PREPARE_NOTE.txt 第一段的交接说明
```

## 失败处理

- 预检第 5 步失败 → 用户没开 bat，或代理没清
- 预检第 6 步失败 → 创作者中心未登录，让用户在那个 Chrome 里扫码
- 第一段失败 → 先看是不是链接失效（分享链接过期会跳首页），让用户重新复制
- `--check-run` 不达标 → 按它给出的提示改 prompt 重新生图（改的是 prompt，不是字），达标前不要进下一步
- 第二段失败 → 直接重跑 `--resume-run`，不会重新生图；连续两次失败再排查 DOM 变化
- 任何需要「登录」的场景，都不要试图用内置浏览器绕过 —— 那是拿不到数据的
