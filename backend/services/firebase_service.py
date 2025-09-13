"""
Firebase Firestore Service Layer for Snapish Application
기존 MySQL SQLAlchemy 코드를 Firebase Firestore로 변환하기 위한 서비스 레이어
"""

import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime
from typing import Dict, List, Any, Optional
import os
from decimal import Decimal

class FirebaseService:
    """Firebase Firestore 기본 CRUD 연산을 제공하는 서비스 클래스"""

    def __init__(self, credentials_path: str, database_id: str = 'snapish-test'):
        """
        Firebase 서비스 초기화

        Args:
            credentials_path: Firebase 서비스 계정 키 파일 경로
            database_id: Firestore 데이터베이스 ID
        """
        # Firebase 초기화 (중복 초기화 방지)
        if not firebase_admin._apps:
            cred = credentials.Certificate(credentials_path)
            firebase_admin.initialize_app(cred)

        self.db = firestore.client(database_id=database_id)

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
                        order_by: str = None, limit: int = None) -> List[Dict[str, Any]]:
        """
        컬렉션 쿼리

        Args:
            collection_name: 컬렉션 이름
            filters: 필터 조건 리스트 [(field, operator, value), ...]
            order_by: 정렬 필드
            limit: 결과 개수 제한

        Returns:
            문서 리스트
        """
        query = self.db.collection(collection_name)

        # 필터 적용
        if filters:
            for field, operator, value in filters:
                query = query.where(field, operator, value)

        # 정렬 적용
        if order_by:
            if order_by.startswith('-'):
                query = query.order_by(order_by[1:], direction=firestore.Query.DESCENDING)
            else:
                query = query.order_by(order_by, direction=firestore.Query.ASCENDING)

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
                query = query.where(field, operator, value)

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
                query = query.where(field, operator, value)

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

# Firebase 서비스 싱글톤 인스턴스 (환경변수에서 자격증명 경로 가져옴)
firebase_service = None

def get_firebase_service() -> FirebaseService:
    """Firebase 서비스 인스턴스 반환"""
    global firebase_service
    if firebase_service is None:
        # 환경변수에서 자격증명 경로 가져오기
        credentials_path = os.getenv('FIREBASE_CREDENTIALS_PATH')

        if not credentials_path:
            raise ValueError("FIREBASE_CREDENTIALS_PATH 환경변수가 설정되지 않았습니다. Firebase 자격증명이 필요합니다.")

        firebase_service = FirebaseService(credentials_path)

    return firebase_service