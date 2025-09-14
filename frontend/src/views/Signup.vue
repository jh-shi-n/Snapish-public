<!-- filepath: /c:/Users/twoimo/Documents/GitHub/Snapish/frontend/src/views/Signup.vue -->
<template>
    <div class="flex items-center justify-center min-h-screen bg-gray-100" style="min-height: calc(100vh - 112px);">
        <div class=" max-w-md w-full p-8 bg-white rounded-lg shadow-lg">
            <h1 class="text-4xl font-extrabold text-gray-800 mb-6 text-center">회원가입</h1>
            <form @submit.prevent="handleSignup" class="flex flex-col space-y-4">
                <input v-model="username" type="text" placeholder="아이디" required
                    class="p-3 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-green-500" />
                <input v-model="email" type="email" placeholder="이메일" required
                    class="p-3 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-green-500" />
                <input v-model="password" type="password" placeholder="비밀번호" required
                    class="p-3 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-green-500" />
                <input v-model="confirmPassword" type="password" placeholder="비밀번호 확인" required
                    class="p-3 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-green-500" />
                <button type="submit"
                    class="py-3 bg-green-600 text-white rounded hover:bg-green-700 transition duration-200">회원가입</button>
            </form>
            <p class="mt-6 text-gray-600 text-center">
                이미 계정이 있으신가요?
                <router-link to="/login" class="text-green-500 hover:underline">로그인</router-link>
            </p>
        </div>
    </div>
</template>

<script setup>
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { createUserWithEmailAndPassword } from 'firebase/auth';
import { auth } from '@/firebase/config';
import axios from 'axios';

const username = ref('');
const email = ref('');
const password = ref('');
const confirmPassword = ref('');
const router = useRouter();

const handleSignup = async () => {
    if (password.value !== confirmPassword.value) {
        alert('비밀번호가 일치하지 않습니다.');
        return;
    }

    try {
        // Firebase Auth에 사용자 생성
        const userCredential = await createUserWithEmailAndPassword(
            auth,
            email.value,
            password.value
        );

        // ID Token 획득
        const idToken = await userCredential.user.getIdToken();

        // 백엔드 API 호출하여 사용자 정보 저장
        await axios.post('/api/signup', {
            idToken: idToken,
            username: username.value
        });

        alert('회원가입이 완료되었습니다.');
        router.push('/login');
    } catch (error) {
        console.error('회원가입 오류:', error);

        if (error.code) {
            // Firebase Auth 에러
            switch (error.code) {
                case 'auth/email-already-in-use':
                    alert('이미 사용 중인 이메일입니다.');
                    break;
                case 'auth/invalid-email':
                    alert('유효하지 않은 이메일 형식입니다.');
                    break;
                case 'auth/weak-password':
                    alert('비밀번호는 최소 6자 이상이어야 합니다.');
                    break;
                default:
                    alert('회원가입 실패: ' + error.message);
            }
        } else if (error.response) {
            // 백엔드 API 에러
            if (error.response.status === 409) {
                alert(`회원가입 실패: ${error.response.data.message}`);
            } else if (error.response.status === 400) {
                alert('회원가입 실패: 입력된 정보가 올바르지 않습니다.');
            } else {
                alert('회원가입 실패: 서버 오류');
            }
        } else {
            alert('회원가입 실패: 알 수 없는 오류가 발생했습니다.');
        }
    }
};
</script>
