"""
Firebase Data Schemas
Firebase에 저장되는 데이터 구조를 정의하는 모듈
"""

from datetime import datetime
from typing import Dict, Any, Optional

# =============================================================================
# Users Collection Schemas
# =============================================================================

def create_user_schema(username: str, email: str) -> Dict[str, Any]:
    """
    사용자 생성 데이터 스키마

    Args:
        username: 사용자명
        email: 이메일

    Returns:
        dict: 사용자 데이터 스키마
    """
    return {
        'username': username,
        'email': email,
        'role': 'user',  # 기본 권한은 일반 유저
        'avatar': None,  # 초기 계정은 아바타 없음
        'created_at': datetime.now()
    }

def create_avatar_schema(origin_url: str, thumb_url: str, version: int) -> Dict[str, Any]:
    """
    아바타 데이터 스키마

    Args:
        origin_url: 원본 이미지 URL
        thumb_url: 썸네일 이미지 URL
        version: 버전 번호

    Returns:
        dict: 아바타 데이터 스키마
    """
    return {
        'origin': origin_url,
        'thumb': thumb_url,
        'version': version
    }

# =============================================================================
# Catches Collection Schemas
# =============================================================================

def create_catch_schema(user_ref, species_id: Optional[int] = None, images: Optional[Dict] = None,
                       detections: Optional[list] = None, task_id: Optional[str] = None) -> Dict[str, Any]:
    """
    물고기 기록 생성 데이터 스키마

    Args:
        user_ref: 사용자 참조
        species_id: 물고기 종 ID
        images: 이미지 데이터 (thumb_url, origin_url)
        detections: AI 검출 데이터
        task_id: 태스크 ID (UUID)

    Returns:
        dict: 물고기 기록 데이터 스키마
    """
    return {
        'user_ref': user_ref,
        'species_id': species_id,
        'images': images,
        'detect_data': detections,
        'catch_date': datetime.now(),
        'task_id': task_id,
        'fish_size_cm': None,
        'weight_kg': None,
        'length_cm': None,
        'latitude': None,
        'longitude': None,
        'memo': None,
        'last_updated': datetime.now()
    }

def create_manual_catch_schema(user_ref, photo_url: str, detections: list,
                              catch_date: datetime) -> Dict[str, Any]:
    """
    수동 물고기 기록 생성 데이터 스키마 (기존 이미지 업로드 방식)

    Args:
        user_ref: 사용자 참조
        photo_url: 사진 URL
        detections: 검출 데이터
        catch_date: 잡은 날짜

    Returns:
        dict: 수동 물고기 기록 데이터 스키마
    """
    return {
        'user_ref': user_ref,
        'photo_url': photo_url,
        'detect_data': detections,
        'catch_date': catch_date,
        'species_id': None,
        'task_id': None,
        'fish_size_cm': None,
        'weight_kg': None,
        'length_cm': None,
        'latitude': None,
        'longitude': None,
        'memo': None,
        'last_updated': datetime.now()
    }

# =============================================================================
# Posts Collection Schemas
# =============================================================================

def create_post_schema(user_ref, title: str, content: str,
                      images: Optional[list] = None, user_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    게시물 생성 데이터 스키마

    Args:
        user_ref: 사용자 참조
        title: 게시물 제목
        content: 게시물 내용
        images: 이미지 리스트 [{thumb_url, origin_url}, ...]
        user_info: 사용자 정보 임베딩 {username, user_id}

    Returns:
        dict: 게시물 데이터 스키마
    """
    return {
        'user_ref': user_ref,
        'title': title,
        'content': content,
        'images': images if images else [],
        'user_info': user_info or {},  # 사용자 정보 임베딩
        'created_at': datetime.now(),
        'updated_at': datetime.now(),
        'likes_count': 0,  # 좋아요 카운터 필드 추가
        'comments_count': 0  # 댓글 카운터 필드 추가
    }

# =============================================================================
# Comments Subcollection Schemas
# =============================================================================

def create_comment_schema(user_ref, content: str, user_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    댓글 생성 데이터 스키마

    Args:
        user_ref: 사용자 참조
        content: 댓글 내용
        user_info: 사용자 정보 임베딩 {username, user_id}

    Returns:
        dict: 댓글 데이터 스키마
    """
    return {
        'user_ref': user_ref,
        'content': content,
        'user_info': user_info or {},  # 사용자 정보 임베딩
        'created_at': datetime.now()
    }

# =============================================================================
# Likes Subcollection Schemas
# =============================================================================

def create_like_schema(username: str) -> Dict[str, Any]:
    """
    좋아요 생성 데이터 스키마

    Args:
        username: 사용자명

    Returns:
        dict: 좋아요 데이터 스키마
    """
    return {
        'username': username,
        'created_at': datetime.now()
    }