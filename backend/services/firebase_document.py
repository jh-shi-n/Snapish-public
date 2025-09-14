"""
Firebase Document Service Layer
컬렉션별 CRUD 작업을 체계적으로 관리하는 모듈
"""

from datetime import datetime
from typing import Dict, List, Any, Optional
from google.cloud import firestore
from .firebase_service import get_firebase_service

firebase_service = get_firebase_service()

# =============================================================================
# Users Collection Functions
# =============================================================================

def create_user(user_data: Dict[str, Any], user_id: str = None) -> str:
    """
    새 사용자 생성

    Args:
        user_data: 사용자 정보
        user_id: 사용자 ID (Firebase UID 사용)

    Returns:
        str: 생성된 사용자 문서 ID
    """
    return firebase_service.create_document('users', user_data, user_id)

def get_user(user_id: str) -> Optional[Dict[str, Any]]:
    """
    사용자 정보 조회

    Args:
        user_id: 사용자 ID

    Returns:
        dict or None: 사용자 정보
    """
    return firebase_service.get_document('users', user_id)

def update_user(user_id: str, update_data: Dict[str, Any]) -> bool:
    """
    사용자 정보 업데이트

    Args:
        user_id: 사용자 ID
        update_data: 업데이트할 데이터

    Returns:
        bool: 성공 여부
    """
    return firebase_service.update_document('users', user_id, update_data)

def find_user_by_username(username: str) -> List[Dict[str, Any]]:
    """
    username으로 사용자 찾기

    Args:
        username: 사용자명

    Returns:
        list: 매칭되는 사용자 리스트
    """
    return firebase_service.query_collection('users', [('username', '==', username)])

# =============================================================================
# Catches Collection Functions
# =============================================================================

def create_catch(catch_data: Dict[str, Any]) -> str:
    """
    새 물고기 기록 생성

    Args:
        catch_data: 물고기 기록 데이터

    Returns:
        str: 생성된 문서 ID
    """
    return firebase_service.create_document('catches', catch_data)

def get_catch(catch_id: str) -> Optional[Dict[str, Any]]:
    """
    물고기 기록 조회

    Args:
        catch_id: 기록 ID

    Returns:
        dict or None: 물고기 기록 정보
    """
    return firebase_service.get_document('catches', str(catch_id))

def update_catch(catch_id: str, update_data: Dict[str, Any]) -> bool:
    """
    물고기 기록 업데이트

    Args:
        catch_id: 기록 ID
        update_data: 업데이트할 데이터

    Returns:
        bool: 성공 여부
    """
    return firebase_service.update_document('catches', str(catch_id), update_data)

def delete_catch(catch_id: str) -> bool:
    """
    물고기 기록 삭제

    Args:
        catch_id: 기록 ID

    Returns:
        bool: 성공 여부
    """
    return firebase_service.delete_document('catches', str(catch_id))

def get_user_catches(user_id: str) -> List[Dict[str, Any]]:
    """
    특정 사용자의 모든 물고기 기록 조회

    Args:
        user_id: 사용자 ID

    Returns:
        list: 물고기 기록 리스트
    """
    user_ref = firebase_service.db.collection('users').document(user_id)
    return firebase_service.query_collection('catches', [('user_ref', '==', user_ref)])

def get_recent_catches(user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    특정 사용자의 최근 물고기 기록 조회 (인덱스 최적화)

    Args:
        user_id: 사용자 ID
        limit: 조회할 개수

    Returns:
        list: 최근 물고기 기록 리스트
    """
    user_ref = firebase_service.db.collection('users').document(user_id)
    catches = firebase_service.query_collection(
        'catches',
        [('user_ref', '==', user_ref)],
        order_by='-catch_date',
        limit=limit
    )
    return catches

# =============================================================================
# Posts Collection Functions
# =============================================================================

def create_post(post_data: Dict[str, Any]) -> str:
    """
    새 게시물 생성

    Args:
        post_data: 게시물 데이터

    Returns:
        str: 생성된 게시물 ID
    """
    return firebase_service.create_document('posts', post_data)

def get_post(post_id: str) -> Optional[Dict[str, Any]]:
    """
    게시물 조회

    Args:
        post_id: 게시물 ID

    Returns:
        dict or None: 게시물 정보
    """
    return firebase_service.get_document('posts', str(post_id))

def update_post(post_id: str, update_data: Dict[str, Any]) -> bool:
    """
    게시물 업데이트

    Args:
        post_id: 게시물 ID
        update_data: 업데이트할 데이터

    Returns:
        bool: 성공 여부
    """
    return firebase_service.update_document('posts', str(post_id), update_data)

def delete_post(post_id: str) -> bool:
    """
    게시물 삭제

    Args:
        post_id: 게시물 ID

    Returns:
        bool: 성공 여부
    """
    return firebase_service.delete_document('posts', str(post_id))

def get_all_posts(order_by: str = '-created_at', limit: int = None, start_after=None) -> List[Dict[str, Any]]:
    """
    모든 게시물 조회 (페이지네이션 지원)

    Args:
        order_by: 정렬 기준 (기본: 최신순)
        limit: 조회할 개수
        start_after: 페이지네이션 시작점

    Returns:
        list: 게시물 리스트
    """
    return firebase_service.query_collection('posts', order_by=order_by, limit=limit, start_after=start_after)

def get_top_posts(limit: int = 5) -> List[Dict[str, Any]]:
    """
    인기 게시물 조회 (좋아요 많은 순)

    Args:
        limit: 조회할 개수

    Returns:
        list: 인기 게시물 리스트
    """
    return firebase_service.query_collection('posts', order_by='-likes_count', limit=limit)

# =============================================================================
# Likes/Comments Subcollection Functions
# =============================================================================

def toggle_like(post_id: str, username: str) -> Dict[str, Any]:
    """
    게시물 좋아요 토글 (트랜잭션 기반)

    Args:
        post_id: 게시물 ID
        username: 사용자명

    Returns:
        dict: 좋아요 상태 및 개수
    """
    from google.cloud.firestore import Transaction

    @firestore.transactional
    def toggle_like_transaction(transaction: Transaction):
        # 게시물 참조
        post_ref = firebase_service.db.collection('posts').document(str(post_id))
        like_ref = post_ref.collection('likes').document(username)

        # 기존 좋아요 확인
        like_doc = like_ref.get(transaction=transaction)
        post_doc = post_ref.get(transaction=transaction)

        if not post_doc.exists:
            raise ValueError(f"Post {post_id} not found")

        current_likes_count = post_doc.get('likes_count') or 0

        if like_doc.exists:
            # 좋아요 취소
            transaction.delete(like_ref)
            transaction.update(post_ref, {
                'likes_count': max(0, current_likes_count - 1)
            })
            return False, max(0, current_likes_count - 1)
        else:
            # 좋아요 추가
            like_data = {
                'username': username,
                'created_at': datetime.now()
            }
            transaction.set(like_ref, like_data)
            transaction.update(post_ref, {
                'likes_count': current_likes_count + 1
            })
            return True, current_likes_count + 1

    try:
        liked, likes_count = toggle_like_transaction(firebase_service.db.transaction())
        return {
            'liked': liked,
            'likes_count': likes_count
        }
    except Exception as e:
        # 트랜잭션 실패 시 기존 방식 폴백
        print(f"Transaction failed, falling back to legacy method: {e}")
        return toggle_like_legacy(post_id, username)

def toggle_like_legacy(post_id: str, username: str) -> Dict[str, Any]:
    """기존 좋아요 토글 방식 (폴백용)"""
    # 기존 좋아요 확인
    existing_likes = firebase_service.query_subcollection('posts', str(post_id), 'likes')
    user_liked = any(like['username'] == username for like in existing_likes)

    if user_liked:
        firebase_service.delete_subcollection_document('posts', str(post_id), 'likes', username)
        liked = False
    else:
        like_data = {
            'username': username,
            'created_at': datetime.now()
        }
        firebase_service.create_subcollection_document('posts', str(post_id), 'likes', like_data, username)
        liked = True

    # 좋아요 개수 업데이트
    updated_likes = firebase_service.query_subcollection('posts', str(post_id), 'likes')
    likes_count = len(updated_likes)
    firebase_service.update_document('posts', str(post_id), {'likes_count': likes_count})

    return {
        'liked': liked,
        'likes_count': likes_count
    }

def get_post_likes(post_id: str) -> List[Dict[str, Any]]:
    """
    게시물의 좋아요 목록 조회

    Args:
        post_id: 게시물 ID

    Returns:
        list: 좋아요 목록
    """
    return firebase_service.query_subcollection('posts', str(post_id), 'likes')

def add_comment(post_id: str, comment_data: Dict[str, Any]) -> str:
    """
    게시물에 댓글 추가 (트랜잭션 기반)

    Args:
        post_id: 게시물 ID
        comment_data: 댓글 데이터

    Returns:
        str: 생성된 댓글 ID
    """
    from google.cloud.firestore import Transaction

    @firestore.transactional
    def add_comment_transaction(transaction: Transaction):
        # 게시물 참조
        post_ref = firebase_service.db.collection('posts').document(str(post_id))
        comments_ref = post_ref.collection('comments')

        # 새 댓글 문서 생성
        comment_ref = comments_ref.document()

        # 현재 댓글 수 조회
        post_doc = post_ref.get(transaction=transaction)
        if not post_doc.exists:
            raise ValueError(f"Post {post_id} not found")

        current_comments_count = post_doc.get('comments_count') or 0

        # 댓글 추가 및 카운터 증가
        transaction.set(comment_ref, comment_data)
        transaction.update(post_ref, {
            'comments_count': current_comments_count + 1
        })

        return comment_ref.id

    try:
        comment_id = add_comment_transaction(firebase_service.db.transaction())
        return comment_id
    except Exception as e:
        # 트랜잭션 실패 시 기존 방식 폴백
        print(f"Comment transaction failed, falling back to legacy method: {e}")
        return add_comment_legacy(post_id, comment_data)

def add_comment_legacy(post_id: str, comment_data: Dict[str, Any]) -> str:
    """기존 댓글 추가 방식 (폴백용)"""
    comment_id = firebase_service.create_subcollection_document('posts', str(post_id), 'comments', comment_data)

    # 댓글 개수 업데이트
    comments = firebase_service.query_subcollection('posts', str(post_id), 'comments')
    comments_count = len(comments)
    firebase_service.update_document('posts', str(post_id), {'comments_count': comments_count})

    return comment_id

def get_post_comments(post_id: str) -> List[Dict[str, Any]]:
    """
    게시물의 댓글 목록 조회

    Args:
        post_id: 게시물 ID

    Returns:
        list: 댓글 목록
    """
    return firebase_service.query_subcollection('posts', str(post_id), 'comments')

# =============================================================================
# Fish Species Collection Functions
# =============================================================================

def get_fish_species_by_id(species_id: int) -> Optional[Dict[str, Any]]:
    """
    물고기 종 정보 조회

    Args:
        species_id: 종 ID

    Returns:
        dict or None: 물고기 종 정보
    """
    species_list = firebase_service.query_collection('fish_species', [('species_id', '==', species_id)])
    return species_list[0] if species_list else None

# =============================================================================
# Fishing Spots Collection Functions
# =============================================================================

def get_all_fishing_spots() -> List[Dict[str, Any]]:
    """
    모든 낚시 스팟 조회

    Returns:
        list: 낚시 스팟 리스트
    """
    return firebase_service.query_collection('fishing_spots')

def get_fishing_spot(spot_id: str) -> Optional[Dict[str, Any]]:
    """
    특정 낚시 스팟 조회

    Args:
        spot_id: 스팟 ID

    Returns:
        dict or None: 낚시 스팟 정보
    """
    return firebase_service.get_document('fishing_spots', str(spot_id))

# =============================================================================
# 배치 처리 및 최적화된 쿼리 함수들
# =============================================================================

def get_posts_with_user_catches_count(user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    특정 사용자의 게시물과 물고기 기록 수를 함께 조회 (최적화)

    Args:
        user_id: 사용자 ID
        limit: 조회할 게시물 개수

    Returns:
        list: 게시물과 기록 수 정보
    """
    user_ref = firebase_service.db.collection('users').document(user_id)

    # 사용자의 최신 게시물 조회
    posts = firebase_service.query_collection(
        'posts',
        [('user_ref', '==', user_ref)],
        order_by='-created_at',
        limit=limit
    )

    # 사용자의 총 물고기 기록 수 조회 (카운터 필드 사용)
    catches = firebase_service.query_collection(
        'catches',
        [('user_ref', '==', user_ref)],
        limit=1  # 개수만 필요하므로 하나만 조회
    )

    # 결과 조합
    for post in posts:
        post['user_catches_count'] = len(catches) if catches else 0

    return posts

def batch_update_post_counters(post_ids: List[str]) -> bool:
    """
    여러 게시물의 좋아요/댓글 카운터를 배치로 업데이트

    Args:
        post_ids: 게시물 ID 리스트

    Returns:
        bool: 성공 여부
    """
    if not post_ids or len(post_ids) > 100:
        return False

    operations = []

    for post_id in post_ids:
        # 실제 좋아요/댓글 수 계산
        likes = firebase_service.query_subcollection('posts', str(post_id), 'likes')
        comments = firebase_service.query_subcollection('posts', str(post_id), 'comments')

        # 배치 업데이트 작업 추가
        post_ref = firebase_service.db.collection('posts').document(str(post_id))
        operations.append({
            'type': 'update',
            'ref': post_ref,
            'data': {
                'likes_count': len(likes),
                'comments_count': len(comments)
            }
        })

    return firebase_service.batch_write_operations(operations)