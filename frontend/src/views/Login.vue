<template>
  <div class="login-page" :style="{ backgroundImage: `url(${bgUrl})` }">
    <div class="orb orb-a" /><div class="orb orb-b" />

    <div class="brand">
      <div class="brand-mark">
        <svg viewBox="0 0 48 48" width="52" height="52" fill="none">
          <rect x="6" y="12" width="32" height="24" rx="5" stroke="#7dd3fc" stroke-width="2.5"/>
          <rect x="38" y="19" width="5" height="10" rx="2" fill="#7dd3fc"/>
          <path d="M22 17 L16 26 h6 L20 33 L28 23 h-6 L24 17 Z" fill="#38bdf8"/>
        </svg>
      </div>
      <h1>电池包<span class="hl">智能识别</span>与入库报告系统</h1>
      <p class="en">BATTERY PACK INSPECTION &amp; INBOUND REPORTING</p>
      <ul class="features">
        <li><span class="f-dot" />机器人自动采图 · 七方位核验</li>
        <li><span class="f-dot" />铭牌 OCR 识别 · 国标编码解析</li>
        <li><span class="f-dot" />人工复核留痕 · 报告签发追溯</li>
      </ul>
    </div>

    <div class="login-card">
      <div class="card-mark">
        <svg viewBox="0 0 48 48" width="34" height="34" fill="none">
          <rect x="6" y="12" width="32" height="24" rx="5" stroke="#38bdf8" stroke-width="2.5"/>
          <rect x="38" y="19" width="5" height="10" rx="2" fill="#38bdf8"/>
          <path d="M22 17 L16 26 h6 L20 33 L28 23 h-6 L24 17 Z" fill="#7dd3fc"/>
        </svg>
      </div>
      <h2>欢迎登录</h2>
      <p class="sub">请使用系统分配的账号登录</p>
      <el-form @submit.prevent="onLogin">
        <el-form-item>
          <el-input v-model="username" placeholder="用户名" size="large" autofocus>
            <template #prefix><el-icon><User /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-form-item>
          <el-input v-model="password" type="password" placeholder="密码" size="large"
                    show-password @keyup.enter="onLogin">
            <template #prefix><el-icon><Lock /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-button type="primary" size="large" style="width: 100%" :loading="loading"
                   :disabled="loading" @click="onLogin">登 录</el-button>
      </el-form>
      <p class="foot">Demo 环境 · OCR 为模拟引擎（DEMO_OCR）</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { User, Lock } from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'
import bgUrl from '../assets/login-bg.svg'

const username = ref('')
const password = ref('')
const loading = ref(false)
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

async function onLogin() {
  if (loading.value || !username.value || !password.value) return
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    router.push((route.query.redirect as string) || '/dashboard')
  } catch {
    /* 错误提示由拦截器统一弹出（统一为"用户名或密码错误"，需求 §8.1） */
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  position: relative; height: 100vh; display: flex; align-items: center;
  justify-content: space-between; background-size: cover; background-position: center;
  padding: 0 10vw; overflow: hidden;
}

/* 漂浮光晕 */
.orb { position: absolute; border-radius: 50%; filter: blur(70px);
  pointer-events: none; z-index: 0; }
.orb-a { width: 420px; height: 420px; right: 6vw; top: -120px;
  background: rgba(37, 99, 235, .30); animation: drift 11s ease-in-out infinite; }
.orb-b { width: 320px; height: 320px; left: 4vw; bottom: -100px;
  background: rgba(14, 165, 233, .22); animation: drift 14s ease-in-out infinite reverse; }
@keyframes drift {
  0%, 100% { transform: translate(0, 0); }
  50% { transform: translate(-30px, 26px); }
}

/* 入场动画 */
.brand, .login-card { position: relative; z-index: 1;
  animation: rise .7s cubic-bezier(.22,.61,.36,1) both; }
.login-card { animation-delay: .12s; }
@keyframes rise {
  from { opacity: 0; transform: translateY(22px); }
  to { opacity: 1; transform: translateY(0); }
}

.brand { color: #e2e8f0; max-width: 540px; }
.brand-mark { margin-bottom: 18px; filter: drop-shadow(0 0 14px rgba(56,189,248,.5)); }
.brand h1 { font-size: 32px; font-weight: 600; letter-spacing: 1px; margin: 0 0 10px;
  text-shadow: 0 2px 12px rgba(2, 8, 23, 0.6); }
.brand h1 .hl {
  background: linear-gradient(120deg, #7dd3fc, #38bdf8);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.brand .en { color: #7d93b8; font-size: 12.5px; letter-spacing: 3.5px; margin: 0 0 40px; }
.features { list-style: none; padding: 0; margin: 0; }
.features li { display: flex; align-items: center; gap: 12px; margin-bottom: 18px;
  font-size: 15px; color: #b6c6de; }
.f-dot { width: 8px; height: 8px; border-radius: 50%; background: #38bdf8;
  box-shadow: 0 0 10px #38bdf8; flex: none; animation: blink 2.6s ease-in-out infinite; }
.features li:nth-child(2) .f-dot { animation-delay: .8s; }
.features li:nth-child(3) .f-dot { animation-delay: 1.6s; }
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: .35; } }

.login-card {
  width: 400px; padding: 36px 36px 26px; border-radius: 18px;
  background: rgba(15, 28, 52, 0.55);
  backdrop-filter: blur(18px) saturate(140%);
  -webkit-backdrop-filter: blur(18px) saturate(140%);
  border: 1px solid rgba(125, 211, 252, 0.18);
  box-shadow: 0 24px 64px rgba(2, 8, 23, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.06);
}
.card-mark { display: flex; justify-content: center; margin-bottom: 10px;
  filter: drop-shadow(0 0 10px rgba(56,189,248,.45)); }
.login-card h2 { margin: 0 0 4px; font-size: 22px; color: #f1f5f9; text-align: center; }
.login-card .sub { color: #94a3b8; font-size: 13px; margin: 0 0 26px; text-align: center; }
.login-card .foot { text-align: center; color: #64748b; font-size: 12px; margin: 22px 0 0; }

/* 输入框：暗色玻璃质感 */
.login-card :deep(.el-input__wrapper) {
  background: rgba(255, 255, 255, 0.06);
  box-shadow: 0 0 0 1px rgba(148, 163, 184, 0.28) inset;
  border-radius: 8px;
  transition: box-shadow 0.2s, background 0.2s;
}
.login-card :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px rgba(125, 211, 252, 0.45) inset;
}
.login-card :deep(.el-input__wrapper.is-focus) {
  background: rgba(255, 255, 255, 0.09);
  box-shadow: 0 0 0 1px #38bdf8 inset, 0 0 12px rgba(56, 189, 248, 0.25);
}
.login-card :deep(.el-input__inner) { color: #e2e8f0; }
.login-card :deep(.el-input__inner::placeholder) { color: #64748b; }
.login-card :deep(.el-input__prefix),
.login-card :deep(.el-input__suffix) { color: #7d93b8; }

/* 登录按钮：亮青渐变，贴合扫描线配色 */
.login-card :deep(.el-button--primary) {
  background: linear-gradient(135deg, #0ea5e9, #2563eb);
  border: none; border-radius: 8px; font-weight: 600; letter-spacing: 4px;
  box-shadow: 0 8px 20px rgba(14, 165, 233, 0.35);
  transition: transform .15s ease, box-shadow .15s ease;
}
.login-card :deep(.el-button--primary:hover) {
  background: linear-gradient(135deg, #38bdf8, #3b82f6);
  transform: translateY(-1px);
  box-shadow: 0 10px 26px rgba(14, 165, 233, 0.45);
}

@media (max-width: 960px) {
  .login-page { justify-content: center; padding: 0 6vw; }
  .brand { display: none; }
}
</style>
