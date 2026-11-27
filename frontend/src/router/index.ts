import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: () => import('../views/Login.vue') },
    {
      path: '/',
      component: () => import('../layout/MainLayout.vue'),
      redirect: '/dashboard',
      children: [
        { path: 'dashboard', component: () => import('../views/Dashboard.vue') },
        { path: 'tasks', component: () => import('../views/tasks/TaskList.vue') },
        { path: 'tasks/:taskId', component: () => import('../views/tasks/TaskDetail.vue') },
        { path: 'review', component: () => import('../views/review/ReviewQueue.vue') },
        { path: 'reports', component: () => import('../views/reports/ReportList.vue') },
        { path: 'reports/:reportId', component: () => import('../views/reports/ReportDetail.vue') },
        { path: 'exceptions', component: () => import('../views/exceptions/ExceptionCenter.vue') },
        // 审计与系统配置：仅 ADMIN（需求 §8.8/§8.9，后端逐接口校验）
        { path: 'audit-logs', component: () => import('../views/audit/AuditLogs.vue'),
          meta: { roles: ['ADMIN'] } },
        { path: 'settings/robots', component: () => import('../views/settings/RobotSettings.vue'),
          meta: { roles: ['ADMIN'] } },
        // 机器人模拟器：Demo 联调必备（需求 §8.11），仅 ADMIN 可见
        { path: 'dev/robot-simulator', component: () => import('../views/dev/RobotSimulator.vue'),
          meta: { roles: ['ADMIN'] } },
      ],
    },
  ],
})

router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  if (!token && to.path !== '/login') {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  const need = to.meta.roles as string[] | undefined
  if (need) {
    const user = JSON.parse(localStorage.getItem('user') || 'null')
    if (!user?.roleCodes?.some((r: string) => need.includes(r))) return { path: '/dashboard' }
  }
})

export default router
