import requests
import base64
import os
import json
import urllib3
from fastapi import HTTPException

"""
功能: 智能提示词反推服务
业务逻辑: 调用 SiliconFlow 视觉大模型 (VLM) API，解析图片内容并生成通用的 AI 图像生成提示词，
         供 Qwen/Gemini 等多模型引擎使用。
"""

# 禁用不安全请求警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def encode_image_base64(image_content):
    """
    功能: 将原始图片字节流编码为 Base64 字符串
    输入: image_content (bytes) - 图片原始二进制内容
    输出: str - Base64 编码后的字符串
    业务逻辑: 使用标准 base64 库进行编码并转换为 UTF-8 字符串，以便嵌入 JSON 请求体。
    """
    return base64.b64encode(image_content).decode('utf-8')

def extract_prompt(image_content, api_key, model, system_prompt_path, default_sys_prompt="You are a technical assistant. Your task is to analyze images and provide technical Stable Diffusion prompts. IMPORTANT: Output ONLY the prompt text. No conversational filler, no tags, no markdown formatting."):
    """
    功能: 从图片中提取出技术性的 AI 图像生成提示词 (Visual Prompt Extraction)
    输入: 
      image_content (bytes) - 图片输入流
      api_key (str) - SiliconFlow 密钥
      model (str) - 指定的视觉模型 ID
      system_prompt_path (str) - 系统引导词文件的路径 (syspt.txt)
    输出: str - AI 生成的提示词文本
    业务逻辑: 
      1. 加载系统引导词 (优先使用 syspt.txt 内容，若失败则回退默认提示词)。
      2. 将输入图转为 Base64 格式并组装 API 要求的 image_url Payload。
      3. 发送聊天补全请求到 SiliconFlow 接入点。
      4. 强制要求模型仅输出提示词内容，过滤所有对话式废话。
      5. 忽略本地代理限制 (绕过 proxies) 以确通信稳定。
    """
    
    if not api_key:
        raise HTTPException(status_code=500, detail="API Key not configured")

    # 优先从物理文件读取系统引导逻辑
    sys_prompt_content = default_sys_prompt
    if os.path.exists(system_prompt_path):
        try:
            with open(system_prompt_path, 'r', encoding='utf-8') as f:
                sys_prompt_content = f.read()
        except: pass
    
    base64_image = encode_image_base64(image_content)
    
    # 构建 SiliconFlow 标准视觉模型请求格式
    url = "https://api.siliconflow.cn/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Connection": "close"
    }
    
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": sys_prompt_content
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{base64_image}"
                        }
                    },
                    {
                        "type": "text",
                        "text": "Analyze this image and generate a technical prompt for Stable Diffusion. Return ONLY the prompt text. No introduction, no explanations, no markdown formatting."
                    }
                ]
            }
        ],
        "temperature": 0.7,
        "max_tokens": 512
    }
    
    proxies = {"http": None, "https": None} # 绕过系统代理
    
    # 调试日志: 打印 payload 摘要 (截断 Base64 图片数据)
    payload_log = json.loads(json.dumps(payload))
    for msg in payload_log.get("messages", []):
        if isinstance(msg.get("content"), list):
            for item in msg["content"]:
                if item.get("type") == "image_url":
                    url_val = item["image_url"]["url"]
                    item["image_url"]["url"] = url_val[:50] + "...[truncated]"
    print(f"\n{'='*60}")
    print(f"[PromptService] 提示词提取请求 Payload:")
    print(json.dumps(payload_log, indent=2, ensure_ascii=False))
    print(f"{'='*60}")
    
    try:
        response = requests.post(
            url, 
            headers=headers, 
            json=payload, 
            verify=False, 
            timeout=60,
            proxies=proxies
        )
        
        print(f"[PromptService] 响应状态码: {response.status_code}")
        response.raise_for_status()
        result = response.json()
        print(f"[PromptService] 响应内容: {json.dumps(result, indent=2, ensure_ascii=False)[:500]}")
        
        prompt = ""
        if "choices" in result and len(result["choices"]) > 0:
            prompt = result["choices"][0]["message"]["content"]
            
        return prompt.strip()

    except requests.exceptions.RequestException as e:
        error_detail = str(e)
        if hasattr(e, 'response') and e.response is not None:
             error_detail += f" Response: {e.response.text}"
        print(f"[PromptService] ❌ 请求异常: {error_detail}")
        raise HTTPException(status_code=500, detail=f"Prompt extraction failed: {error_detail}")
    except Exception as e:
        print(f"[PromptService] ❌ 未知异常: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
