# Miyin Cursor (v0.1.0) — 弥音 · 绯红星晶刃（Crimson Air）像素风鼠标指针

基于 **弥音（Miyin）** Q 版角色形象打造的 **Windows 10/11 像素风鼠标指针套装（`v0.1.0`）**，提供 **弥音角色版（17/17 全动态 `.ani`）** 与 **纯净指针版（17/17 绯红星晶刃 `.cur`）** 双版本，并开源完整可复现的母版分层、Pixel Studio 工程与自动化打包质检流水线。

<p align="center">
  <img src="master-assets/ear-layers/miyin_ear_twitch_transparent_3x.gif" width="160" alt="弥音原生 RotSprite 晃耳与眨眼预览" />
  <img src="cursors/crimson-air/export/hero.png" width="160" alt="Crimson Air 绯红星晶刃主箭头" />
</p>

<p align="center">
  <a href="https://github.com/HXHndj/miyin-cursor/releases/latest"><strong>立即下载最新版本（Releases）</strong></a> ·
  <a href="#-windows-一键安装指南">安装指南</a> ·
  <a href="CHANGELOG.md">更新日志</a>
</p>

---

## ✨ v0.1.0 核心特性

- **双版本完整 17 项 Windows 标准光标**：
  - **弥音角色版（`Miyin-CrimsonAir-v0.1.0`）**：**17/17 全动态 `.ani` 满配覆盖**。基于手工精修 3 层独立猫耳（含背后防漏缝补色）+ 7 态零漂移眼部母版 + Aseprite 同款原生 `104×114` 网格 **RotSprite** 像素旋转算法（零斜毛边 Mixels），为全部 17 项系统光标分别编排自然四阶眨眼与弹性晃耳动画。
  - **纯净指针版（`Miyin-CrimsonAir-Pure-v0.1.0`）**：全套 **17/17 纯绯红星晶刃符号 `.cur`**（含红宝石晶刃 `01/02/03` 及严格对称加粗 `09~13`），适合小尺寸指针或极简办公/游戏偏好。
- **统一热点零跳动（Zero-Jump Unified Anchor）**：
  - 角色版采用 `170×170` 统一合成画布，弥音角色固定锚定于 `(63, 53)`；全部 **15 个高频常用光标**（普通/帮助/后台/忙碌/精确/文本/不可用/四向缩放/移动/候选/链接/人员）严格共用统一热点 `(25, 25)`，切换指针状态时 **弥音 Q 版形象 `0 px` 跳动**。
  - 全部 17 个符号均保持 **1:1 原生 `64×64` 满尺寸**，在最大 `±17°` 晃耳峰值下仍保持 `0 px` 重叠与 `≥ 3 px` 安全间距。
- **全档位高清 + 零黑边 + 防切态卡顿**：
  - 每个 `.cur` 及每个 `.ani` 帧均内嵌 **`128 / 96 / 64 / 48 / 32`** 五档 32 位 RGBA，透明像素 RGB 严格归零，在明/暗桌面与 1080P / 2K / 4K 高分屏缩放下均无黑边。
  - 所有 `.ani` 单步时长严格限制在 `≤ 7 jiffies`（`≤ 117 ms`），长待机帧自动拆分 `seq` 引用，杜绝 Windows 切换指针时的全局计时器冷启动卡顿。
  - 全部产物已通过 Windows 原生 `user32.LoadImageW` 尺寸与热区自动化质检（`170/170` 发布包校验 + `340/340` 源导出校验）。

---

## 🖼️ 全套 17 指针明暗底总览

![Miyin Cursor v0.1.0 全套 17 指针总览](releases/v0.1.0/Miyin-Cursor-v0.1.0-Preview.png)

### 弥音角色版 17/17 全动态 `.ani` 编排一览

| # | 系统光标 | 文件名 | 表情与晃耳动画 |
| :-: | :--- | :--- | :--- |
| 01 | 正常选择 | `Normal Select.ani` | 自然四阶丝滑眨眼 + 左右耳交替弹性大晃耳 |
| 02 | 帮助选择 | `Help Select.ani` | 好奇单耳大翘试探 + 自然四阶眨眼 + 轻盈回应晃耳 |
| 03 | 后台运行 | `Work.ani` | 专注半眯眼 + 警觉交替大晃耳 + 柔和眨眼 |
| 04 | 忙 | `Busy.ani` | 等待呼吸感轻闭眼 + 左右耳交替思考翘动 |
| 05 | 精确选择 | `Precision Select.ani` | 专注半睁盯屏 + 低频微缝眨眼 + 右耳弹性大晃（准星稳固） |
| 06 | 文本选择 | `Text Select.ani` | 专注输入态：轻快双连眨眼 + 间歇单耳弹性轻翘（I 型稳固） |
| 07 | 手写 | `Handwriting.ani` | 专注手写半眯眼 + 柔和眨眼 + 左耳专注弹性轻晃（笔尖稳固） |
| 08 | 不可用 | `Unavailable.ani` | 傲娇鼓腮达咩态：双耳压低“飞机耳” + 嫌弃慢眨眼 |
| 09 | 垂直调整大小 | `Vertical Resize.ani` | 双耳同步弹性轻翘 + 自然四阶眨眼 |
| 10 | 水平调整大小 | `Horizontal Resize.ani` | 左右耳交替横向弹性摆动 + 自然四阶眨眼 |
| 11 | 对角线调整 1 (`↖↘`) | `Diagonal Resize 1.ani` | 左耳领先斜翘 + 轻快眨眼 + 右耳跟随 |
| 12 | 对角线调整 2 (`↗↙`) | `Diagonal Resize 2.ani` | 右耳领先斜翘 + 轻快眨眼 + 左耳跟随 |
| 13 | 移动 | `Move.ani` | 开心红晕闭眼 + 双耳大弹性欢快轻摇 + 左右轻颤 |
| 14 | 候选选择 | `Alternate Select.ani` | 自然四阶丝滑眨眼 + 左右耳交替大晃耳 |
| 15 | 链接选择 | `Link.ani` | 俏皮 Wink + 愉悦双耳同步大弹跳 + 单耳俏皮轻甩 |
| 16 | 位置选择 | `Location Select.ani` | 四阶丝滑眨眼 + 好奇双耳交替张望翘动 |
| 17 | 人员选择 | `Person Select.ani` | 温柔闭眼微笑 ↔ 闭眼红晕渐变 + 双耳舒缓交替轻颤 |

---

## 📦 Windows 一键安装指南

1. 前往 [Releases 页面](https://github.com/HXHndj/miyin-cursor/releases) 下载 `Miyin-Cursor-v0.1.0.zip`（或直接从仓库 `releases/v0.1.0/` 获取），**完整解压到本地文件夹**（切勿在压缩包预览窗口中直接安装）。
2. 进入想要安装的版本目录：
   - 弥音角色动态版：`Miyin-CrimsonAir-v0.1.0/`
   - 纯净指针版：`Miyin-CrimsonAir-Pure-v0.1.0/`
3. 右键点击文件夹内的 **`右键选择安装.inf`**：
   - **Windows 10**：直接在右键菜单点击 **「安装」**。
   - **Windows 11**：右键 → **「显示更多选项」**（或 `Shift + 右键`）→ 点击 **「安装」**。
4. 弹出 UAC 管理员权限提示时点击 **「是」**。
5. 安装完成后会自动打开「鼠标属性 → 指针」窗口（如未自动弹出，可按 `Win + R` 输入 `main.cpl,,1` 回车），确认已选中 **`Miyin Crimson Air v0.1.0`**（或 **`Miyin Crimson Air Pure v0.1.0`**），点击 **「应用」→「确定」** 即可生效。

> **高分屏大小调节**：在 Windows「设置 → 辅助功能 → 鼠标指针和触控」拖动大小滑块即可（1080P 推荐 1~2 档，2K 推荐 2~3 档，4K 或展示弥音细节推荐 3~5 档）。
>
> **卸载 / 恢复默认**：在「鼠标属性 → 指针 → 方案」切回「Windows 默认(系统方案)」即可；如需清理系统目录文件，可删除 `C:\Windows\Cursors\MiyinCrimsonAir_v0_1_0`（或 `MiyinCrimsonAirPure_v0_1_0`）。

---

## 📁 目录结构

```text
miyin-cursor/
├── reference/                  # 弥音角色官方立绘与 Q 版参考图
├── master-assets/              # 已定稿的角色母版（104×114 原生 1:1 网格 / 7× 1024×1024 对齐版）
│   ├── ear-layers/             # 3 层独立猫耳 + 耳根背后补色 + RotSprite 晃耳预览 GIF
│   ├── eye-states/             # 7 态零漂移眼部母版（open / half-blink / almost-closed / closed / closed-blush / wink / pout）
│   ├── eye-diffs/              # 6 组纯透明表情差分覆盖层（可叠放无损编辑）
│   └── Miyin-v2-Editable-Diffs-1024x1024.psd
├── cursors/
│   └── crimson-air/            # 终版 Crimson Air 17 指针（纯指针 + 弥音合图源导出与构建脚本）
│       ├── source/             # 原稿（sheet.png / arrow_01.png / prompt.txt）
│       ├── export/             # PNG / 分层 PSD / symbols164 / character / CUR / fixed / 预览图
│       ├── build.py            # 全量构建与导出脚本
│       ├── check_windows.py    # 340 项 Windows LoadImageW 尺寸与热区校验
│       └── psd.cjs             # 分层 PSD 导出脚本（依赖本地 ag-psd）
├── pixel-projects/             # 17 个 CrimsonAir-*.pixel 工程文件
├── releases/
│   └── v0.1.0/                 # v0.1.0 规范发布包（角色版 + 纯净版 + 总览图 + manifest + zip）
├── scripts/                    # 自包含工具库（CUR/ANI 编码器、RotSprite 动耳、规范打包与质检）
├── CHANGELOG.md                # 版本变更记录
├── package.json                # Node 依赖声明（ag-psd）
└── requirements.txt            # Python 依赖声明（pillow, numpy）
```

---

## 🛠️ 本地复现与开发命令（在项目根目录执行）

```powershell
# 安装依赖（全新环境）
pip install -r requirements.txt
npm install

# 1. 重新导出 Crimson Air 全套 17 指针源产物（PNG / PSD / CUR / 角色合图）
python -B cursors\crimson-air\build.py

# 2. 校验源导出 340 项 Windows CUR 尺寸与热区
python -B cursors\crimson-air\check_windows.py

# 3. 同步手修后的角色 PSD（Miyin-v2-Editable-Diffs-1024x1024.psd）到 ear-layers / eye-states
python -B scripts\sync_from_user_psd.py

# 4. 重新生成 RotSprite 原生像素网格晃耳朵 + 眨眼动态 GIF
python -B scripts\build_ear_twitch_gif.py

# 5. 一键打包规范发布版本（自动生成双版本、总览图、ZIP 并执行 Windows API + 零跳动 + INF 全量质检）
python -B scripts\package_release.py --version 0.1.0

# 6. 单独执行发布包自动化验收校验
python -B scripts\verify_release.py --version 0.1.0
```
