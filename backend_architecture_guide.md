# 后端架构设计指南 (Backend Architecture Guide)

本指南旨在为后端开发人员及其后续多语言移植工作提供详尽的架构说明。项目采用 FastAPI + SQLAlchemy (SQLite) 架构，通过核心的占位符提示词注入机制驱动多模型调度引擎。

---

## 1. 核心设计理念

### 1.1 占位符提示词注入逻辑 (Placeholder Prompt Injection)
系统采用灵活的占位符拼接机制，将用户输入的原始提示词（User Prompt）与预置方案（Preinstall）中的模板进行动态合成：
- **占位符 `{user_prompt}`**: 预置方案中的 Prompt 模板通过该占位符决定用户输入词的插入位置（如：`A cat, {user_prompt}, cinematic lighting`）。
- **线性拼接**: 若模板中未显式定义占位符，系统会自动执行 `User Prompt + Preinstall Prompt` 的线性拼接，确保预置风格逻辑始终生效。

### 1.2 动态模型调度 (Dynamic Model Dispatch)
系统根据任务类型 (Type) 自动选择最优模型：
- **阿里通义万相 (Qwen)**: 擅长处理底图保留度高的局部编辑任务，通过 Base64 传递双图。api文档：https://docs.siliconflow.cn/cn/api-reference/images/images-generations
- **Google Gemini 2.5 Flash**: 擅长创意风格迁移和基于参考图的语义生成，支持原生 `aspectRatio` 参数。
api文档：https://ai.google.dev/gemini-api/docs/image-generation?hl=zh-cn#image_generation_text-to-image

---

## 2. 目录结构说明

```text
backend/
├── main.py                 # 核心入口，负责路由分发、提示词方案注入及双图预处理
├── database.py             # 数据持久化，定义 Preinstall (风格方案) 与 Template (参考底图)
├── config.py               # 路径计算与环境变量加载，支持 pathlib 跨平台路径
├── services/
│   ├── qwen_service.py     # 阿里接口封装，支持多 API Key 轮询与 PNG 元数据写入
│   ├── gemini_service.py   # Gemini 接口封装，支持原生比例参数与重试机制
│   └── prompt_service.py   # SiliconFlow VLM 接口，用于参考图反推 AI 图像生成提示词
├── development_tool/
│   ├── import_preinstalls.py # 扫描物理目录并解析 PNG 内嵌元数据入库
│   ├── import_templates.py   # 扫描底图资源库入库
│   └── download_libs.py      # 从国内 CDN 下载前端第三方库，支持离线/内网开发
├── preinstalls_data/       # 预置风格静态资源
├── templates_data/         # 参考底图静态资源
├── history/                # 生成结果的持久化备份目录（服务层自动写入）
└── running_image_data/     # 会话产生的临时生成结果（可通过 /api/reset 物理清理）
```

---

## 3. 关键业务流程

### 3.1 图像生成流 (POST /api/generate)
1. **输入处理**: 接收主输入图、参考图、Prompt 及预置方案 ID。
2. **逻辑注入**: 
   - 依据 `preinstall_id` 从数据库获取 `Type` 和 `Prompt 模板`。
   - **提示词合成**: 检查模板是否含有 `{user_prompt}`，执行占位符替换或线性拼接。
   - **特殊处理**: 若 `Type == TagElementTransfer`，执行“双图互换”逻辑，从小图中提取元素特征而从主图中提取底色。
3. **比例自适应**:
   - Qwen: 注入 "at 16:9 aspect ratio" 等文本后缀。
   - Gemini: 设置 `generationConfig.imageConfig.aspectRatio` 物理参数。
4. **模型执行**: 调度对应 Service。
5. **元数据持久化**: 调用 `PIL` 将当前的 Prompt 和工艺参数写入生成的 PNG 文件的 `tEXt` 分块。

### 3.2 风格库自动导入逻辑
开发工具通过 `import_preinstalls.py` 实现离线资源与在线库的同步：
- 读取 PNG 头部 8 字节后的 Chunk 流。
- 解析 `tEXt` 标识，提取 `payload` 关键字。
- 将 JSON 格式的工艺参数反序列化并更新至数据库。

---

## 4. 数据库模型

### 4.1 Preinstall (预置风格)
- `modle`: 映射调度引擎 (qwen/gemini)。
- `Type`: 任务原子类型。
- `prompt`: 包含 `{user_prompt}` 占位符或作为后缀的风格提示词模板。
- `equipment/label`: 工艺属性，用于前端级联过滤。

### 4.2 Template (底图)
- 存储用户可选的熊猫、白模等原始素材路径。

---

## 5. 跨语言移植注意事项

如果您计划将后端移植到 Go/Java/Node.js，请务必保留以下特性：
1. **路径管理**: 严格区分静态资源路径与运行时临时路径。
2. **PNG Chunk 写入**: 必须保留生成后将 Prompt 和 ID 写入 PNG 元数据的逻辑，否则离线元数据编辑器将失效。
3. **API 轮询**: Qwen 接口建议保留多 Key 轮询机制以应对 QPS 限制。
4. **SSL 绕过**: 在某些内网企业环境下，调用外部大模型 API 需要设置 `verify=False` 并在代码级绕过系统 HTTP 代理。

---

## 6. 维护与清理
系统提供 `/api/reset` 接口，执行后将物理删除 `running_image_data` 下的所有文件，并清理数据库中指向临时路径的非持久化记录。
