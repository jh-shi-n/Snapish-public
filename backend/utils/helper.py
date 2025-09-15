"""
Helper utility functions for data conversion and formatting
"""

def convert_list_to_string(data):
    """
    배열 데이터를 문자열로 변환하는 헬퍼 함수

    Args:
        data: 변환할 데이터 (list, str, or other)

    Returns:
        str: 변환된 문자열
    """
    if isinstance(data, list):
        return ', '.join(data) if data else ''
    elif isinstance(data, str):
        return data
    else:
        return ''

def format_firebase_date(date_value):
    """
    Firebase 타임스탬프를 문자열로 변환하는 헬퍼 함수

    Args:
        date_value: Firebase timestamp, datetime object, or string

    Returns:
        str or None: 포맷된 날짜 문자열 (YYYY-MM-DD) 또는 None
    """
    if date_value is None:
        return None

    try:
        # Firebase 타임스탬프인 경우
        if hasattr(date_value, 'to_pydatetime'):
            return date_value.to_pydatetime().strftime('%Y-%m-%d')
        # Python datetime 객체인 경우
        elif hasattr(date_value, 'strftime'):
            return date_value.strftime('%Y-%m-%d')
        # 문자열인 경우
        elif isinstance(date_value, str):
            return date_value
        else:
            return None
    except Exception as e:
        print(f"Date formatting error: {e}")
        return None