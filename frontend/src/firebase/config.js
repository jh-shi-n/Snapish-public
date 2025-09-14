import { initializeApp } from 'firebase/app'
import { getAuth } from 'firebase/auth'

const firebaseConfig = {
  apiKey: process.env.VUE_APP_FIREBASE_API_KEY,
  authDomain: process.env.VUE_APP_FIREBASE_AUTH_DOMAIN,
  projectId: process.env.VUE_APP_FIREBASE_PROJECT_ID,
  storageBucket: process.env.VUE_APP_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: process.env.VUE_APP_FIREBASE_MESSAGING_SENDER_ID,
  appId: process.env.VUE_APP_FIREBASE_APP_ID
}

// Firebase 설정 검증 (환경변수가 있는 경우에만)
const requiredConfig = ['apiKey', 'authDomain', 'projectId'];
const missingConfig = requiredConfig.filter(key => !firebaseConfig[key]);

if (missingConfig.length > 0) {
  console.warn('Firebase 설정이 누락되었습니다. 기존 인증 방식을 사용합니다:', missingConfig);
}

let app, auth = null;

// Firebase 설정이 완전한 경우에만 초기화
if (missingConfig.length === 0) {
  try {
    app = initializeApp(firebaseConfig);
    auth = getAuth(app);
    console.log('Firebase 초기화 완료');
  } catch (error) {
    console.error('Firebase 초기화 실패:', error);
    auth = null;
  }
} else {
  console.log('Firebase 설정이 없어서 기존 인증 방식을 사용합니다.');
}

export { auth }