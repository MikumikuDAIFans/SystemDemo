import os
import requests

"""
功能: 前端第三方库离线下载工具
业务逻辑: 从国内 CDN (360 Baomitu) 批量下载 React、ReactDOM、Babel、Axios 等前端依赖，
         存放至 frontend/static/libs/ 目录，支持离线或内网开发环境。
"""

# Use relative path to ensure correctness
# backend/development_tool/download_libs.py -> backend/development_tool/../../frontend/static/libs
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
libs_dir = os.path.join(BASE_DIR, "frontend", "static", "libs")
print(f"Target directory: {libs_dir}")

os.makedirs(libs_dir, exist_ok=True)

# Using lib.baomitu.com (360 CDN) which is often more reliable in China
files = {
    "react.development.js": "https://lib.baomitu.com/react/18.2.0/umd/react.development.js",
    "react-dom.development.js": "https://lib.baomitu.com/react-dom/18.2.0/umd/react-dom.development.js",
    "babel.min.js": "https://lib.baomitu.com/babel-standalone/7.23.6/babel.min.js",
    "axios.min.js": "https://lib.baomitu.com/axios/1.6.7/axios.min.js"
}

# Fallback to unpkg if needed (commented out but good for reference)
# files_fallback = {
#     "react.development.js": "https://unpkg.com/react@18.2.0/umd/react.development.js",
#     # ...
# }

for name, url in files.items():
    print(f"Downloading {name} from {url}...")
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        with open(os.path.join(libs_dir, name), "wb") as f:
            f.write(resp.content)
        print(f"Saved {name}")
    except Exception as e:
        print(f"Failed to download {name}: {e}")
