/**
 * UTC 시간을 한국시간(KST)으로 변환하여 표시하는 유틸리티 함수들
 * 백엔드에서 UTC+0으로 저장된 시간을 사용자에게 KST로 표시
 */

/**
 * UTC 날짜 문자열을 KST로 포맷팅
 * @param {string} utcDateString - UTC 날짜 문자열
 * @returns {string} - KST 형식의 날짜 문자열
 */
export function formatToKST(utcDateString) {
  if (!utcDateString) return '';

  const date = new Date(utcDateString);
  return date.toLocaleDateString('ko-KR', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  });
}

/**
 * UTC 날짜 시간 문자열을 KST 날짜 시간으로 포맷팅
 * @param {string} utcDateString - UTC 날짜 시간 문자열
 * @returns {string} - KST 형식의 날짜 시간 문자열
 */
export function formatToKSTDateTime(utcDateString) {
  if (!utcDateString) return '';

  const date = new Date(utcDateString);
  return date.toLocaleString('ko-KR', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  });
}

/**
 * UTC 날짜를 KST Date 객체로 변환 (정렬용)
 * @param {string} utcDateString - UTC 날짜 문자열
 * @returns {Date} - KST 기준 Date 객체
 */
export function parseToKSTDate(utcDateString) {
  if (!utcDateString) return new Date(0);

  const utcDate = new Date(utcDateString);
  // KST는 UTC+9이므로 9시간 추가
  return new Date(utcDate.getTime() + (9 * 60 * 60 * 1000));
}

/**
 * 현재 KST 시간 얻기
 * @returns {Date} - 현재 KST Date 객체
 */
export function getCurrentKST() {
  const now = new Date();
  return new Date(now.toLocaleString('en-US', {timeZone: 'Asia/Seoul'}));
}