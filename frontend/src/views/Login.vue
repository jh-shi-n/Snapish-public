<template>
    <div class="flex items-center justify-center bg-gray-100" style="min-height: calc(100vh - 112px);">
        <div class="w-full max-w-md p-8 bg-white rounded-lg shadow-lg">
            <h1 class="text-4xl font-semibold text-center text-gray-800 mb-6">로그인</h1>
            <form @submit.prevent="login" class="space-y-4">
                <div>
                    <label for="email">이메일</label>
                    <input type="email" id="email" v-model="email" required
                        class="w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500" />
                </div>
                <div>
                    <label for="password">비밀번호</label>
                    <input type="password" id="password" v-model="password" required
                        class="w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500" />
                </div>
                <button type="submit"
                    class="w-full px-4 py-2 font-semibold text-white bg-blue-600 rounded-lg hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500">
                    로그인
                </button>
            </form>
            <p v-if="error" class="mt-6 text-center text-red-600">{{ error }}</p>
            <p class="mt-6 text-center text-gray-600">
                아직 계정이 없으신가요?
                <router-link to="/signup" class="text-blue-500 hover:underline">회원가입</router-link>
            </p>
        </div>
    </div>
</template>

<script setup>
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { useStore } from 'vuex';
import { signInWithEmailAndPassword, onAuthStateChanged } from 'firebase/auth';
import { auth } from '@/firebase/config';
import axios from '@/axios';

const email = ref('');
const password = ref('');
const error = ref(null);
const router = useRouter();
const store = useStore();

// Firebase Auth 상태 변경 감지
onAuthStateChanged(auth, async (user) => {
    if (user) {
        try {
            const idToken = await user.getIdToken();

            // 백엔드 로그인 API 호출하여 사용자 정보 검증
            const loginResponse = await axios.post('/api/login', {
                idToken: idToken
            });

            const { token, user: userData } = loginResponse.data.data;

            localStorage.setItem("token", token);
            localStorage.setItem("user", JSON.stringify(userData));

            await store.dispatch('setAuth', { user, idToken: token });
            await store.dispatch('fetchUserProfile');
            await store.dispatch('fetchServices');
        } catch (err) {
            console.error('인증 상태 처리 오류:', err);
        }
    }
});

// Firebase Auth Login
const login = async () => {
    try {
        error.value = null;

        // Firebase Auth로 로그인
        const userCredential = await signInWithEmailAndPassword(
            auth,
            email.value,
            password.value
        );

        // ID Token 획득
        const idToken = await userCredential.user.getIdToken();

        // 백엔드 로그인 API 호출하여 사용자 정보 검증 및 획득
        const loginResponse = await axios.post('/api/login', {
            idToken: idToken
        });

        // 백엔드에서 받은 토큰과 사용자 정보로 Vuex 상태 업데이트
        const { token, user } = loginResponse.data.data;

        localStorage.setItem("token", token);
        localStorage.setItem("user", JSON.stringify(user));

        await store.dispatch('setAuth', {
            user: userCredential.user,
            idToken: token
        });

        await store.dispatch('fetchUserProfile');
        await store.dispatch('fetchServices');

        router.push('/profile');
    } catch (err) {
        console.error('로그인 오류:', err);

        if (err.code) {
            // Firebase Auth 에러
            switch (err.code) {
                case 'auth/user-not-found':
                    error.value = '등록되지 않은 이메일입니다.';
                    break;
                case 'auth/wrong-password':
                    error.value = '비밀번호가 올바르지 않습니다.';
                    break;
                case 'auth/invalid-email':
                    error.value = '유효하지 않은 이메일 형식입니다.';
                    break;
                case 'auth/too-many-requests':
                    error.value = '너무 많은 로그인 시도입니다. 잠시 후 다시 시도해주세요.';
                    break;
                default:
                    error.value = '로그인 실패: ' + err.message;
            }
        } else {
            error.value = err.response?.data?.message || '로그인 실패';
        }
    }
};
</script>
