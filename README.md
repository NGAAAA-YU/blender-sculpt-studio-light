# Blender Sculpt Studio Light 5.1

**专为 Blender 5.1 打造的雕塑三点光无缝灰模棚插件（单文件 · 零依赖 · 中文界面 · RTX OptiX GPU 自动加速）**

*A zero-dependency single-file Blender 5.1 add-on & CLI tool for one-click studio clay/porcelain/terracotta sculpture lighting and 4-view batch rendering.*

![三套雕塑材质对比实拍](docs/preview_showcase.png)

---

## ✨ 核心特性 / Highlights

- **原生适配 Blender 5.1 中文 / 英文界面**：全部着色器节点与接口严格按稳定 `bl_idname` 与 Socket ID 查找，彻底告别中文版 Blender 常见的 `KeyError: 'Principled BSDF'` 报错及 `Material.use_nodes` 废弃警告。
- **15m 360° 无缝环形影棚（Cyclorama）**：程序化生成 `12m 平面 + 3m 平滑圆弧 + 15m 外沿 / 9m 高` 哑光深炭灰环形影棚，支持 `4:5`、`1:1`、`16:9` 全画幅与四面机位**零穿帮**。
- **大师级雕塑四灯位布光**：暖白主光（Key）+ 冷青辅光（Fill）+ 刀切轮廓光（Rim）+ 柔和顶轮廓光（Top Rim），配合 `AgX / Medium High Contrast` 色彩管理，快速拉出雕塑肌肉与浮雕体块层次。
- **3 套 AO 凹槽增强雕塑材质 + 原材质保护**：
  - `经典雕塑灰模 (Clay Gray)`：基于 `Ambient Occlusion + ColorRamp` 自动强化凹槽立体感；
  - `景德镇素瓷白胚 (Porcelain Matte)`：带微弱次表面与温润釉面质感，适合陶瓷/文创浮雕；
  - `复古暖陶土 (Terracotta)`：博物馆泥塑展板质感；
  - `保留模型原材质 (Keep Original)`：只搭棚打光，绝不覆盖你原有的 SP/贴图材质。
- **智能安全防呆**：
  - 自动居中落地并等比约束高宽（竖版人像与宽体动物/浮雕均不裁边）；
  - 导入外部 `.obj` / `.fbx` / `.stl` 时自动隐藏 Blender 默认初始 `Cube` 与点光源；
  - 影棚对象通过专属自定义属性隔离标记，重复点击重建**绝不误删用户雕塑模型**。
- **4 机位一键切换 & 批量出图**：内建 `45°主图 / 正面 / 侧面 / 背45°` 四视角，Cycles 自动优先启用 **OptiX → CUDA → CPU** 与 OIDN 降噪，一键批量导出 4 张 PNG 作品集样片。

---

## 📦 30 秒安装 / Installation

1. 下载本仓库中的单文件 [`sculpt_studio_light_51.py`](./sculpt_studio_light_51.py)；
2. 打开 **Blender 5.1+** → 顶部菜单 **`编辑 (Edit)` → `偏好设置 (Preferences)` → `插件 (Add-ons)`**；
3. 点击右上角 `∨` → **`从磁盘安装 (Install from Disk)...`** → 选中 `sculpt_studio_light_51.py` 并勾选启用；
4. 回到 3D 视口，按 **`N`** 键，在右侧边栏打开 **`雕塑样片棚`** 页签即可使用！

*(也支持直接在 Blender「脚本 (Scripting)」工作区打开后点击运行 `▶`，支持重复运行不冲突。)*

---

## 🚀 快速使用 / Quick Start

1. **准备模型**：在场景中选中已有雕塑网格，或直接在面板「外部 OBJ 文件」中选取导出的 `.obj` / `.fbx` / `.stl`（若使用 ZBrush，请先在 `工具 > 导出` 输出 `.obj`）；
2. **选择风格**：挑好 **材质预设**（灰模 / 素瓷 / 暖陶土 / 原材质）与 **画幅**（`4:5 1080×1350` / `1:1 1440×1440` / `16:9 1920×1080`）；
3. **一键搭棚**：点击 **`搭建影棚并定位相机`**，按小键盘 `0` 预览，点面板 `45°主图 / 正面 / 侧面 / 背45°` 随时切机位；
4. **批量出图**：填好文件名前缀，点击 **`📸 一键批量渲染 4 视角样片`**，默认输出至 `~/SculptStudioRenders/`（可自由更改导出目录）。

---

## 💻 命令行无头批量渲染（进阶 / CLI Mode）

适合自动化流水线或服务器批量渲染作品集样片：

```bash
blender --background --factory-startup --python sculpt_studio_light_51.py -- \
  --obj-path "/path/to/your_sculpture.obj" \
  --output-dir "./renders" \
  --preset CLAY_GRAY \
  --aspect PORTRAIT_4_5 \
  --samples 48 \
  --engine CYCLES \
  --render-four-views \
  --file-prefix "my_bust"
```

---

## 🧪 测试环境 / Tested Environment

- **Blender**: `5.1.2`（中文 / 英文界面均通过验证）
- **OS**: Windows 11
- **GPU**: NVIDIA GeForce RTX 5060 Laptop GPU（Cycles OptiX + OpenImageDenoise，缓存编译后约 3 秒/张）

---

## 📄 License

本项目采用 [MIT License](./LICENSE) 开源，欢迎自由使用、修改与 Star ⭐！
