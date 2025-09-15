from ai_engine import get_model
from routes.route import set_route
from config import BaseConfig
from flask import Flask
from flask_cors import CORS
from utils.memory_cache import initialize_memory_cache
import os

# Initialize variables
AI_MODEL_URL = os.getenv('AI_MODEL_URL')

model, device = get_model(AI_MODEL_URL)

# 앱 실행 전 메모리 캐시 초기화
initialize_memory_cache()

def create_app():
    app = Flask(__name__)
    
    app.config.from_object(BaseConfig)
    BaseConfig.init_app(app)
    
    # CORS (Cross-origin resource sharing) 설정 - 환경에 따라 동적 설정
    if os.getenv('FLY_APP_NAME'):  # Production 환경
        allowed_origins = [
            'https://snapish.vercel.app',
            'https://snapish-git-release-v2-firebase-jh-shi-ns-projects.vercel.app',
            'https://snapish-26mdmd0zj-jh-shi-ns-projects.vercel.app'
        ]
    else:  # Development 환경
        allowed_origins = [
            'http://localhost:5000',
            'http://localhost:8080',
            'http://localhost:3000',
            'http://127.0.0.1:5000',
            'http://127.0.0.1:8080',
            'http://127.0.0.1:3000'
        ]

    CORS(app, resources={r"/*": {
        "origins": allowed_origins,
        "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "Authorization"]
    }}, supports_credentials=True)

    # 엔드포인트 등록
    set_route(app, model, device)
    
    return app
        
# Waitress 서버용 앱 인스턴스 생성
app = create_app()

if __name__ == '__main__':
    # 개발 환경에서만 Flask 내장 서버 사용
    app.run(host='0.0.0.0', port=8080, debug=False)