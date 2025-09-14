"""
Data Loader Module
JSON 파일에서 정적 데이터를 로드하는 모듈
"""

import json
import os
from typing import Dict, List, Any

def load_fish_species(data_dir: str = "data") -> Dict[int, Dict[str, Any]]:
    """
    fishing_species_v1.json을 species_id 키 딕셔너리로 로드

    Args:
        data_dir: 데이터 폴더 경로

    Returns:
        dict: species_id를 키로 하는 어종 정보 딕셔너리
    """
    file_path = os.path.join(data_dir, "fishing_species_v1.json")

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        species_dict = {}
        for species in data["fish_species"]:
            species_dict[species["species_id"]] = species

        print(f"어종 데이터 로드 완료: {len(species_dict)}개")
        return species_dict

    except FileNotFoundError:
        print(f"어종 데이터 파일을 찾을 수 없습니다: {file_path}")
        return {}
    except Exception as e:
        print(f"어종 데이터 로드 실패: {e}")
        return {}

def load_tidal_observations(data_dir: str = "data") -> List[Dict[str, Any]]:
    """
    tidal_observations.json을 리스트로 로드

    Args:
        data_dir: 데이터 폴더 경로

    Returns:
        list: 조위 관측소 정보 리스트
    """
    file_path = os.path.join(data_dir, "tidal_observations.json")

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        observations = data["result"]["data"]
        print(f"조위 관측소 데이터 로드 완료: {len(observations)}개")
        return observations

    except FileNotFoundError:
        print(f"조위 관측소 데이터 파일을 찾을 수 없습니다: {file_path}")
        return []
    except Exception as e:
        print(f"조위 관측소 데이터 로드 실패: {e}")
        return []

def load_fishing_places(data_dir: str = "data") -> Dict[int, Dict[str, Any]]:
    """
    fishing_place_v1.json을 fishing_place_id 키 딕셔너리로 로드

    Args:
        data_dir: 데이터 폴더 경로

    Returns:
        dict: fishing_place_id를 키로 하는 낚시터 정보 딕셔너리
    """
    file_path = os.path.join(data_dir, "fishing_place_v1.json")

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        places_dict = {}
        for place in data["fishing"]:
            places_dict[place["fishing_place_id"]] = place

        print(f"낚시터 데이터 로드 완료: {len(places_dict)}개")
        return places_dict

    except FileNotFoundError:
        print(f"낚시터 데이터 파일을 찾을 수 없습니다: {file_path}")
        return {}
    except Exception as e:
        print(f"낚시터 데이터 로드 실패: {e}")
        return {}