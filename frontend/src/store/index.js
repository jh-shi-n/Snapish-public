import { createStore } from "vuex";
import axios from "@/axios"; // Ensure the correct path to axios.js
import { getCurrentLocation } from "../services/locationService";
import { fetchMulddae } from "../services/mulddaeService";

const baseUrl = process.env.VUE_APP_BASE_URL;

export default createStore({
  state: {
    // Existing state
    currentlocation: null,
    loading: false,
    error: null,
    mulddae: (() => {
      const stored = localStorage.getItem('mulddae');
      return stored && stored !== 'null' ? JSON.parse(stored) : null;
    })(), // 물때 정보 추가
    mulddaeDate: null,
    isFetching: false,

    // Authentication state
    isAuthenticated: (() => {
      const token = localStorage.getItem("token");
      if (!token) return false;

      try {
        // JWT 토큰의 payload 부분을 base64 디코딩
        const payload = JSON.parse(atob(token.split('.')[1]));
        const now = Math.floor(Date.now() / 1000);

        if (payload.exp && payload.exp < now) {
          // 토큰이 만료된 경우 localStorage 정리
          localStorage.removeItem("token");
          localStorage.removeItem("user");
          return false;
        }
        return true;
      } catch {
        // 토큰 형식이 잘못된 경우 localStorage 정리
        localStorage.removeItem("token");
        localStorage.removeItem("user");
        return false;
      }
    })(),
    user: (() => {
      const stored = localStorage.getItem('user');
      return stored && stored !== 'null' ? JSON.parse(stored) : { avatar: null };
    })(),
    token: localStorage.getItem("token") || null,

    catches: (() => {
      const stored = localStorage.getItem('catches');
      return stored && stored !== 'null' ? JSON.parse(stored) : [];
    })(), // Add catches state
    hotIssues: (() => {
      const stored = localStorage.getItem('hotIssues');
      return stored && stored !== 'null' ? JSON.parse(stored) : [];
    })(),

    consent: {
      hasConsent: false,
      lastConsentDate: null
    },
    globalLoading: false,
    services: [],
    posts: []
  },
  mutations: {
    // Existing mutations
    setLoading(state, isLoading) {
      state.loading = isLoading;
    },
    setError(state, error) {
      state.error = error;
    },  
    setFetching(state, status) {
      state.isFetching = status;
    },
    setMulddae(state, mulddae) {
      state.mulddae = mulddae; // 물때 정보 업데이트
      localStorage.setItem('mulddae', JSON.stringify(mulddae));
    },

    // Authentication mutations
    setAuth(state, payload) {
      state.isAuthenticated = payload.isAuthenticated;
      state.user = payload.user;
      state.token = payload.token;
    },
    clearAuth(state) {
      state.isAuthenticated = false;
      state.user = { avatar: null }; // Reset user to default state with no avatar
      state.token = null;
    },
    setCurrentLocation(state, currentlocation) {
      state.currentlocation = currentlocation;
    },

    setCatches(state, catches) {
      state.catches = catches;
      localStorage.setItem('catches', JSON.stringify(catches));
    },
    addCatch(state, newCatch) {
      state.catches.push(newCatch);
    },
    UPDATE_CATCH(state, updatedCatch) {
      const index = state.catches.findIndex((c) => c.id === updatedCatch.id); // Changed from '_id' to 'id'
      if (index !== -1) {
        state.catches.splice(index, 1, updatedCatch);
      }
    },
    SET_AVATAR(state, avatarUrl) {
      state.user.avatar = avatarUrl;
    },
    DELETE_CATCH(state, catchId) {
      state.catches = state.catches.filter(
        (catchItem) => catchItem.id !== catchId
      );
    },
    SET_USER(state, userData) {
      state.user = userData;
    },
    setUser(state, user) {
      state.user = user;
      localStorage.setItem('user', JSON.stringify(user));
    },
    setHotIssues(state, issues) {
      state.hotIssues = issues;
      localStorage.setItem('hotIssues', JSON.stringify(issues));
    },
    SET_CONSENT(state, { hasConsent, lastConsentDate }) {
      state.consent = { hasConsent, lastConsentDate };
    },
    SET_GLOBAL_LOADING(state, isLoading) {
      state.globalLoading = isLoading;
    },
    SET_HOT_ISSUES(state, issues) {
      state.hotIssues = issues;
    },
    SET_SERVICES(state, services) {
      state.services = services;
    },
    setPosts(state, posts) {
      state.posts = posts;
    },
    UPDATE_POST(state, updatedPost) {
      const index = state.posts.findIndex(post => post.post_id === updatedPost.post_id)
      if (index !== -1) {
        state.posts.splice(index, 1, updatedPost)
      }
    },
    ADD_POST(state, newPost) {
      state.posts.unshift(newPost)
    }
  },
  actions: {
    async fetchMulddaeInfo({ commit, state }) {
      state.isFetching = true;
      commit("setLoading", true);

      try {
        const cachedMulddae = localStorage.getItem("mulddae");
        const cachedDate = localStorage.getItem("mulddaeDate");
        const cachedTimestamp = localStorage.getItem("mulddaeTimestamp");
        const now = new Date();
        const today = now.toLocaleDateString('ko-KR', { year: 'numeric', month: '2-digit', day: '2-digit' }).replace(/\. /g, '-').replace('.', '');

        // maxAge를 1시간(3600000 밀리초)으로 설정
        const MAX_AGE = 3600000;
        const isExpired = cachedTimestamp && (now.getTime() - parseInt(cachedTimestamp) > MAX_AGE);

        if (cachedMulddae !== "null" && cachedDate === today && !isExpired) {
          commit("setMulddae", JSON.parse(cachedMulddae));
        } else {
          if (!cachedDate || cachedDate !== today || cachedMulddae === "null") {
            console.log("info : Fetching new tide-cycle data.");
          }

          // Call API Endpoint
          const mulddaeData = await fetchMulddae(today);
          commit("setMulddae", mulddaeData);

          localStorage.setItem("mulddae", JSON.stringify(mulddaeData));
          localStorage.setItem("mulddaeDate", today);
          localStorage.setItem("mulddaeTimestamp", now.getTime().toString());
        }

        const previousDate = cachedDate ? new Date(cachedDate) : null;
        if (previousDate && now.getDate() !== previousDate.getDate()) {
          console.log("info : Fetching new tide-cycle data.");
          localStorage.removeItem("mulddae");
          localStorage.removeItem("mulddaeDate");
        }
      } catch (error) {
        console.error("Error fetching mulddae:", error);
        commit("setError", error);
      } finally {
        commit("setFetching", false); 
        commit("setLoading", false);
      }
    },
    async fetchLocation({ commit }) {
      console.log("vuex : fetchLocation action triggered.");
      commit("setLoading", true);
      commit("setError", null);

      try {
        const { latitude, longitude } = await getCurrentLocation();

        if (latitude && longitude) {
          const currentloc = [latitude, longitude];
          console.log(`success : Fetch Location action ${currentloc}`);
          commit("setCurrentLocation", currentloc);
        } else {
          commit("setError", "No Location data found.");
        }
      } catch (error) {
        commit("setError", error);
      } finally {
        commit("setLoading", false);
      }
    },
    // Authentication actions
    // Firebase Auth 로그인 후 ID Token을 설정하는 action
    async setAuth({ commit }, { user, idToken }) {
      try {
        // ID Token과 사용자 정보 저장
        localStorage.setItem("token", idToken);

        // Firebase 사용자 정보 저장
        const userData = {
          uid: user.uid,
          email: user.email,
          displayName: user.displayName
        };

        localStorage.setItem("firebaseUser", JSON.stringify(userData));

        commit("setAuth", {
          isAuthenticated: true,
          user: userData,
          token: idToken,
        });
      } catch (error) {
        console.error("Set auth error:", error);
        throw error;
      }
    },

    // 기존 로그인 action (호환성 유지)
    async login({ commit }, { username, password }) {
      try {
        const response = await axios.post("/api/login", { username, password });
        const { token, user } = response.data.data; // Removed 'message'

        // 저장소와 로컬 스토리지 업데이트
        localStorage.setItem("token", token);
        localStorage.setItem("user", JSON.stringify(user));

        commit("setAuth", {
          isAuthenticated: true,
          user: user,
          token: token,
        });
      } catch (error) {
        console.error("Login error:", error);
        // Re-throw the error to be handled in the component
        throw error;
      }
    },
    // Authentication actions
    async refreshAccessToken({ state, commit }) {
      try {
        const response = await axios.post("/api/auth/token/refresh", 
                                          { username : state.user.username },
                                          { withCredentials: true }
                                        );
        const { access_token, user } = response.data.data;

        // 저장소와 로컬 스토리지 업데이트
        localStorage.setItem("token", access_token);
        localStorage.setItem("user", JSON.stringify(user));

        commit("setAuth", {
          isAuthenticated: true,
          user: user,
          token: access_token,
        });
      } catch (error) {
        console.error("Refresh Token Error:", error);
        throw error;
      }
    },
    async signup(_, { username, email, password }) {
      try {
        await axios.post("/api/signup", { username, email, password });
        // 회원가입 성공 후 추가 로직
      } catch (error) {
        console.error("Signup error:", error);
        throw error;
      }
    },
    logout({ commit }) {
      localStorage.removeItem("token");
      localStorage.removeItem("user");
      localStorage.removeItem('catches');
      commit("clearAuth");
    },
    async fetchUserProfile({ commit }) {
      try {
        const response = await axios.get(`${baseUrl}/api/profile`, {
          headers: {
            Authorization: `Bearer ${localStorage.getItem('token')}`
          }
        });
        const profileResponse = response.data.data
        commit('setUser', profileResponse);
      } catch (error) {
        console.error('Error fetching user profile:', error);
      }
    },
    async updateProfile({ commit, state }, payload) {
      try {
        const response = await axios.put("/api/profile", payload);
        const updatedUser = response.data;
        localStorage.setItem("user", JSON.stringify(updatedUser));
        commit("setAuth", {
          isAuthenticated: true,
          user: updatedUser,
          token: state.token,
        });
      } catch (error) {
        console.error("Update profile error:", error);
        throw error;
      }
    },

    async fetchCatches({ commit, state }) {
      if (state.isAuthenticated) {
        try {
          const response = await axios.get("/api/catches", {
            headers: {
              Authorization: `Bearer ${state.token}`,
            },
          });
          const formattedCatches = response.data.data.map(item => ({
            ...item,
            catch_date: item.catch_date || new Date().toISOString().split('T')[0],
            weight_kg: item.weight_kg || null,
            length_cm: item.length_cm || null,
            latitude: item.latitude || null,
            longitude: item.longitude || null,
            memo: item.memo || ''
          }));
          commit("setCatches", formattedCatches);
        } catch (error) {
          commit("setError", error);
        }
      } else {
        commit("setCatches", []);
      }
    },
    async addCatch({ commit }, newCatch) {
      try {
        const response = await axios.post("/api/catches", newCatch);
        commit("addCatch", response.data);
      } catch (error) {
        console.error("Error adding catch:", error);
      }
    },
    async updateCatch({ commit }, updatedCatch) {
      try {
        if (!updatedCatch.id) {
          throw new Error('Catch ID is required');
        }
        const token = localStorage.getItem("token");
        const response = await axios.put(`/api/catches/${updatedCatch.id}`,
          updatedCatch,
          {
            headers: {
              Authorization: `Bearer ${token}`,
              'Content-Type': 'application/json'
            }
          }
        );
        commit("UPDATE_CATCH", response.data.data);
        return response.data.data;
      } catch (error) {
        console.error(
          "Update catch error:",
          error.response ? error.response.data : error.message
        );
        throw error;
      }
    },
    async deleteCatch({ commit }, catchId) {
      try {
        const token = localStorage.getItem("token");

        await axios.delete(`/api/catches/${catchId}`, {

          headers: {
            Authorization: `Bearer ${token}`,
          },
        });
        commit("DELETE_CATCH", catchId);
      } catch (error) {
        console.error(
          "Delete catch error:",
          error.response ? error.response.data : error.message
        );
        throw error;
      }
    },
    updateAvatar({ commit }, avatarUrl) {
      commit("SET_AVATAR", avatarUrl);
    },
    async fetchServices({ commit }) {
      try {
        console.log('Fetching services from /api/services...');
        const response = await axios.get('/api/services');
        console.log('Services response:', response.data);
        commit('SET_SERVICES', response.data.data);
        console.log('Services committed to store successfully');
      } catch (error) {
        console.error('Error fetching services:', error);
        // 기본 서비스 목록 사용
        const defaultServices = [
          {
            id: 1,
            name: "물때 정보",
            icon: "/icons/tide.png",
            route: "/spots"
          },
          {
            id: 2,
            name: "날씨 정보",
            icon: "/icons/weather.png",
            route: "/spots"
          },
          {
            id: 3,
            name: "내 기록",
            icon: "/icons/record.png",
            route: "/catches"
          },
          {
            id: 4,
            name: "커뮤니티",
            icon: "/icons/community.png",
            route: "/community"
          }
        ];
        commit('SET_SERVICES', defaultServices);
      }
    },
    updateUser({ commit }, userData) {
      commit('SET_USER', userData);
    },
    async fetchPublicData({ dispatch }) {
      try {
        await Promise.all([
          dispatch('fetchMulddaeInfo'),
          dispatch('fetchHotIssues')
        ]);
      } catch (error) {
        console.error('Error fetching public data:', error);
      }
    },
    async fetchLoginUserData({ dispatch }) {
      try {
        await Promise.all([
          dispatch('fetchMulddaeInfo'),
          dispatch('fetchCatches'),
          dispatch('fetchHotIssues')
        ]);
      } catch (error) {
        console.error('Error fetching initial data:', error);
      }
    },
    // },
    // async fetchRefreshToken({ dispatch }) {
    //   try {
    //     await Promise.all([
    //       dispatch('fetchMulddaeInfo'),
    //       dispatch('fetchCatches'),
    //       dispatch('fetchHotIssues')
    //     ]);
    //   } catch (error) {
    //     console.error('Error fetching initial data:', error);
    //   }
    // },
    async checkConsent({ commit }) {
      try {
          const response = await axios.get('/api/consent/check', {
          headers: {
            Authorization: `Bearer ${localStorage.getItem('token')}`
          }
        });
        console.log(response.data)
        commit('SET_CONSENT', response.data.data);
        return response.data.data;
      } catch (error) {
        console.error('Error checking consent:', error);
        throw error;
      }
    },

    async updateConsent({ commit }, consentGiven) {
      try {
        const response = await axios.post('/api/consent', 
          { consent: consentGiven },
          {
            headers: {
              Authorization: `Bearer ${localStorage.getItem('token')}`
            }
          }
        );
        commit('SET_CONSENT', {
          hasConsent: consentGiven,
          lastConsentDate: new Date().toISOString()
        });
        return response.data;
      } catch (error) {
        console.error('Error updating consent:', error);
        throw error;
      }
    },
    async createCatch({ commit }, catchData) {
      try {
        const response = await axios.post('/api/catches', catchData, {
          headers: {
            Authorization: `Bearer ${localStorage.getItem('token')}`
          }
        });
        commit('addCatch', response.data);
        return response.data;
      } catch (error) {
        console.error('Error creating catch:', error);
        throw error;
      }
    },
    setGlobalLoading({ commit }, isLoading) {
      commit('SET_GLOBAL_LOADING', isLoading);
    },
    async fetchHotIssues({ commit }) {
      try {
        // 임시 데이터 사용 (실제 API 연동 전까지)
        const tempHotIssues = [
          {
            id: 1,
            title: '오늘의 조황 정보',
            content: '서해안 조황 정보입니다. 감성돔과 우럭이 잘 잡힙니다.',
            timestamp: new Date(),
            author: '낚시왕',
            imageUrl: 'https://picsum.photos/800/600?random=1'
          },
          {
            id: 2,
            title: '주말 날씨 전망',
            content: '주말 낚시하기 좋은 날씨입니다. 파고도 낮고 날씨도 맑습니다.',
            timestamp: new Date(Date.now() - 1000 * 60 * 60 * 2), // 2시간 전
            author: '기상전문가',
            imageUrl: 'https://picsum.photos/800/600?random=2'
          },
          {
            id: 3,
            title: '금어기 안내',
            content: '올해 주요 어종별 금어기 정보를 확인하세요.',
            timestamp: new Date(Date.now() - 1000 * 60 * 60 * 4), // 4시간 전
            author: '수산청',
            imageUrl: 'https://picsum.photos/800/600?random=3'
          }
        ];

        commit('SET_HOT_ISSUES', tempHotIssues);
        
        // 실제 API 연동 시 아래 코드 사용
        // const response = await axios.get('/backend/hot-issues');
        // commit('SET_HOT_ISSUES', response.data);
      } catch (error) {
        console.error('Error fetching hot issues:', error);
        throw error;
      }
    },
    async fetchPosts({ commit }) {
      try {
        const response = await axios.get('/api/posts', {
          headers: {
            'Authorization': `Bearer ${this.state.token}`
          }
        })
        commit('setPosts', response.data.posts)
      } catch (error) {
        console.error('Error fetching posts:', error)
      }
    },
    async updatePost({ commit }, post) {
      commit('UPDATE_POST', post)
    },
    async addPost({ commit }, post) {
      commit('ADD_POST', post)
    }
  },
  getters: {
    // Existing getters
    isAuthenticated(state) {
      return state.isAuthenticated;
    },
    user(state) {
      return state.user;
    },

    catches(state) {
      return state.catches;
    },
    isGlobalLoading: state => state.globalLoading,
    hotIssues: state => state.hotIssues,
    services: state => state.services,
  },
});
