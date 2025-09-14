from flask import request, jsonify
from functools import wraps
from services.firebase_service import get_firebase_service

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None

        # 헤더에서 토큰 가져오기
        if 'Authorization' in request.headers:
            token = request.headers['Authorization'].split(' ')[1]

        if not token:
            return jsonify({'message': '토큰이 필요합니다.'}), 401

        try:
            # Firebase ID Token 검증
            firebase_service = get_firebase_service()
            decoded_token = firebase_service.verify_id_token(token)
            firebase_uid = decoded_token['uid']  # Firebase UID 사용
        except Exception:
            return jsonify({'message': '토큰 인증에 실패하였습니다.'}), 401

        # Firebase UID를 user_id로 전달
        return f(firebase_uid, *args, **kwargs)
    return decorated