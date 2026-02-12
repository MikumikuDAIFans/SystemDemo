from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Depends, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional
import shutil
import os
import json
import base64
from datetime import datetime
from sqlalchemy.orm import Session
from pathlib import Path

"""
功能: 后端核心 API 服务模块 (FastAPI)
业务逻辑: 负责所有 HTTP 路由的监听、请求分发、数据库事务管理、图像文件处理调度，以及与 AI 服务层的交互。
"""

# 配置日志系统，用于跟踪 API 调用和错误信息
import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import Config
from config import (
    BASE_DIR, 
    FRONTEND_DIR, 
    STATIC_DIR, 
    RUNNING_IMAGE_DATA_DIR,
    TEMP_IMAGES_URL_PREFIX,
    STATIC_URL_PREFIX,
    PREINSTALLS_DATA_DIR,
    PREINSTALLS_DATA_URL_PREFIX,
    TEMPLATES_DATA_DIR,
    TEMPLATES_DATA_URL_PREFIX,
    SYSPT_PATH,
    API_KEY,
    API_KEYS_POOL,
    MODEL_TAG_ANALYSE
)

from database import (
    init_db, SessionLocal, Preinstall, Template
)
import requests
import urllib3

# Suppress InsecureRequestWarning
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from services.gemini_service import generate_image_gemini
from services.prompt_service import extract_prompt
from services.qwen_service import generate_image

app = FastAPI()

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize DB
init_db()


# Mount static files
app.mount(STATIC_URL_PREFIX, StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/frontend", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")
app.mount(TEMP_IMAGES_URL_PREFIX, StaticFiles(directory=str(RUNNING_IMAGE_DATA_DIR)), name="temp_images")
app.mount(PREINSTALLS_DATA_URL_PREFIX, StaticFiles(directory=str(PREINSTALLS_DATA_DIR)), name="preinstalls_data")
app.mount(TEMPLATES_DATA_URL_PREFIX, StaticFiles(directory=str(TEMPLATES_DATA_DIR)), name="templates_data")

def clear_running_image_data():
    """
    功能: 清理运行时产生的临时图像目录
    输入: 无 (直接操作 config.RUNNING_IMAGE_DATA_DIR)
    输出: 无 (物理删除文件)
    业务逻辑: 遍历目录，物理删除所有文件和子目录，用于重置会话或系统清理。
    """
    if RUNNING_IMAGE_DATA_DIR.exists():
        for item in RUNNING_IMAGE_DATA_DIR.iterdir():
            try:
                if item.is_file() or item.is_symlink():
                    item.unlink()
                elif item.is_dir():
                    shutil.rmtree(item)
            except Exception as e:
                print(f"Failed to delete {item}. Reason: {e}")


DEFAULT_NEGATIVE_PROMPT = """(photorealism:1.5), (gradients:1.5), (shading:1.4), grey tones, blurred edges, fuzzy lines, anti-aliasing, watercolors, oil painting texture, photographic details. 

(thin lines:1.6), hairlines, delicate linework, wispy strokes, varying line weight, calligraphy brushstrokes, tapering lines, disappearing lines. 

(micro-details:1.5), tiny dots, small specks, intricate filigree, complex textures, noise, grain. 

(spline curves:1.3), intricate flowing curves, organic freehand curves, jittery lines, wobbly lines, overly smooth long arcs, complex interlocking patterns that are too small. 

fragile details, unconnected small parts, broken lines."""

@app.get("/@vite/client")
async def vite_client_placeholder():
    """
    功能: Vite 开发客户端占位路由
    输入: 无
    输出: 空的 JavaScript 响应
    业务逻辑: 前端 HTML 中可能残留 Vite 开发服务器的客户端脚本引用，
              此路由返回空内容以防止浏览器报 404 错误。
    """
    return Response(content="", media_type="application/javascript")

@app.get("/")
def read_root():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

@app.get("/editor")
def read_editor():
    return FileResponse(os.path.join(FRONTEND_DIR, "editor.html"))

def get_db():
    """
    功能: 依赖注入函数，提供数据库会话
    输入: 无
    输出: Generator[Session] - 返回 SQLAlchemy Session 对象
    业务逻辑: 每次请求创建一个新的 SessionLocal，请求结束时自动执行 close 方法。
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- Endpoints ---

@app.get("/dev")
async def read_dev_index():
    """
    功能: 开发者调试入口页面
    输入: 无
    输出: FileResponse - indexdevelopment.html 页面
    业务逻辑: 返回独立的开发者调试首页，用于前端组件测试或后台管理功能。
    """
    return FileResponse(os.path.join(FRONTEND_DIR, "indexdevelopment.html"))

@app.post("/api/reset")
async def reset_session(db: Session = Depends(get_db)):
    """
    功能: 重置系统会话，清理临时数据
    输入: db (Session) - 数据库依赖
    输出: {"status": "success"} 或 500 错误
    业务逻辑: 
      1. 调用 clear_running_image_data 删除物理文件。
      2. 扫描数据库 preinstalls 表，删除所有指向 /temp_images/ 前缀的临时生成记录。
      3. 提交数据库更改。
    """
    try:
        # 清理物理临时文件
        clear_running_image_data()
        
        # 清理指向临时路径的数据库记录
        temp_records = db.query(Preinstall).filter(Preinstall.target_image.like(f"{TEMP_IMAGES_URL_PREFIX}/%")).all()
        
        for record in temp_records:
            db.delete(record)
            
        db.commit()
        
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@app.get("/api/preinstalls")
def get_preinstalls(db: Session = Depends(get_db)):
    """
    功能: 获取所有预置风格列表
    输入: db (Session)
    输出: List[dict] - 包含风格详情、图标路径、Prompt 模板等。
    业务逻辑: 直接从 'preinstalls' 表中查询所有记录并格式化返回。
    """
    preinstalls = db.query(Preinstall).all()
    results = []
    for p in preinstalls:
        results.append({
            "id": p.id,
            "raw_image": p.raw_image,
            "target_image": p.target_image,
            "modle": p.modle,
            "prompt": p.prompt,
            "Type": p.Type,
            "negative_prompt": p.negative_prompt,
            "num_inference_steps": p.num_inference_steps,
            "guidance_scale": p.guidance_scale,
            "equipment": p.equipment,
            "label": p.label,
            "name": p.name
        })
    return results



@app.get("/api/templates")
def get_templates(
    category: Optional[str] = None, 
    tags: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    功能: 获取设计模板及其参考工艺参数
    输入: 
      category (str, optional) - 'cnc' 或 'laser' 过滤
      tags (str, optional) - 逗号分隔的标签过滤
      db (Session)
    输出: List[Template] - 匹配的模板列表
    业务逻辑: 
      1. 根据 category 执行后端 SQL 过滤。
      2. 针对 tags 进行 Python 层的子集校验 (AND 逻辑)。
    """
    query = db.query(Template)
    
    if category:
        query = query.filter(Template.category == category)
        
    templates = query.all()
    
    if tags:
        tag_list = [t.strip().lower() for t in tags.split(',')]
        filtered_templates = []
        for t in templates:
            if not t.tags:
                continue
            template_tags = [tt.strip().lower() for tt in t.tags.split(',')]
            if all(req_tag in template_tags for req_tag in tag_list):
                filtered_templates.append(t)
        templates = filtered_templates
        
    return templates

@app.get("/api/tags")
def get_all_tags(category: Optional[str] = None, db: Session = Depends(get_db)):
    """
    功能: 获取系统中当前可用的所有唯一标签
    输入: category (str, optional) - 特定类别的标签提取
    输出: List[str] - 字母排序后的标签数组
    业务逻辑: 扫描 templates 表中的 tags 字段，进行分词去重处理，供前端 TagMatrix 组件渲染。
    """
    query = db.query(Template)
    if category:
        query = query.filter(Template.category == category)
        
    templates = query.all()
    unique_tags = set()
    
    for t in templates:
        if t.tags:
            tags_list = [t_tag.strip() for t_tag in t.tags.split(',')]
            for tag in tags_list:
                if tag:
                    unique_tags.add(tag)
    
    return sorted(list(unique_tags))

@app.post("/api/analyze-prompt")
def analyze_prompt(
    image: UploadFile = File(...),
    system_prompt_path: str = Form(str(SYSPT_PATH))
):
    """
    功能: 解析用户上传的参考图并反推提示词
    输入: 
      image (UploadFile) - 用户上传的原始图片
      system_prompt_path (str) - 系统级分析提示词路径
    输出: {"prompt": "..."}
    业务逻辑: 
      1. 读取图片字节流。
      2. 调度 prompt_service.extract_prompt 模块。
      3. 调用外部 VLM 模型 (如 Qwen2.5-VL) 返回详细视觉描述。
    """
    try:
        image_content = image.file.read()
        
        # 获取 API 密钥 (支持池化)
        api_keys = API_KEYS_POOL.split(',') if API_KEYS_POOL else []
        api_key = api_keys[0] if api_keys else API_KEY
        
        prompt = extract_prompt(
            image_content=image_content,
            api_key=api_key,
            model=MODEL_TAG_ANALYSE,
            system_prompt_path=system_prompt_path
        )
            
        return {"prompt": prompt}

    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error in analyze-prompt endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/generate")
def generate(
    prompt: str = Form(""),
    use_negative_prompt: bool = Form(False),
    seed: Optional[str] = Form(None),
    model_type: str = Form("qwen"),
    custom_metadata: Optional[str] = Form(None),
    preinstall_id: Optional[int] = Form(None),
    aspect_ratio: Optional[str] = Form(None),
    image: UploadFile = File(...),
    image2: Optional[UploadFile] = File(None)
):
    """
    功能: 核心 AI 图像生成与编辑接口
    输入: 
      prompt (str) - 用户输入的提示词
      model_type (str) - 调度引擎 (qwen/gemini)
      image (UploadFile) - 主输入图 (Canvas/Input)
      image2 (UploadFile) - 参考图 (Style/Ref)
      preinstall_id (int) - 预置方案 ID
      aspect_ratio (str) - 目标宽高比
    输出: {"id": "...", "url": "...", "prompt": "..."}
    业务逻辑: 
      1. 文件持久化：保存上传图到 running_image_data 并转换为 base64。
      2. 方案注入：若有 preinstall_id，从数据库合入对应的 Prompt 模板和任务类型 (Type)。
      3. 特殊逻辑处理 (TagElementTransfer)：自动互换输入图与参考图，实现从模板图提取底色而从小图提取元素的逻辑。
      4. 比例自适应：针对 Qwen 注入提示词后缀，针对 Gemini 采用原生参数。
      5. 模型分发：调用 gemini_service 或 qwen_service。
      6. 元数据嵌入：将工艺参数 (设备、标签、名称) 序列化后随生成请求发送，由服务层写入 PNG 数据块。
    """
    try:
        logger.info(f"Received request. Image: {image.filename if image else 'None'}, Image2: {image2.filename if image2 else 'None'}")
        logger.info(f"Preinstall ID: {preinstall_id}, User Prompt: {prompt}")

        # 1. 物理保存并转换 Base64 数据流
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        image_filename = RUNNING_IMAGE_DATA_DIR / f"input_{timestamp}_{image.filename}"
        with open(image_filename, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)
            
        with open(image_filename, "rb") as img_file:
            encoded_string = base64.b64encode(img_file.read()).decode('utf-8')
            mime_type = "image/png"
            if image.filename.lower().endswith(('.jpg', '.jpeg')):
                mime_type = "image/jpeg"
            image_data = f"data:{mime_type};base64,{encoded_string}"

        image2_data = None
        if image2:
            image2_filename = RUNNING_IMAGE_DATA_DIR / f"ref_{timestamp}_{image2.filename}"
            with open(image2_filename, "wb") as buffer:
                shutil.copyfileobj(image2.file, buffer)
            with open(image2_filename, "rb") as img_file:
                encoded_string = base64.b64encode(img_file.read()).decode('utf-8')
                mime_type = "image/png"
                if image2.filename.lower().endswith(('.jpg', '.jpeg')):
                    mime_type = "image/jpeg"
                image2_data = f"data:{mime_type};base64,{encoded_string}"


        # 2. 比例控制 (基于 Prompt 工程与api原生支持)
        full_prompt = prompt if prompt else ""
        
        aspect_ratio_map = {
             "1:1": ", Modify image aspect ratio to 1:1, square composition",
             "3:4": ", Modify image aspect ratio to 3:4, tall portrait vertical composition",
             "4:3": ", Modify image aspect ratio to 4:3, landscape horizontal composition",
             "9:16": ", Modify image aspect ratio to 9:16, smartphone wallpaper vertical composition",
             "16:9": ", Modify image aspect ratio to 16:9, cinematic widescreen horizontal composition",
             "21:9": ", Modify image aspect ratio to 21:9, ultrawide cinematic composition",
             "3:2": ", Modify image aspect ratio to 3:2, classic landscape composition",
             "2:3": ", Modify image aspect ratio to 2:3, classic portrait composition",
             "5:4": ", Modify image aspect ratio to 5:4, standard landscape composition",
             "4:5": ", Modify image aspect ratio to 4:5, standard portrait composition",
        }
        
        if aspect_ratio and aspect_ratio != "Original":
             should_append_prompt = True
             if model_type == "gemini":
                 valid_gemini_ratios = ["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"]
                 if aspect_ratio in valid_gemini_ratios:
                     should_append_prompt = False

             if should_append_prompt:
                 if aspect_ratio in aspect_ratio_map:
                     full_prompt = f"{full_prompt}{aspect_ratio_map[aspect_ratio]}"

        negative_prompt_val = DEFAULT_NEGATIVE_PROMPT if use_negative_prompt else ""
        
        # 定义任务元数据，后续写入图片 Chunk
        task_type = None
        equipment_val = None
        label_val = None
        name_val = None
        
        if preinstall_id:
            db = SessionLocal()
            preinstall = db.query(Preinstall).filter(Preinstall.id == preinstall_id).first()
            if preinstall:
                task_type = preinstall.Type
                equipment_val = preinstall.equipment
                label_val = preinstall.label
                name_val = preinstall.name
                
                # 模型重路由逻辑
                if preinstall.modle == "gemini-2.5-flash-image":
                    model_type = "gemini"
                elif preinstall.modle == "Qwen/Qwen-Image-Edit-2509":
                    model_type = "qwen"
                
                # 提示词注入逻辑：支持占位符替换或后缀拼接
                db_prompt = preinstall.prompt if preinstall.prompt else ""
                if db_prompt:
                    if "{user_prompt}" in db_prompt:
                        full_prompt = db_prompt.replace("{user_prompt}", full_prompt or "")
                    else:
                        if full_prompt:
                            full_prompt = f"{full_prompt}, {db_prompt}"
                        else:
                            full_prompt = db_prompt
                
                # 特色功能：TagElementTransfer (元素智能互换逻辑)
                if preinstall.Type == "TagElementTransfer":
                    if preinstall.target_image:
                        target_path = None
                        if preinstall.target_image.startswith(TEMP_IMAGES_URL_PREFIX):
                            filename = os.path.basename(preinstall.target_image)
                            target_path = RUNNING_IMAGE_DATA_DIR / filename
                        elif preinstall.target_image.startswith(STATIC_URL_PREFIX):
                            rel_path = preinstall.target_image[len(STATIC_URL_PREFIX):].strip("/")
                            target_path = STATIC_DIR / rel_path
                        elif preinstall.target_image.startswith(PREINSTALLS_DATA_URL_PREFIX):
                            rel_path = preinstall.target_image[len(PREINSTALLS_DATA_URL_PREFIX):].strip("/")
                            target_path = PREINSTALLS_DATA_DIR / rel_path
                            
                        if target_path and target_path.exists():
                            try:
                                with open(target_path, "rb") as f:
                                    t_bytes = f.read()
                                    t_b64 = base64.b64encode(t_bytes).decode('utf-8')
                                    t_mime = "image/png"
                                    if target_path.suffix.lower() in ['.jpg', '.jpeg']:
                                        t_mime = "image/jpeg"
                                    elif target_path.suffix.lower() == '.webp':
                                        t_mime = "image/webp"
                                        
                                    target_image_data = f"data:{t_mime};base64,{t_b64}"
                                    
                                    # 资源角色互换：底图变为预设图，风格图变为用户生成的元素图
                                    image2_data = image_data
                                    image_data = target_image_data
                                    
                            except Exception as e:
                                logger.error(f"Failed to load target_image for TagElementTransfer: {e}")
                                
        # 准备元数据参数字典 (JSON)
        params = {}
        if custom_metadata:
            try:
                params = json.loads(custom_metadata)
            except:
                params = {"custom_metadata": custom_metadata}
        
        if task_type: params["Type"] = task_type
        if equipment_val: params["equipment"] = equipment_val
        if label_val: params["label"] = label_val
        if name_val: params["name"] = name_val

        # 3. 分发生成请求
        params_json = json.dumps(params)
        if model_type == "gemini":
            generated_url = generate_image_gemini(image_data, full_prompt, image2_data, negative_prompt=negative_prompt_val, seed=seed, custom_metadata=params_json, aspect_ratio=aspect_ratio)
        else:
            generated_url = generate_image(image_data, full_prompt, image2_data, negative_prompt=negative_prompt_val, seed=seed, custom_metadata=params_json, aspect_ratio=aspect_ratio)

        filename = generated_url.split('/')[-1]

        return {
            "id": filename,
            "url": generated_url,
            "prompt": full_prompt
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error in generate endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/upload")
async def upload_image(image: UploadFile = File(...)):
    """
    功能: 通用图像上传接口
    输入: image (UploadFile)
    输出: {"id": "...", "url": "...", "filename": "..."}
    业务逻辑: 持久化上传的原始图片，分配原语 ID，供前端编辑器后续作为底图或参考图引用。
    """
    try:
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        image_filename = RUNNING_IMAGE_DATA_DIR / f"original_{timestamp}_{image.filename}"
        with open(image_filename, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)
        
        image_url = f"{TEMP_IMAGES_URL_PREFIX}/{os.path.basename(image_filename)}"
        filename = os.path.basename(image_filename)
        return {"id": filename, "url": image_url, "filename": image.filename}
    except Exception as e:
        logger.error(f"Error in upload endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/history")
def get_history():
    """
    功能: 获取临时库中的生成历史记录
    输入: 无
    输出: List[dict] - 排序后的历史图片列表
    业务逻辑: 
      1. 遍历 running_image_data 目录。
      2. 排除前缀为 'input_' 或 'ref_' 的辅助文件。
      3. 按物理文件最后修改时间倒序排列返回。
    """
    history = []
    if RUNNING_IMAGE_DATA_DIR.exists():
        files = []
        for file_path in RUNNING_IMAGE_DATA_DIR.iterdir():
            if file_path.is_file() and file_path.suffix.lower() in ['.png', '.jpg', '.jpeg', '.webp']:
                files.append(file_path)
        
        files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        
        for f in files:
            if f.name.startswith(('input_', 'ref_')):
                continue
                
            history.append({
                "id": f.name,
                "generated_image_url": f"{TEMP_IMAGES_URL_PREFIX}/{f.name}",
                "timestamp": f.stat().st_mtime
            })
            
    return history

@app.delete("/api/history/{filename}")
def delete_history(filename: str):
    """
    功能: 删除特定的历史记录
    输入: filename (str) - 物理文件名
    输出: {"status": "success", "id": "..."}
    业务逻辑: 物理删除 running_image_data 目录下的指定文件。包含基名检查以防止路径遍历攻击。
    """
    filename = os.path.basename(filename)
    file_path = RUNNING_IMAGE_DATA_DIR / filename
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    try:
        file_path.unlink()
        return {"status": "success", "id": filename}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
