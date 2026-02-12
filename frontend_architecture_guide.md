# 前端架构设计指南 (Frontend Architecture Guide)

本指南详细说明了 WoodAI Studio 前端的架构设计与交互逻辑。

---

## 1. 核心架构：No-Build React

为了追求极端轻量化的部署（直接双击 HTML 即可运行）以及对离线环境的友好支持，本项目采用了**无构建 (No-Build)** 的 React 架构：

- **React & ReactDOM**: 通过 `/static/libs/` 下的本地脚本直接在浏览器中运行，无需 npm 编译。
- **JSX 解析**: 使用 **Babel (Standalone)** 实时在客户端解析 script 标签中的 JSX 代码。
- **样式引擎**: **Tailwind CSS (CDN Mode)**。通过 `tailwind.config` 对象在运行时动态扫描 DOM 并应用样式，无需预编译 CSS。
- **异步通讯**: **Axios**。

> [!TIP]
> 这种模式使得前端资产（`.html`, `.js`, `/static`）可以极其方便地随后端代码打包分发，甚至可以脱离 Web 服务器直接通过 `file://` 协议预览（需注意部分 API 跨域限制）。

---

## 2. 页面职责划分

### 2.1 创意中心 (`index.html`)
作为用户的主要入口，负责：
- **方案筛选**: 级联过滤 CNC/Laser 工艺，并按风格标签渲染预置方案。
- **资产 Remix**: 点击“二创”时，调用后端 `analyze-prompt` 接口从图片反推关键词。
- **双图上传**: 管理“主图”与“参考图”的 `FormData` 构建。
- **导航桥接**: 生成完成后，通过 `window.location.href` 重定向至编辑器，并携带 `?image=...` 参数。

### 2.2 极客编辑器 (`editor.html`)
负责生成后的精细化调整与重绘：
- **无限画布 (Infinite Canvas)**: 核心交互特性，支持自由缩放与平移。
- **模型微调**: 提供 Gemini 原生比例调整、Qwen Seed 种子锁定。
- **元数据编辑器**: 透明展示并允许手动编辑内嵌在 PNG 里的 Alpha 通道 JSON 数据。

---

## 3. 核心交互算法

### 3.1 无限画布 (Zoom & Pan)
画布的位移逻辑基于 `transform` 的中心点映射：
- **缩放**: 监听 `wheel` 事件，通过线性权重 (0.001) 调整 `scale` 参数。
- **平移**: 采用“相对便宜量”算法。在 `mousedown` 时记录初始坐标，在 `mousemove` 时计算 `clientX/Y` 的差值同步更新 `transform.x/y`。
- **边界保护**: 逻辑位于 `handleMouseMove`。计算容器与缩放后卡片的几何重叠度，确保图片卡片不会完全滑出可视区域（至少保留 50px 露头）。

### 3.2 资产同步流
由于没有全局状态管理（如 Redux），资产在页面间通过 URL 传递：
1. `index.html` 完成生成任务。
2. 后端返回生成的图像 URL（位于 `running_image_data`）。
3. 前端跳转：`editor.html?image=/api/static/running/xxx.png`。
4. `editor.html` 在 `useEffect` 中解析 URL 参数并初始化画布。

---

## 4. 关键变量说明
- `activeTab`: 顶层工艺分类 (cnc/laser)。
- `selectedStyle`: 当前选中的预置方案对象（包含 Type, Prompt 模板等）。
- `primaryImage`: 用于生成的主输入图（ image 字段）。
- `secondaryImage`: 用于风格参考或元素提取的图（ image2 字段）。

---

## 5. 开发建议
1. **组件化**: 虽无 `.jsx` 文件，但建议保持在 `<script type="text/babel">` 中定义子组件的习惯。
2. **CDN 缓存**: 在生产部署时，请确保 `index.html` 引用的第三方库版本与 `static/libs` 保持一致，以防接口变动。
