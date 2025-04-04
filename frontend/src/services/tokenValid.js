import axios from "axios";
import store from "@/store/index.js"

export async function ensureTokenValidity() {
    try {
      const response = await axios.get("/api/auth/check-token", {
        headers: { Authorization: `Bearer ${localStorage.getItem("token")}` },
      });
  
      if (!response.data.valid) {
        await store.dispatch("refreshAccessToken");
      }
    } catch (error) {
      console.error("토큰 확인 중 오류 발생:", error);
    }
  }