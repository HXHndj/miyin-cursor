# Changelog

All notable changes to **Miyin Cursor（弥音 · Crimson Air 鼠标指针）** are documented in this file.

## [0.1.0] - 2026-12-20

### Added
- **双版本完整 Windows 10/11 光标发布包**（全部 17 项标准系统光标，内嵌 `128 / 96 / 64 / 48 / 32` 五档 32 位 RGBA，透明像素 RGB 归零杜绝黑边）：
  - **弥音角色版（`Miyin-CrimsonAir-v0.1.0`）**：
    - **全套 `17/17` 全动态 `.ani` 满配覆盖**：基于已锁定 3 层猫耳 + 7 态零漂移眼部母版与原生 `104×114` 像素网格 RotSprite 旋转，为全部 17 项光标分别编排自然四阶眨眼与弹性晃耳动画（含好奇翘耳 `Help`、专注半眯晃耳 `Work/Precision/Handwriting`、呼吸轻闭晃耳 `Busy`、双连眨眼 `Text`、鼓腮飞机耳 `Unavailable`、方向感晃耳 `Resize 09~12`、开心红晕双耳摇 `Move`、俏皮 Wink 双耳跳 `Link`、探索张望 `Location`、闭眼微笑↔红晕渐变 `Person` 等）。
    - **统一热点零跳动架构（`170×170` 合成画布）**：弥音角色固定锚定于 `(63, 53)`，全部 15 个高频常用光标（`Normal / Help / Work / Busy / Precision / Text / Unavailable / Resize 09~12 / Move / Alternate / Link / Person`）严格共用统一热点 `(25, 25)`，切换指针状态时弥音 Q 版形象 **`0 px` 跳动**；同时保持全部 17 个 Crimson Air 符号 1:1 原生 `64×64` 满尺寸，且在最大 `±17°` 晃耳下仍保持 `0 px` 重叠与 `≥ 3 px` 安全间距。
    - **Windows 切态防卡顿优化**：所有 `.ani` 单步时长严格上限 `MAX_STEP_JIFFIES = 7`（`≤ 117 ms`），长待机帧自动拆分为连续 `seq` 引用，杜绝切态冷启动卡顿。
  - **纯净指针版（`Miyin-CrimsonAir-Pure-v0.1.0`）**：全套 17 项纯绯红星晶刃符号静态 `.cur`（含新版红宝石晶刃 `01/02/03` 及严格对称加粗 `09~13`），适合小尺寸或极简偏好。
- **一键右键安装体验**：
  - 每个版本目录附带纯 ASCII + CRLF 编码的 `右键选择安装.inf`，完整注册 17 项标准 Windows 光标方案，并在安装结束后自动拉起 `main.cpl,,1` 鼠标属性窗口。
  - 附带中文 `安装说明.txt`（涵盖 Win10/Win11 安装步骤、2K/4K 高分屏尺寸建议及卸载恢复指引）与 `v0.1.0` 全套明暗底视觉预览总图 `Miyin-Cursor-v0.1.0-Preview.png`。
- **可复用打包与自动化质检流水线**：
  - `scripts/ani_codec.py`：Windows RIFF ACON `.ani` 编码与解析校验器（每帧内嵌完整 5 档无损 PNG `.cur`，自动拆分 `≤ 7 jiffies` 步长）。
  - `scripts/package_release.py`：支持 `--version` 参数与 `--static-only` 选项的规范打包脚本，自动输出 `release-manifest.json`（含 SHA-256 校验值）与分发包 `Miyin-Cursor-v0.1.0.zip`。
  - `scripts/verify_release.py`：自动调用 Windows 原生 `user32.LoadImageW` 校验全部分发 `.cur`/`.ani` 的 5 档分辨率与热区，同时强校验 **15/17 统一热点零跳动**、**单步 ≤ 7 jiffies**、透明像素 RGB 归零、INF 纯 ASCII+CRLF 及 17 项标准顺序。
