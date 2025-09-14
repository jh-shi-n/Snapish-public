"""
Firebase Firestore Service Layer for Snapish Application
기존 MySQL SQLAlchemy 코드를 Firebase Firestore로 변환하기 위한 서비스 레이어
"""

import firebase_admin
from firebase_admin import credentials, firestore, storage, auth
from datetime import datetime
from typing import Dict, List, Any, Optional
import os
from decimal import Decimal
from PIL import Image
import uuid
import io

class FirebaseService:
    """Firebase Firestore 기본 CRUD 연산을 제공하는 서비스 클래스"""

    def __init__(self, credentials_json: str, database_id: str = 'snapish-test'):
        """
        Firebase 서비스 초기화

        Args:
            credentials_json: Firebase 서비스 계정 키 JSON 문자열
            database_id: Firestore 데이터베이스 ID
        """
        # Firebase 초기화 (중복 초기화 방지)
        if not firebase_admin._apps:
            import json
            cred_dict = json.loads(credentials_json)
            cred = credentials.Certificate(cred_dict)
            firebase_admin.initialize_app(cred)

        self.db = firestore.client(database_id=database_id)

        # Firebase Storage bucket 초기화
        bucket_url = os.getenv('FIREBASE_BUCKET_URL')
        if bucket_url:
            self.bucket = storage.bucket(bucket_url.replace('gs://', ''))
        else:
            raise ValueError("FIREBASE_BUCKET_URL 환경변수가 설정되지 않았습니다.")

    def _convert_datetime_to_timestamp(self, dt: datetime) -> Optional[datetime]:
        """datetime 객체를 Firebase timestamp로 변환"""
        return dt if dt else None

    def _convert_decimal_to_float(self, decimal_val: Optional[Decimal]) -> Optional[float]:
        """Decimal 객체를 float로 변환"""
        return float(decimal_val) if decimal_val is not None else None

    # 기본 CRUD 연산
    def create_document(self, collection_name: str, doc_data: Dict[str, Any], doc_id: str = None) -> str:
        """
        문서 생성

        Args:
            collection_name: 컬렉션 이름
            doc_data: 문서 데이터
            doc_id: 문서 ID (없으면 자동 생성)

        Returns:
            생성된 문서 ID
        """
        if doc_id:
            self.db.collection(collection_name).document(doc_id).set(doc_data)
            return doc_id
        else:
            doc_ref = self.db.collection(collection_name).add(doc_data)
            return doc_ref[1].id

    def get_document(self, collection_name: str, doc_id: str) -> Optional[Dict[str, Any]]:
        """
        문서 조회

        Args:
            collection_name: 컬렉션 이름
            doc_id: 문서 ID

        Returns:
            문서 데이터 또는 None
        """
        doc = self.db.collection(collection_name).document(doc_id).get()
        if doc.exists:
            data = doc.to_dict()
            data['id'] = doc.id
            return data
        return None

    def update_document(self, collection_name: str, doc_id: str, update_data: Dict[str, Any]) -> bool:
        """
        문서 업데이트

        Args:
            collection_name: 컬렉션 이름
            doc_id: 문서 ID
            update_data: 업데이트할 데이터

        Returns:
            성공 여부
        """
        try:
            self.db.collection(collection_name).document(doc_id).update(update_data)
            return True
        except Exception:
            return False

    def delete_document(self, collection_name: str, doc_id: str) -> bool:
        """
        문서 삭제

        Args:
            collection_name: 컬렉션 이름
            doc_id: 문서 ID

        Returns:
            성공 여부
        """
        try:
            self.db.collection(collection_name).document(doc_id).delete()
            return True
        except Exception:
            return False

    def query_collection(self, collection_name: str, filters: List[tuple] = None,
                        order_by: str = None, limit: int = None, start_after=None) -> List[Dict[str, Any]]:
        """
        컬렉션 쿼리 (페이지네이션 지원)

        Args:
            collection_name: 컬렉션 이름
            filters: 필터 조건 리스트 [(field, operator, value), ...]
            order_by: 정렬 필드
            limit: 결과 개수 제한
            start_after: 페이지네이션 시작점 (DocumentSnapshot)

        Returns:
            문서 리스트
        """
        query = self.db.collection(collection_name)

        # 필터 적용
        if filters:
            for field, operator, value in filters:
                query = query.where(filter=firestore.FieldFilter(field, operator, value))

        # 정렬 적용
        if order_by:
            if order_by.startswith('-'):
                query = query.order_by(order_by[1:], direction=firestore.Query.DESCENDING)
            else:
                query = query.order_by(order_by, direction=firestore.Query.ASCENDING)

        # 페이지네이션 커서 적용
        if start_after:
            query = query.start_after(start_after)

        # 제한 적용
        if limit:
            query = query.limit(limit)

        # 결과 반환
        docs = query.stream()
        results = []
        for doc in docs:
            data = doc.to_dict()
            data['id'] = doc.id
            results.append(data)

        return results

    def batch_get_documents(self, doc_refs: List) -> List[Optional[Dict[str, Any]]]:
        """
        배치로 여러 문서 조회 (최대 100개)

        Args:
            doc_refs: DocumentReference 리스트

        Returns:
            문서 데이터 리스트 (존재하지 않는 문서는 None)
        """
        if not doc_refs:
            return []

        # Firestore 배치 get 제한: 100개
        if len(doc_refs) > 100:
            raise ValueError("배치 조회는 최대 100개 문서까지 가능합니다")

        docs = self.db.get_all(doc_refs)
        results = []
        for doc in docs:
            if doc.exists:
                data = doc.to_dict()
                data['id'] = doc.id
                results.append(data)
            else:
                results.append(None)

        return results

    def batch_write_operations(self, operations: List[Dict[str, Any]]) -> bool:
        """
        배치 쓰기 작업 수행

        Args:
            operations: 작업 리스트 [{'type': 'create|update|delete', 'ref': doc_ref, 'data': dict}, ...]

        Returns:
            성공 여부
        """
        if not operations:
            return True

        # Firestore 배치 write 제한: 500개
        if len(operations) > 500:
            raise ValueError("배치 쓰기는 최대 500개 작업까지 가능합니다")

        try:
            batch = self.db.batch()

            for op in operations:
                op_type = op['type']
                doc_ref = op['ref']

                if op_type == 'create' or op_type == 'set':
                    batch.set(doc_ref, op['data'])
                elif op_type == 'update':
                    batch.update(doc_ref, op['data'])
                elif op_type == 'delete':
                    batch.delete(doc_ref)
                else:
                    raise ValueError(f"지원하지 않는 작업 타입: {op_type}")

            batch.commit()
            return True
        except Exception:
            return False

    def query_collection_group(self, collection_group_name: str, filters: List[tuple] = None) -> List[Dict[str, Any]]:
        """
        컬렉션 그룹 쿼리 (서브컬렉션 검색용)

        Args:
            collection_group_name: 컬렉션 그룹 이름
            filters: 필터 조건

        Returns:
            문서 리스트
        """
        query = self.db.collection_group(collection_group_name)

        if filters:
            for field, operator, value in filters:
                query = query.where(filter=firestore.FieldFilter(field, operator, value))

        docs = query.stream()
        results = []
        for doc in docs:
            data = doc.to_dict()
            data['id'] = doc.id
            results.append(data)

        return results

    # 서브컬렉션 전용 메서드
    def create_subcollection_document(self, parent_collection: str, parent_doc_id: str,
                                    subcollection: str, doc_data: Dict[str, Any], doc_id: str = None) -> str:
        """
        서브컬렉션 문서 생성

        Args:
            parent_collection: 부모 컬렉션 이름
            parent_doc_id: 부모 문서 ID
            subcollection: 서브컬렉션 이름
            doc_data: 문서 데이터
            doc_id: 문서 ID (없으면 자동 생성)

        Returns:
            생성된 문서 ID
        """
        subcol_ref = self.db.collection(parent_collection).document(parent_doc_id).collection(subcollection)

        if doc_id:
            subcol_ref.document(doc_id).set(doc_data)
            return doc_id
        else:
            doc_ref = subcol_ref.add(doc_data)
            return doc_ref[1].id

    def query_subcollection(self, parent_collection: str, parent_doc_id: str,
                           subcollection: str, filters: List[tuple] = None) -> List[Dict[str, Any]]:
        """
        서브컬렉션 쿼리

        Args:
            parent_collection: 부모 컬렉션 이름
            parent_doc_id: 부모 문서 ID
            subcollection: 서브컬렉션 이름
            filters: 필터 조건

        Returns:
            문서 리스트
        """
        query = self.db.collection(parent_collection).document(parent_doc_id).collection(subcollection)

        if filters:
            for field, operator, value in filters:
                query = query.where(filter=firestore.FieldFilter(field, operator, value))

        docs = query.stream()
        results = []
        for doc in docs:
            data = doc.to_dict()
            data['id'] = doc.id
            results.append(data)

        return results

    def delete_subcollection_document(self, parent_collection: str, parent_doc_id: str,
                                    subcollection: str, doc_id: str) -> bool:
        """
        서브컬렉션 문서 삭제

        Args:
            parent_collection: 부모 컬렉션 이름
            parent_doc_id: 부모 문서 ID
            subcollection: 서브컬렉션 이름
            doc_id: 문서 ID

        Returns:
            성공 여부
        """
        try:
            self.db.collection(parent_collection).document(parent_doc_id).collection(subcollection).document(doc_id).delete()
            return True
        except Exception:
            return False

    # Firebase Storage 관련 메서드들
    def generate_task_id(self) -> str:
        """고유한 task_id 생성"""
        return str(uuid.uuid4())

    def create_thumbnail_and_original(self, image_data: bytes, max_thumb_size: int = 300) -> tuple:
        """
        원본 이미지와 썸네일 생성

        Args:
            image_data: 이미지 바이트 데이터
            max_thumb_size: 썸네일 최대 크기

        Returns:
            tuple: (original_data, thumbnail_data)
        """
        # 원본 이미지
        original = Image.open(io.BytesIO(image_data)).convert('RGB')

        # 원본 이미지를 바이트로 변환
        original_io = io.BytesIO()
        original.save(original_io, format='JPEG', quality=95)
        original_data = original_io.getvalue()

        # 썸네일 생성 (비율 유지하며 최대 크기 제한)
        thumbnail = original.copy()
        thumbnail.thumbnail((max_thumb_size, max_thumb_size), Image.Resampling.LANCZOS)

        # 썸네일을 바이트로 변환
        thumb_io = io.BytesIO()
        thumbnail.save(thumb_io, format='JPEG', quality=85)
        thumb_data = thumb_io.getvalue()

        return original_data, thumb_data

    def create_storage_paths(self, category: str, task_id: str, original_filename: str) -> tuple:
        """
        Storage 경로 생성

        Args:
            category: 'predicts' or 'posts'
            task_id: 고유 태스크 ID
            original_filename: 원본 파일명

        Returns:
            tuple: (origin_path, thumb_path)
        """
        file_ext = os.path.splitext(original_filename)[1] if original_filename else '.jpg'
        base_name = str(uuid.uuid4())

        origin_path = f"images/{category}/{task_id}/origin_{base_name}{file_ext}"
        thumb_path = f"images/{category}/{task_id}/thumb_{base_name}.jpg"

        return origin_path, thumb_path

    def upload_image_to_storage(self, image_data: bytes, storage_path: str, content_type: str = 'image/jpeg') -> str:
        """
        Firebase Storage에 이미지 업로드

        Args:
            image_data: 이미지 바이트 데이터
            storage_path: Storage 내 경로
            content_type: 콘텐츠 타입

        Returns:
            public URL
        """
        blob = self.bucket.blob(storage_path)
        blob.upload_from_string(image_data, content_type=content_type)
        blob.make_public()
        return blob.public_url

    def upload_images_with_thumbnail(self, image_data: bytes, category: str, task_id: str, original_filename: str) -> Dict[str, str]:
        """
        원본 이미지와 썸네일을 Storage에 업로드

        Args:
            image_data: 이미지 바이트 데이터
            category: 'predicts' or 'posts'
            task_id: 고유 태스크 ID
            original_filename: 원본 파일명

        Returns:
            dict: {'thumb_url': str, 'origin_url': str}
        """
        # 원본 및 썸네일 생성
        original_data, thumbnail_data = self.create_thumbnail_and_original(image_data)

        # Storage 경로 생성
        origin_path, thumb_path = self.create_storage_paths(category, task_id, original_filename)

        # 원본 파일 확장자에 따른 content-type 설정
        file_ext = os.path.splitext(original_filename)[1].lower() if original_filename else '.jpg'
        if file_ext in ['.png']:
            origin_content_type = 'image/png'
        elif file_ext in ['.webp']:
            origin_content_type = 'image/webp'
        else:
            origin_content_type = 'image/jpeg'

        # Storage에 업로드
        origin_url = self.upload_image_to_storage(original_data, origin_path, origin_content_type)
        thumb_url = self.upload_image_to_storage(thumbnail_data, thumb_path, 'image/jpeg')

        return {
            'thumb_url': thumb_url,
            'origin_url': origin_url
        }

    def create_avatar_thumbnail(self, image_data: bytes) -> tuple:
        """
        아바타용 썸네일 생성 (100x100px 고정)

        Args:
            image_data: 이미지 바이트 데이터

        Returns:
            tuple: (original_data, thumbnail_data)
        """
        # 원본 이미지
        original = Image.open(io.BytesIO(image_data)).convert('RGB')

        # 원본 이미지를 바이트로 변환 (JPEG, 95% 품질)
        original_io = io.BytesIO()
        original.save(original_io, format='JPEG', quality=95)
        original_data = original_io.getvalue()

        # 100x100px 정사각형 썸네일 생성
        # 중앙 크롭 방식으로 정사각형 만들기
        width, height = original.size
        min_dimension = min(width, height)

        # 중앙에서 정사각형으로 자르기
        left = (width - min_dimension) // 2
        top = (height - min_dimension) // 2
        right = left + min_dimension
        bottom = top + min_dimension

        square_img = original.crop((left, top, right, bottom))

        # 100x100으로 리사이즈
        thumbnail = square_img.resize((100, 100), Image.Resampling.LANCZOS)

        # 썸네일을 바이트로 변환
        thumb_io = io.BytesIO()
        thumbnail.save(thumb_io, format='JPEG', quality=85)
        thumb_data = thumb_io.getvalue()

        return original_data, thumb_data

    def upload_avatar_with_thumbnail(self, image_data: bytes, user_id: str, current_version: int = 0) -> Dict[str, Any]:
        """
        아바타 이미지 업로드 (원본 + 100x100 썸네일)

        Args:
            image_data: 이미지 바이트 데이터
            user_id: 사용자 ID
            current_version: 현재 버전 (기존 아바타가 있는 경우)

        Returns:
            dict: {'origin': str, 'thumb': str, 'version': int}
        """
        # 새 버전 계산
        new_version = current_version + 1

        # 원본 및 썸네일 생성
        original_data, thumbnail_data = self.create_avatar_thumbnail(image_data)

        # Storage 경로 생성
        origin_path = f"avatars/origin_{user_id}_v{new_version}.jpg"
        thumb_path = f"avatars/thumb_{user_id}_v{new_version}.jpg"

        # Storage에 업로드
        origin_url = self.upload_image_to_storage(original_data, origin_path, 'image/jpeg')
        thumb_url = self.upload_image_to_storage(thumbnail_data, thumb_path, 'image/jpeg')

        return {
            'origin': origin_url,
            'thumb': thumb_url,
            'version': new_version
        }

    def delete_image_from_storage(self, storage_path: str) -> bool:
        """
        Storage에서 이미지 삭제

        Args:
            storage_path: Storage 내 경로

        Returns:
            성공 여부
        """
        try:
            blob = self.bucket.blob(storage_path)
            blob.delete()
            return True
        except Exception:
            return False

    # =============================================================================
    # Firebase Auth 관련 메서드들
    # =============================================================================

    def create_user_with_email_and_password(self, email: str, password: str, **kwargs) -> Dict[str, Any]:
        """
        Firebase Auth에 사용자 생성

        Args:
            email: 사용자 이메일
            password: 사용자 패스워드
            **kwargs: 추가 사용자 정보 (display_name 등)

        Returns:
            dict: {'uid': str, 'email': str, 'display_name': str}
        """
        try:
            user_record = auth.create_user(
                email=email,
                password=password,
                **kwargs
            )
            return {
                'uid': user_record.uid,
                'email': user_record.email,
                'display_name': user_record.display_name
            }
        except Exception as e:
            raise Exception(f"Firebase Auth 사용자 생성 실패: {str(e)}")

    def verify_id_token(self, id_token: str) -> Dict[str, Any]:
        """
        Firebase ID Token 검증

        Args:
            id_token: Firebase ID Token

        Returns:
            dict: 검증된 토큰 정보 (uid, email 등 포함)
        """
        try:
            decoded_token = auth.verify_id_token(id_token)
            return decoded_token
        except Exception as e:
            raise Exception(f"ID Token 검증 실패: {str(e)}")

    def get_user_by_uid(self, uid: str) -> Dict[str, Any]:
        """
        Firebase Auth에서 UID로 사용자 조회

        Args:
            uid: Firebase 사용자 UID

        Returns:
            dict: 사용자 정보
        """
        try:
            user_record = auth.get_user(uid)
            return {
                'uid': user_record.uid,
                'email': user_record.email,
                'display_name': user_record.display_name,
                'email_verified': user_record.email_verified
            }
        except Exception as e:
            raise Exception(f"사용자 조회 실패: {str(e)}")

    def get_user_by_email(self, email: str) -> Dict[str, Any]:
        """
        Firebase Auth에서 이메일로 사용자 조회

        Args:
            email: 사용자 이메일

        Returns:
            dict: 사용자 정보
        """
        try:
            user_record = auth.get_user_by_email(email)
            return {
                'uid': user_record.uid,
                'email': user_record.email,
                'display_name': user_record.display_name,
                'email_verified': user_record.email_verified
            }
        except Exception as e:
            raise Exception(f"사용자 조회 실패: {str(e)}")

    def delete_user(self, uid: str) -> bool:
        """
        Firebase Auth에서 사용자 삭제

        Args:
            uid: Firebase 사용자 UID

        Returns:
            bool: 삭제 성공 여부
        """
        try:
            auth.delete_user(uid)
            return True
        except Exception as e:
            raise Exception(f"사용자 삭제 실패: {str(e)}")

# Firebase 서비스 싱글톤 인스턴스 (환경변수에서 자격증명 경로 가져옴)
firebase_service = None

def get_firebase_service() -> FirebaseService:
    """Firebase 서비스 인스턴스 반환"""
    global firebase_service
    if firebase_service is None:
        # 환경변수에서 자격증명 JSON 가져오기
        credentials_json = os.getenv('FIREBASE_CREDENTIALS')

        if not credentials_json:
            raise ValueError("FIREBASE_CREDENTIALS 환경변수가 설정되지 않았습니다. Firebase 자격증명이 필요합니다.")

        firebase_service = FirebaseService(credentials_json)

    return firebase_service