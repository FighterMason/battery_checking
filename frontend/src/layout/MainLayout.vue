<template>
  <el-container class="layout">
    <el-aside width="224px">
      <div class="logo">
        <svg viewBox="0 0 48 48" width="30" height="30" fill="none">
          <rect x="6" y="12" width="32" height="24" rx="5" stroke="#7dd3fc" stroke-width="2.5"/>
          <rect x="38" y="19" width="5" height="10" rx="2" fill="#7dd3fc"/>
          <path d="M22 17 L16 26 h6 L20 33 L28 23 h-6 L24 17 Z" fill="#38bdf8"/>
        </svg>
        <div>
          <div class="logo-title">退役电池入库报告系统</div>
          <div class="logo-sub">Inspection &amp; Reporting</div>
        </div>
      </div>
      <el-menu :default-active="$route.path" router class="side-menu">
        <el-menu-item index="/dashboard">
          <el-icon><Odometer /></el-icon><span>工作台</span>
        </el-menu-item>
        <el-menu-item index="/tasks">
          <el-icon><Box /></el-icon><span>入库任务</span>
        </el-menu-item>
        <el-menu-item index="/review">
          <el-icon><Tickets /></el-icon><span>复核队列</span>
        </el-menu-item>
        <el-menu-item index="/reports">
          <el-icon><DataAnalysis /></el-icon><span>报告中心</span>
        </el-menu-item>
        <el-menu-item index="/exceptions">
          <el-icon><WarningFilled /></el-icon><span>异常中心</span>
        </el-menu-item>
        <template v-if="auth.isAdmin">
          <el-menu-item index="/audit-logs">
            <el-icon><List /></el-icon><span>审计日志</span>
          </el-menu-item>
          <el-menu-item index="/settings/robots">
            <el-icon><Setting /></el-icon><span>系统配置</span>
          </el-menu-item>
          <el-menu-item index="/dev/robot-simulator">
            <el-icon><Monitor /></el-icon><span>机器人模拟器</span>
          </el-menu-item>
        </template>
      </el-menu>
      <div class="side-foot">Demo v0.1 · OCR 模拟引擎</div>
    </el-aside>
    <el-container>
      <el-header class="header">
        <span class="page-crumb">{{ $route.meta.title || '' }}</span>
        <div class="header-right">
          <span class="user">
            <span class="avatar">{{ (auth.user?.displayName || '?').slice(0, 1) }}</span>
            {{ auth.user?.displayName }}（{{ auth.roles.join('/') }}）
          </span>
          <el-button link type="primary" @click="pwdVisible = true">修改密码</el-button>
          <el-button link type="primary" @click="onLogout">退出登录</el-button>
        </div>
      </el-header>
      <el-main class="main">
        <router-view />
      </el-main>

      <el-dialog v-model="pwdVisible" title="修改密码" width="420px">
        <el-form label-width="90px">
          <el-form-item label="原密码">
            <el-input v-model="pwdForm.oldPassword" type="password" show-password />
          </el-form-item>
          <el-form-item label="新密码">
            <el-input v-model="pwdForm.newPassword" type="password" show-password
                      placeholder="至少 8 位" />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="pwdVisible = false">取消</el-button>
          <el-button type="primary" :disabled="pwdForm.newPassword.length < 8"
                     @click="onChangePwd">确认</el-button>
        </template>
      </el-dialog>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useAuthStore } from '../stores/auth'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  Odometer, Box, Tickets, DataAnalysis, WarningFilled, List, Setting, Monitor,
} from '@element-plus/icons-vue'
import { changePassword } from '../api'

const auth = useAuthStore()
const router = useRouter()
const pwdVisible = ref(false)
const pwdForm = reactive({ oldPassword: '', newPassword: '' })

async function onLogout() {
  await auth.logout()
  router.push('/login')
}

async function onChangePwd() {
  await changePassword(pwdForm.oldPassword, pwdForm.newPassword)
  ElMessage.success('密码已修改')
  pwdVisible.value = false
  pwdForm.oldPassword = ''
  pwdForm.newPassword = ''
}
</script>

<style scoped>
.layout { height: 100vh; }
.el-aside {
  background: linear-gradient(180deg, #0d1b33 0%, #0a1626 100%);
  display: flex; flex-direction: column;
}
.logo { display: flex; align-items: center; gap: 10px; padding: 18px 16px 16px;
  border-bottom: 1px solid rgba(125, 211, 252, 0.10); }
.logo svg { filter: drop-shadow(0 0 8px rgba(56,189,248,.5)); flex: none; }
.logo-title { color: #f1f5f9; font-weight: 600; font-size: 14.5px; letter-spacing: .5px; }
.logo-sub { color: #5b7495; font-size: 10.5px; letter-spacing: 1px; margin-top: 2px; }

.side-menu { border-right: none; background: transparent; flex: 1; padding: 10px 10px; }
.side-menu :deep(.el-menu-item) {
  color: #9db2cc; border-radius: 10px; margin-bottom: 4px; height: 44px;
}
.side-menu :deep(.el-menu-item:hover) { background: rgba(125, 211, 252, 0.08);
  color: #e2e8f0; }
.side-menu :deep(.el-menu-item.is-active) {
  background: linear-gradient(90deg, #2563eb, #0ea5e9);
  color: #fff; box-shadow: 0 6px 16px rgba(37, 99, 235, .35);
}
.side-foot { padding: 14px 18px; color: #475f7e; font-size: 11px;
  border-top: 1px solid rgba(125, 211, 252, 0.08); }

.header { display: flex; justify-content: space-between; align-items: center;
  border-bottom: 1px solid #e8ecf2; background: #fff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, .04); z-index: 1; }
.page-crumb { color: #94a3b8; font-size: 13px; }
.header-right { display: flex; align-items: center; }
.user { margin-right: 14px; color: #475569; display: flex; align-items: center; gap: 8px; }
.avatar { width: 28px; height: 28px; border-radius: 50%; color: #fff; font-size: 13px;
  display: inline-flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #60a5fa, #2563eb); }
.main { background: #f4f6fa; }
</style>
