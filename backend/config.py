# config.py
from dotenv import load_dotenv
import os

basedir = os.path.abspath(os.path.dirname(__file__))

# Call .env file
load_dotenv()

class BaseConfig(object):
    # 환경 감지 (fly.io에서는 FLY_APP_NAME 환경변수 존재)
    if os.getenv('FLY_APP_NAME'):
        # Production (fly.io)
        BASE_URL = f"https://{os.getenv('FLY_APP_NAME')}.fly.dev"
    else:
        # Development (로컬)
        BASE_URL = "http://localhost"

    # Upload directory setup
    UPLOAD_FOLDER = 'uploads'
    AVATAR_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'avatars')

    # Client-allowed extension setup
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

    # Initialize directory : upload folder
    @staticmethod
    def init_app(app):
        """
        Ensure necessary folders exist
        """
        os.makedirs(BaseConfig.UPLOAD_FOLDER, exist_ok=True)
        os.makedirs(BaseConfig.AVATAR_UPLOAD_FOLDER, exist_ok=True)
        
    # AI model config
    os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"
    CONF_SCORE = 0.5
    
    # Firebase settings
    FIREBASE_CREDENTIALS = os.getenv('FIREBASE_CREDENTIALS')
    FIREBASE_DATABASE_ID = 'snapish-test'
    
    # Os environment
    SECRET_KEY = os.getenv('SECRET_KEY')