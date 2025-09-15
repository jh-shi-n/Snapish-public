"""
Memory Cache Module
정적 데이터를 메모리에 캐싱하는 모듈
"""

from .data_loader import load_fish_species, load_tidal_observations, load_fishing_places

# 전역 데이터 캐시
_fish_species_cache = None
_tidal_observations_cache = None
_fishing_places_cache = None

def initialize_memory_cache():
    """메모리 캐시 초기화"""
    global _fish_species_cache, _tidal_observations_cache, _fishing_places_cache

    print("=" * 50)
    print("정적 데이터 메모리 캐싱 시작...")
    print("=" * 50)

    try:
        _fish_species_cache = load_fish_species()
        _tidal_observations_cache = load_tidal_observations()
        _fishing_places_cache = load_fishing_places()

        print("=" * 50)
        print("메모리 캐시 초기화 완료:")
        print(f"- 어종: {len(_fish_species_cache)}개")
        print(f"- 관측소: {len(_tidal_observations_cache)}개")
        print(f"- 낚시터: {len(_fishing_places_cache)}개")
        print("=" * 50)

        return True

    except Exception as e:
        print(f"메모리 캐시 초기화 실패: {e}")
        print("Firebase를 폴백으로 사용합니다.")
        return False

def get_fish_species_data():
    """어종 데이터 조회"""
    return _fish_species_cache

def get_tidal_observations_data():
    """관측소 데이터 조회"""
    return _tidal_observations_cache

def get_fishing_places_data():
    """낚시터 데이터 조회"""
    return _fishing_places_cache

def is_cache_initialized():
    """캐시 초기화 상태 확인"""
    return (_fish_species_cache is not None and
            _tidal_observations_cache is not None and
            _fishing_places_cache is not None)