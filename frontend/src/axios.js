import axios from "axios";
import store from "@/store/index.js";

const baseUrl = process.env.VUE_APP_BASE_URL;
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

// Add a request interceptor to include the token
instance.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("token");
    if (token) {
      config.headers["Authorization"] = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Add a response interceptor to handle token expiration
instance.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;

    if (
      error.response &&
      error.response.status === 401 &&
      !originalRequest._retry &&
      TARGET_FUNCTIONS.some((endpoint) => originalRequest.url.includes(endpoint))
    ) {
      originalRequest._retry = true;

      try {
        // 🔹 Refresh Token을 이용하여 Access Token 갱신
        await store.dispatch("refreshAccessToken");

        // 🔹 새 Access Token으로 요청 재시도
        originalRequest.headers["Authorization"] = `Bearer ${localStorage.getItem("token")}`;
        return instance(originalRequest);
      } catch (refreshError) {
        console.error("토큰 갱신 실패, 로그아웃 처리", refreshError);
        store.dispatch("logout"); // 로그아웃 처리
      }
    }

    return Promise.reject(error);
  }
);


export default instance;
