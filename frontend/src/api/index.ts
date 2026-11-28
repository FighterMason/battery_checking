/**
 * API 层：axios 实例 + 全部接口函数。
 * 前后端唯一通信通道 /api/v1（架构 §1.4）；错误统一在此规范化。
 */
import axios, { AxiosError } from 'axios'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'
import router from '../router'

export const api = axios.create({ baseURL: '/api/v1', timeout: 60000 })

api.interceptors.request.use((config) => {
  const store = useAuthStore()
  if (store.token) config.headers.Authorization = `Bearer ${store.token}`
  return config
})

api.interceptors.response.use(
  (resp) => resp,
  (error: AxiosError<any>) => {
    const body = error.response?.data
    const normalized = {
      status: error.response?.status ?? 0,
      code: body?.code ?? 'NETWORK_ERROR',
      message: body?.message ?? '网络异常，请稍后重试',
      details: body?.details,
      requestId: body?.requestId ?? error.response?.headers?.['x-request-id'],
    }
    if (normalized.status === 401 && router.currentRoute.value.path !== '/login') {
      const store = useAuthStore()
      store.clear()
      router.push({ path: '/login', query: { redirect: router.currentRoute.value.fullPath } })
    }
    ElMessage.error(`${normalized.message}${normalized.requestId ? `（${normalized.requestId}）` : ''}`)
    return Promise.reject(normalized)
  },
)

// ---------- 认证 ----------
export const login = (username: string, password: string) =>
  api.post('/auth/login', { username, password }).then((r) => r.data.data)
export const getMe = () => api.get('/auth/me').then((r) => r.data.data)
export const logout = () => api.post('/auth/logout').then((r) => r.data.data)

// ---------- 工作台 / 任务 ----------
export const getDashboard = () => api.get('/dashboard/summary').then((r) => r.data.data)
export const listTasks = (params: any) => api.get('/tasks', { params }).then((r) => r.data.data)
export const createManualTask = (data: any) => api.post('/tasks', data).then((r) => r.data.data)
export const getTask = (id: string) => api.get(`/tasks/${id}`).then((r) => r.data.data)
export const cancelTask = (id: string, reason: string) =>
  api.post(`/tasks/${id}/actions/cancel`, { reason },
    { headers: { 'Idempotency-Key': crypto.randomUUID() } }).then((r) => r.data.data)

// ---------- 照片 ----------
export const listImages = (taskId: string) =>
  api.get(`/tasks/${taskId}/images`).then((r) => r.data.data)
export const uploadImage = (taskId: string, form: FormData) =>
  api.post(`/tasks/${taskId}/images`, form).then((r) => r.data.data)
export const completeUpload = (taskId: string, body: any) =>
  api.post(`/tasks/${taskId}/actions/complete-upload`, body,
    { headers: { 'Idempotency-Key': crypto.randomUUID() } }).then((r) => r.data.data)

/** 授权图片 → ObjectURL（el-image 无法携带 Authorization 头） */
export const fetchImageUrl = async (imageId: string, variant: 'original' | 'thumbnail') => {
  const resp = await api.get(`/images/${imageId}/file`, {
    params: { variant }, responseType: 'blob',
  })
  return URL.createObjectURL(resp.data)
}

// ---------- 复核 ----------
export const getOcrLatest = (taskId: string) =>
  api.get(`/tasks/${taskId}/ocr/latest`).then((r) => r.data.data)
export const getFields = (taskId: string) =>
  api.get(`/tasks/${taskId}/nameplate-fields`).then((r) => r.data.data)
export const getChangeLogs = (taskId: string) =>
  api.get(`/tasks/${taskId}/change-logs`).then((r) => r.data.data)
export const saveReview = (taskId: string, body: any) =>
  api.put(`/tasks/${taskId}/review`, body).then((r) => r.data.data)
export const reprocessOcr = (taskId: string) =>
  api.post(`/tasks/${taskId}/actions/reprocess-ocr`).then((r) => r.data.data)
export const confirmReview = (taskId: string, body: any) =>
  api.post(`/tasks/${taskId}/actions/confirm-review`, body,
    { headers: { 'Idempotency-Key': crypto.randomUUID() } }).then((r) => r.data.data)

// ---------- 报告 ----------
export const listReports = (params: any) => api.get('/reports', { params }).then((r) => r.data.data)
export const getReport = (id: string) => api.get(`/reports/${id}`).then((r) => r.data.data)
export const issueReport = (id: string, comment?: string) =>
  api.post(`/reports/${id}/actions/issue`, { comment },
    { headers: { 'Idempotency-Key': crypto.randomUUID() } }).then((r) => r.data.data)
export const regenerateReport = (taskId: string) =>
  api.post(`/tasks/${taskId}/report/generate`, null,
    { headers: { 'Idempotency-Key': crypto.randomUUID() } }).then((r) => r.data.data)
export const fetchReportUrl = async (reportId: string) => {
  const resp = await api.get(`/reports/${reportId}/file`, { responseType: 'blob' })
  return URL.createObjectURL(resp.data)
}

// ---------- 任务动作（阶段二） ----------
export const retakeTask = (taskId: string, body: any) =>
  api.post(`/tasks/${taskId}/actions/retake`, body).then((r) => r.data.data)
export const retryTask = (taskId: string) =>
  api.post(`/tasks/${taskId}/actions/retry`).then((r) => r.data.data)
export const rejectReport = (reportId: string, body: any) =>
  api.post(`/reports/${reportId}/actions/reject`, body).then((r) => r.data.data)
export const voidReport = (reportId: string, reason: string) =>
  api.post(`/reports/${reportId}/actions/void`, { reason },
    { headers: { 'Idempotency-Key': crypto.randomUUID() } }).then((r) => r.data.data)
export const reviseReport = (reportId: string, reason: string) =>
  api.post(`/reports/${reportId}/actions/revise`, { reason },
    { headers: { 'Idempotency-Key': crypto.randomUUID() } }).then((r) => r.data.data)

// ---------- 异常中心 ----------
export const listExceptions = (params: any) =>
  api.get('/exceptions', { params }).then((r) => r.data.data)
export const claimException = (id: string) =>
  api.post(`/exceptions/${id}/actions/claim`).then((r) => r.data.data)
export const closeException = (id: string, resolution: string) =>
  api.post(`/exceptions/${id}/actions/close`, { resolution }).then((r) => r.data.data)

// ---------- 审计 / 配置 ----------
export const listAuditLogs = (params: any) =>
  api.get('/audit-logs', { params }).then((r) => r.data.data)
export const listRobots = () => api.get('/settings/robots').then((r) => r.data.data)
export const createRobot = (body: any) =>
  api.post('/settings/robots', body).then((r) => r.data.data)
export const rotateRobotToken = (robotId: string) =>
  api.post(`/settings/robots/${robotId}/actions/rotate-token`).then((r) => r.data.data)
export const getSystemConfig = () =>
  api.get('/settings/system').then((r) => r.data.data)
// ---------- OCR 测试台 ----------
export const getOcrConfig = () =>
  api.get('/settings/ocr').then((r) => r.data.data)
export const testOcr = (form: FormData) =>
  api.post('/settings/ocr/test', form, { timeout: 120000 }).then((r) => r.data.data)
export const changePassword = (oldPassword: string, newPassword: string) =>
  api.post('/auth/change-password', { oldPassword, newPassword }).then((r) => r.data.data)
