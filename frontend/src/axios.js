import axios from "axios";
import store from "@/store/index.js";

// 환경에 따른 API URL 설정 (환경변수 사용)
const baseUrl = process.env.VUE_APP_API_URL || process.env.VUE_APP_BASE_URL;
const TARGET_FUNCTIONS = ["/api/predict", '/api/catches', '/api/profile'];
const IMAGE_UPLOAD_APIS = ["/api/posts"]

const instance = axios.create({
  baseURL: baseUrl, // Ensure this matches your backend's base URL
  headers: {
    'Content-Type': 'application/json'
  },
  withCredentials: true, // Include credentials in requests
});

// 이미지 압축 함수 추가
export const compressImage = async (file, maxWidth = 1024) => {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.readAsDataURL(file);
    reader.onload = (event) => {
      const img = new Image();
      img.src = event.target.result;
      img.onload = () => {
        const canvas = document.createElement('canvas');
        const ratio = maxWidth / img.width;
        canvas.width = maxWidth;
        canvas.height = img.height * ratio;

        const ctx = canvas.getContext('2d');
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        
        canvas.toBlob((blob) => {
          resolve(new File([blob], file.name, {
            type: 'image/jpeg',
            lastModified: Date.now()
          }));
        }, 'image/jpeg', 0.8);
      };
    };
  });
};

// Optimization Image before upload
instance.interceptors.request.use(async (config) => {
  if (!(config.data instanceof FormData)) return config;

  const file = config.data.get("image");
  if (!file || !file.type.startsWith("image/")) return config;

  if (IMAGE_UPLOAD_APIS.some((endpoint) => config.url.includes(endpoint))) {
    const compressedFile = await compressImage(file);
    config.data.set("image", compressedFile);
  }

  return config;
});

// Add a request interceptor to include Firebase ID Token
instance.interceptors.request.use(
  async (config) => {
    try {
      // Firebase Auth에서 현재 사용자의 ID Token 가져오기
      const { auth } = await import('@/firebase/config');
      const user = auth.currentUser;

      if (user) {
        const idToken = await user.getIdToken();
        config.headers["Authorization"] = `Bearer ${idToken}`;
      }
    } catch (error) {
      // Firebase Auth가 초기화되지 않았거나 사용자가 로그인하지 않은 경우
      console.warn('Firebase ID Token을 가져올 수 없습니다:', error);

      // Firebase 설정 오류인 경우 메인 페이지로 이동
      if (error.message && error.message.includes('Firebase 설정 오류')) {
        console.error('Firebase 설정 문제로 인해 인증을 사용할 수 없습니다.');
        // 메인 페이지로 강제 이동
        if (window.location.pathname !== '/') {
          window.location.href = '/';
        }
        return config;
      }

      // 기존 localStorage 토큰도 확인 (호환성을 위해)
      const token = localStorage.getItem("token");
      if (token) {
        config.headers["Authorization"] = `Bearer ${token}`;
      }
    }

    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Add a response interceptor to handle Firebase Auth token expiration
instance.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;

    // 401 에러 처리
    if (error.response && error.response.status === 401) {
      // 타겟 함수에 대한 401 에러인 경우 토큰 갱신 시도
      if (
        !originalRequest._retry &&
        TARGET_FUNCTIONS.some((endpoint) => originalRequest.url.includes(endpoint))
      ) {
        originalRequest._retry = true;

        try {
          // Firebase Auth에서 토큰 갱신
          const { auth } = await import('@/firebase/config');
          const user = auth.currentUser;

          if (user) {
            // Firebase에서 새 ID Token 가져오기 (강제 갱신)
            const newIdToken = await user.getIdToken(true);
            originalRequest.headers["Authorization"] = `Bearer ${newIdToken}`;
            return instance(originalRequest);
          } else {
            // 사용자가 로그인되어 있지 않은 경우 로그아웃 처리
            throw new Error("사용자가 인증되어 있지 않습니다.");
          }
        } catch (refreshError) {
          console.error("Firebase 토큰 갱신 실패, 로그아웃 처리", refreshError);
          await handleAuthError();
        }
      } else {
        // 타겟 함수가 아니거나 재시도한 경우에도 401이면 로그아웃
        console.error("인증 실패: 토큰이 유효하지 않습니다.");
        await handleAuthError();
      }
    }

    // 기타 토큰 관련 에러 처리 (403, 등)
    if (error.response && (error.response.status === 403 ||
        (error.response.data && error.response.data.message &&
         error.response.data.message.includes('토큰')))) {
      console.error("토큰 관련 에러 발생:", error.response.data);
      await handleAuthError();
    }

    return Promise.reject(error);
  }
);

// 인증 에러 처리 함수
async function handleAuthError() {
  try {
    // Firebase Auth에서 로그아웃
    const { auth } = await import('@/firebase/config');
    await auth.signOut();
  } catch (signOutError) {
    console.error("Firebase 로그아웃 실패:", signOutError);
  }

  // Vuex 상태 초기화
  store.dispatch("logout");

  // localStorage 정리
  localStorage.removeItem("token");
  localStorage.removeItem("user");

  // 메인 페이지로 이동
  if (window.location.pathname !== '/') {
    alert('로그인 세션이 만료되어 메인 페이지로 이동합니다.');
    window.location.href = '/';
  }
}


export default instance;
