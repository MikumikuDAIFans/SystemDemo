# WoodAI Studio - AI 创意工作室

本项目是一个集 **AI 图像智能编辑**、**多模型动态调度** 及 **CNC/激光设计模板库** 为一体的综合性平台。系统专为现代设计工作流打造，通过高度模块化的提示词工程和双模型引擎，实现了从创意提取到工艺输出的完整闭环。

---

## 1. 项目架构与文件结构

本项目采用 **FastAPI (Python)** 作为后端引擎，**React (JS)** 作为前端交互层，配合 **SQLite** 进行轻量化数据存储。

```text
SystemDemo/
├── backend/                # 后端核心目录
│   ├── main.py             # API 入口：路由管理、业务分发逻辑
│   ├── database.py         # 数据持久化：SQLAlchemy 模型定义
│   ├── config.py           # 全局配置：路径定义、API Key、模型参数
│   ├── app.db              # 生产级 SQLite 数据库
│   ├── services/           # 服务层：跨模型逻辑处理
│   │   ├── qwen_service.py # 阿里通义万相 (Qwen-Image-Edit) 集成
│   │   ├── gemini_service.py # Google Gemini 2.5 Flash 集成
│   │   └── prompt_service.py # 视觉大模型 (SiliconFlow) 提示词提取
│   ├── development_tool/   # 开发工具箱：库管理、数据同步脚本
│   │   ├── import_preinstalls.py # PNG 元数据解析并入库
│   │   ├── import_templates.py   # 模板图片扫描入库
│   │   └── download_libs.py      # CDN 依赖离线下载
│   ├── preinstalls_data/   # 核心样式库 (Permanent Assets)
│   ├── templates_data/     # 创意模板库 (Reference Templates)
│   ├── history/            # 生成结果持久化备份
│   └── running_image_data/ # 运行时缓存 (Temp Generated Images)
├── frontend/               # 前端核心目录
│   ├── index.html          # 控制台：风格选择、模板浏览、创作流入口
│   ├── editor.html         # 编辑器：画布缩放平移、多维参数精调
│   └── static/             # 静态资源、第三方依赖库 (libs)
└── README.md               # 本文档
```

---

## 2. 核心算法与技术方案

### 2.1 提示词架构 (Placeholder Prompt Injection)
系统底层不直接向模型发送原始文本，而是经过多层处理：
- **占位符注入**: 预置方案的 Prompt 模板通过 `{user_prompt}` 占位符决定用户输入词的插入位置（如：`A cat, {user_prompt}, cinematic lighting`）。若模板中未显式定义占位符，系统自动执行 `User Prompt + Preinstall Prompt` 的线性拼接。
- **视觉反推技术**: 利用 `prompt_service.py` 中的高性能 VLM (如 Qwen2.5-VL)，通过零样本文本描述技术（Zero-shot Captioning）将用户参考图转化为通用 AI 图像生成提示词。

### 2.2 多模型动态调度 (Dynamic Dispatch)
根据任务类型自动切换引擎：
- **Gemini 引擎**: 用于需要 **原生比例 (Aspect Ratio)** 支持、多步推理或高分辨率输出的场景。（qwen 暂时已弃用，后续调研其它低成本模型）
- **Qwen 引擎**: 用于 **精准图像编辑 (In-painting/Style-transfer)**，通过原生api参数比例控制。

### 2.3 开发自动化工具 (Developer Tooling)
位于 `backend/development_tool/` 下的工具链极大地简化了数据维护：
- `import_preinstalls.py`: 自动读取 PNG 文件的 `tEXt` 块元数据，实现一键同步本地样式到数据库。
- `import_templates.py`: 扫描并同步创意模板库，支持根据文件名智能识别设备分类（CNC/Laser）。
- `download_libs.py`: 一键下载 React/Babel 等 CDN 依赖，支持离线或内网开发环境。

---

## 3. 数据模型设计

使用 **SQLAlchemy** 管理如下表结构：

### 3.1 `Preinstall` (风格/功能预设)
驱动首页顶部及其编辑器的核心选择器。
- `name`: 唯一显示名称。
- `Type`: 任务模式 (ImgStyleTransfer, TagElementTransfer 等)。
- `prompt`: 预设模板（支持 `{user_prompt}` 变量注入）。
- `equipment`: 目标设备标识 (cnc/laser)。
- `label`: 用于前端分类过滤的动态标签字符串。

### 3.2 `Template` (参考模板流)
支持基于标签的精准筛选瀑布流。
- `category`: 所属大类 (cnc/laser)。
- `tags`: 多维度标签映射。
- `params`: 存储该设计对应的 JSON 格式工艺参数（转速、深度等）。这个字段目前没有实际用途，后续可以考虑用它来存储一些有用的参数

---

## 4. 开发者快速上手 (Quick Start)

### 4.1 环境准备
```bash
# 安装核心依赖
pip install fastapi uvicorn sqlalchemy requests python-multipart pillow python-dotenv
```

### 4.2 配置文件
系统使用环境变量管理敏感信息。**请务必不要将 `.env` 文件上传至公开仓库。**
1. 在 `backend/` 目录下，根据 `.env.example` 模板创建一个 `.env` 文件。
2. 填入您的 API 密钥：
```properties
#  SiliconFlow API 配置
API_KEY=your_siliconflow_key
API_URL=https://api.siliconflow.cn/v1/images/generations
MODEL=Qwen/Qwen-Image-Edit-2509
API_KEYS_POOL=key1,key2,key3

# Google API 配置
GoogleAPIKey=your_gemini_key
GoogleURL=https://generativelanguage.googleapis.com
GoogleModel=gemini-2.5-flash-image
```

### 4.3 数据库维护
当您在 `preinstalls_data` 或 `templates_data` 增加了新的素材后，运行以下命令同步数据库：
```bash
cd backend/development_tool
python import_preinstalls.py
python import_templates.py
```

### 4.4 启动服务
```bash
cd backend
python main.py
```
默认端口：`http://localhost:8080`

---

## 5. 二次开发建议
- **前端框架**: 项目前端已迁移至 Vite + React 构建模式，开发时运行 `npm run dev` 即可启动热更新开发服务器。
- **自定义模型**: 如需增加新模型，请在 `services/` 下新建服务类，并在 `main.py` 的 `/api/generate` 路由中增加派发逻辑。
- **路径扩展**: 所有关键路径均在 `config.py` 中定义，修改此处即可适配不同的存储服务器或磁盘挂载点。

