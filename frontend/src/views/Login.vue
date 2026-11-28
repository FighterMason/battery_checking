<template>
  <div class="login-page" :style="pageStyle">
    <div class="orb orb-a" /><div class="orb orb-b" />

    <div class="brand">
      <div class="brand-mark">
        <svg viewBox="0 0 48 48" width="52" height="52" fill="none">
          <rect x="6" y="12" width="32" height="24" rx="5" stroke="#7dd3fc" stroke-width="2.5"/>
          <rect x="38" y="19" width="5" height="10" rx="2" fill="#7dd3fc"/>
          <path d="M22 17 L16 26 h6 L20 33 L28 23 h-6 L24 17 Z" fill="#38bdf8"/>
        </svg>
      </div>
      <h1>退役电池<span class="hl">智能识别</span>与入库报告系统</h1>
      <p class="en">RETIRED BATTERY INSPECTION &amp; INBOUND REPORTING</p>
      <ul class="features">
        <li><span class="f-dot" />机器人自动采图 · 七方位核验</li>
        <li><span class="f-dot" />铭牌 OCR 识别 · 国标编码解析</li>
        <li><span class="f-dot" />人工复核留痕 · 报告签发追溯</li>
      </ul>
    </div>

    <!-- 电池包插图与登录卡同一容器：插图随容器缩放，卡片锚定其上，
         视口横纵比变化时两者的相对位置不变（原背景图 cover 裁切导致错位） -->
    <div class="stage">
      <svg class="pack" viewBox="0 0 620 440" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="pk-cell" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="#16294d"/>
            <stop offset="1" stop-color="#0f1f3d"/>
          </linearGradient>
          <linearGradient id="pk-edge" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="#3b82f6" stop-opacity="0.9"/>
            <stop offset="1" stop-color="#1d4ed8" stop-opacity="0.25"/>
          </linearGradient>
          <linearGradient id="pk-scan" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stop-color="#38bdf8" stop-opacity="0"/>
            <stop offset="0.5" stop-color="#38bdf8" stop-opacity="0.55"/>
            <stop offset="1" stop-color="#38bdf8" stop-opacity="0"/>
          </linearGradient>
          <clipPath id="pk-clip"><rect x="60" y="50" width="500" height="340" rx="22"/></clipPath>
        </defs>

        <!-- 外壳光晕 -->
        <rect x="30" y="20" width="560" height="400" rx="36" fill="#1d4ed8" opacity="0.10"/>
        <!-- 外壳 -->
        <rect x="60" y="50" width="500" height="340" rx="22" fill="#0d1b36" stroke="#2f5cb8" stroke-width="2"/>
        <rect x="60" y="50" width="500" height="340" rx="22" fill="none" stroke="#60a5fa" stroke-width="0.8" opacity="0.4"/>
        <!-- 电极 -->
        <rect x="560" y="170" width="26" height="44" rx="6" fill="#1e3a6e" stroke="#3b82f6" stroke-width="1.5"/>
        <rect x="560" y="240" width="26" height="44" rx="6" fill="#1e3a6e" stroke="#3b82f6" stroke-width="1.5"/>
        <!-- 电芯 4x2 -->
        <g stroke="url(#pk-edge)" stroke-width="1.6">
          <rect x="94"  y="86"  width="96" height="120" rx="10" fill="url(#pk-cell)"/>
          <rect x="206" y="86"  width="96" height="120" rx="10" fill="url(#pk-cell)"/>
          <rect x="318" y="86"  width="96" height="120" rx="10" fill="url(#pk-cell)"/>
          <rect x="430" y="86"  width="96" height="120" rx="10" fill="url(#pk-cell)"/>
          <rect x="94"  y="234" width="96" height="120" rx="10" fill="url(#pk-cell)"/>
          <rect x="206" y="234" width="96" height="120" rx="10" fill="url(#pk-cell)"/>
          <rect x="318" y="234" width="96" height="120" rx="10" fill="url(#pk-cell)"/>
          <rect x="430" y="234" width="96" height="120" rx="10" fill="url(#pk-cell)"/>
        </g>
        <!-- 电芯极柱 -->
        <g fill="#3b82f6" opacity="0.8">
          <circle cx="142" cy="108" r="5"/><circle cx="254" cy="108" r="5"/>
          <circle cx="366" cy="108" r="5"/><circle cx="478" cy="108" r="5"/>
          <circle cx="142" cy="256" r="5"/><circle cx="254" cy="256" r="5"/>
          <circle cx="366" cy="256" r="5"/><circle cx="478" cy="256" r="5"/>
        </g>
        <!-- 铭牌区域 -->
        <rect x="94" y="366" width="180" height="10" rx="5" fill="#2563eb" opacity="0.55"/>
        <rect x="288" y="366" width="90" height="10" rx="5" fill="#2563eb" opacity="0.3"/>
        <!-- 扫描线（限制在外壳内） -->
        <g clip-path="url(#pk-clip)">
          <rect x="60" y="50" width="60" height="340" fill="url(#pk-scan)" opacity="0.9">
            <animate attributeName="x" from="-20" to="580" dur="4.5s" repeatCount="indefinite"/>
          </rect>
        </g>
        <!-- 取景框（识别语义） -->
        <g stroke="#38bdf8" stroke-width="3" fill="none" opacity="0.85" stroke-linecap="round">
          <path d="M20 76 v-26 h26"/>
          <path d="M574 24 h26 v26"/>
          <path d="M600 414 v26 h-26"/>
          <path d="M46 440 h-26 v-26"/>
        </g>
      </svg>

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
      </div>
    </div>

    <!-- 企业署名页脚 -->
    <footer class="site-foot">
      <svg class="foot-mark" viewBox="0 0 48 48" width="18" height="18" fill="none">
        <rect x="6" y="12" width="32" height="24" rx="5" stroke="#7d93b8" stroke-width="3"/>
        <rect x="38" y="19" width="5" height="10" rx="2" fill="#7d93b8"/>
        <path d="M22 17 L16 26 h6 L20 33 L28 23 h-6 L24 17 Z" fill="#7d93b8"/>
      </svg>
      <span class="foot-cn">中国资源循环集团电池有限公司</span>
      <span class="foot-divider" />
      <span class="foot-en">CHINA RESOURCES RECYCLING GROUP BATTERY CO., LTD.</span>
    </footer>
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

// 背景仅保留无位置语义的纹理层；压暗改由 CSS 渐变承担，随视口稳定不漂移。
// 注意 url 必须加双引号：data URI 内含单引号，不加引号整条 background-image 会被 CSS 解析器丢弃
const pageStyle = {
  backgroundImage: `linear-gradient(100deg, rgba(6,13,29,.82) 0%, rgba(6,13,29,.45) 46%, rgba(6,13,29,.30) 70%, rgba(6,13,29,.55) 100%), url("${bgUrl}")`,
}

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
  padding: 0 clamp(32px, 6vw, 128px); overflow: hidden;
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
.brand, .stage { position: relative; z-index: 1;
  animation: rise .7s cubic-bezier(.22,.61,.36,1) both; }
.stage { animation-delay: .12s; }
@keyframes rise {
  from { opacity: 0; transform: translateY(22px); }
  to { opacity: 1; transform: translateY(0); }
}

/* 品牌区可收缩（min-width 兜底），任何视口宽度下不溢出 */
.brand { color: #e2e8f0; max-width: 540px; min-width: 300px; flex: 0 1 auto; }
.brand-mark { margin-bottom: 18px; filter: drop-shadow(0 0 14px rgba(56,189,248,.5)); }
.brand h1 { font-size: 30px; font-weight: 600; letter-spacing: 1px; margin: 0 0 10px;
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

/* 插图 + 登录卡组合体：两者垂直居中、等高呼应（620:440 ≈ 卡片宽高比），
   卡片仅轻搭插图右缘（取景框边缘压入卡片底下 20–64px，电芯完整露出），
   任何视口比例下相对位置恒定 */
.stage { display: flex; align-items: center; flex: none; }
.pack { width: clamp(380px, 30vw, 640px); height: auto; display: block; flex: none;
  filter: drop-shadow(0 18px 40px rgba(2, 8, 23, 0.45)); }

.login-card {
  position: relative; z-index: 2; width: 400px; flex: none;
  margin-left: clamp(-64px, -3vw, -20px);
  padding: 36px 36px 26px; border-radius: 18px;
  background: rgba(15, 28, 52, 0.62);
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

/* 企业署名页脚：正式站点风格（logo + 中英文名称） */
.site-foot {
  position: absolute; left: 0; right: 0; bottom: 22px; z-index: 1;
  display: flex; align-items: center; justify-content: center; gap: 10px;
  color: #7d93b8; pointer-events: none;
}
.foot-mark { opacity: .85; flex: none; }
.foot-cn { font-size: 13.5px; letter-spacing: 2px; color: #9fb3d1; font-weight: 500; }
.foot-divider { width: 1px; height: 12px; background: rgba(125, 147, 184, 0.45); }
.foot-en { font-size: 10.5px; letter-spacing: 1.6px; color: #64748b; }

@media (max-width: 1440px) {
  /* 中等视口：收窄品牌区与插图，保证三者不溢出 */
  .login-page { padding: 0 4vw; }
  .brand { max-width: 420px; min-width: 280px; }
  .brand h1 { font-size: 26px; }
  .brand .en { letter-spacing: 2px; margin-bottom: 28px; }
  .features li { font-size: 14px; }
  .pack { width: clamp(300px, 28vw, 420px); }
}
@media (max-width: 1024px) {
  /* 小屏/竖屏平板：只保留居中登录卡 */
  .login-page { justify-content: center; padding: 0 6vw; }
  .brand, .pack { display: none; }
  .login-card { margin-left: 0; width: min(400px, 92vw); }
  .foot-en, .foot-divider { display: none; }
}
</style>
