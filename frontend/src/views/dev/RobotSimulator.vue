<template>
  <div>
    <el-alert type="info" :closable="false" style="margin-bottom: 12px"
              title="机器人模拟器：真实调用 /api/v1/robot/* 接口，不伪造任何任务状态或 OCR 结果（需求 §8.11）" />

    <el-row :gutter="16">
      <el-col :span="14">
        <el-card>
          <template #header>
            设备配置
            <el-button size="small" type="warning" plain style="float: right"
                       @click="fetchFreshToken">轮换并填入新凭证</el-button>
          </template>
          <el-form label-width="90px" size="small">
            <el-form-item label="设备凭证">
              <el-input v-model="robotToken" placeholder="robotCode.secret（初始化时打印）"
                        @change="persist" show-password type="password" />
            </el-form-item>
            <el-form-item label="机器人任务号">
              <el-input v-model="robotTaskNo" @change="persist">
                <template #append>
                  <el-button @click="genTaskNo">重新生成</el-button>
                </template>
              </el-input>
            </el-form-item>
          </el-form>
          <el-space wrap>
            <el-button type="primary" :disabled="!!taskId" @click="createTask">1. 创建任务</el-button>
            <el-button :disabled="!taskId" @click="uploadAll">2. 一键上传全部</el-button>
            <el-button :disabled="!taskId" @click="doCompleteUpload">3. 完成上传</el-button>
            <el-button :disabled="!taskId" @click="queryStatus">查询状态</el-button>
            <el-button :disabled="!taskId" @click="queryResult">查询结果</el-button>
            <el-button :disabled="!taskId" type="danger" plain @click="reset">重置</el-button>
          </el-space>
          <div v-if="taskId" style="margin-top: 8px">
            系统任务号：<router-link :to="`/tasks/${taskId}`">{{ taskId }}</router-link>
            · 当前轮次 {{ captureRound }}
            <el-tag v-if="status" size="small" style="margin-left: 8px">{{ status }}</el-tag>
          </div>
        </el-card>

        <el-card style="margin-top: 12px">
          <template #header>七方位照片（选择本地图片）</template>
          <div class="shot-grid">
            <div v-for="shot in SHOTS" :key="shot" class="shot">
              <b>{{ shot }}</b>
              <input type="file" accept="image/jpeg,image/png"
                     @change="(e) => onFile(shot, e)" />
              <div class="shot-state">
                <el-tag v-if="uploaded[shot]" type="success" size="small">已上传</el-tag>
                <el-tag v-else size="small" type="info">未上传</el-tag>
                <el-button v-if="files[shot]" link type="primary" size="small"
                           :disabled="!taskId" @click="uploadOne(shot)">上传</el-button>
              </div>
            </div>
          </div>
        </el-card>

        <el-card style="margin-top: 12px">
          <template #header>异常模拟（验证幂等/重试/恢复，需求 §8.11）</template>
          <el-space wrap>
            <el-button size="small" :disabled="!taskId" @click="dupCreate">重复创建同一任务</el-button>
            <el-button size="small" :disabled="!taskId" @click="dupUpload">重复上传同照片</el-button>
            <el-button size="small" :disabled="!taskId" @click="badSha">上传错误 SHA-256</el-button>
            <el-button size="small" :disabled="!taskId" @click="skipNameplateComplete">
              缺铭牌提交完成
            </el-button>
            <el-button size="small" :disabled="!taskId" @click="dupComplete">
              重复提交完成上传
            </el-button>
          </el-space>
        </el-card>
      </el-col>

      <el-col :span="10">
        <el-card>
          <template #header>
            请求日志
            <el-button link size="small" style="float: right" @click="logs = []">清空</el-button>
          </template>
          <div class="log-panel">
            <div v-for="(log, i) in logs" :key="i" class="log-item">
              <div>
                <el-tag size="small" :type="log.ok ? 'success' : 'danger'">
                  {{ log.status }}
                </el-tag>
                <b style="margin: 0 6px">{{ log.method }}</b>{{ log.url }}
                <span style="color: #909399">（{{ log.ms }}ms）</span>
              </div>
              <div class="log-body">{{ log.body }}</div>
              <div class="log-rid">{{ log.requestId }}</div>
            </div>
            <el-empty v-if="!logs.length" description="暂无请求" :image-size="50" />
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listRobots, rotateRobotToken } from '../../api'

const SHOTS = ['TOP', 'BOTTOM', 'FRONT', 'REAR', 'LEFT', 'RIGHT', 'NAMEPLATE']

const robotToken = ref(localStorage.getItem('sim.token') || '')
const robotTaskNo = ref(localStorage.getItem('sim.taskNo') || '')
const taskId = ref(localStorage.getItem('sim.taskId') || '')
const captureRound = ref(Number(localStorage.getItem('sim.round') || 1))
const status = ref('')
const files = reactive<Record<string, File | null>>({} as any)
const uploaded = reactive<Record<string, boolean>>(JSON.parse(localStorage.getItem('sim.uploaded') || '{}'))
const logs = ref<any[]>([])

function persist() {
  localStorage.setItem('sim.token', robotToken.value)
  localStorage.setItem('sim.taskNo', robotTaskNo.value)
  localStorage.setItem('sim.taskId', taskId.value)
  localStorage.setItem('sim.round', String(captureRound.value))
  localStorage.setItem('sim.uploaded', JSON.stringify(uploaded))
}
function genTaskNo() {
  robotTaskNo.value = `RBT-${new Date().toISOString().slice(0, 10).replace(/-/g, '')}-${Date.now() % 1000000}`
  persist()
}

/** 用当前 ADMIN 会话轮换凭证并直接填入（不经过剪贴板，避免复制引入不可见字符） */
async function fetchFreshToken() {
  await ElMessageBox.confirm(
    '将为 ROBOT-01 生成新凭证并自动填入，旧凭证立即失效。继续？', '轮换凭证',
    { type: 'warning' })
  const robots = await listRobots()
  const robot = robots.find((r: any) => r.robotCode === 'ROBOT-01') ?? robots[0]
  if (!robot) return ElMessage.error('未找到机器人设备')
  const data = await rotateRobotToken(robot.robotId)
  robotToken.value = data.deviceToken
  persist()
  ElMessage.success(`${robot.robotCode} 新凭证已填入并保存`)
}

/** 机器人通道请求：显式携带设备凭证，记录原始请求/响应/requestId/耗时 */
async function call(method: string, url: string, opts: any = {}) {
  const started = performance.now()
  // 粘贴的凭证可能混入零宽字符/空白（聊天窗口复制常见），只保留可打印 ASCII
  const token = robotToken.value.replace(/[^\x21-\x7E]/g, '')
  if (token !== robotToken.value) { robotToken.value = token; persist() }
  // 注意：必须先解构出 opts.headers 再展开其余配置，
  // 否则 ...opts 会整体覆盖 headers，导致 Authorization 丢失（401）
  const { headers: optHeaders, ...rest } = opts
  const headers = { Authorization: `Bearer ${token}`, ...(optHeaders || {}) }
  try {
    const resp = await axios.request({ method, url: `/api/v1${url}`, headers, ...rest })
    pushLog(method, url, resp.status, true, resp.data, started)
    return resp.data
  } catch (e: any) {
    pushLog(method, url, e.response?.status ?? 0, false, e.response?.data ?? e.message, started)
    throw e
  }
}
function pushLog(method: string, url: string, status: number, ok: boolean, data: any, started: number) {
  logs.value.unshift({
    method, url, status, ok, ms: Math.round(performance.now() - started),
    body: JSON.stringify(data)?.slice(0, 400),
    requestId: data?.requestId ?? '',
  })
}

async function createTask(forceKey?: string) {
  const data = await call('post', '/robot/tasks', {
    headers: { 'Idempotency-Key': forceKey || crypto.randomUUID() },
    data: {
      robotTaskNo: robotTaskNo.value, robotCode: 'ROBOT-01', stationCode: 'STATION-01',
      startedAt: new Date().toISOString(), interfaceVersion: '1.0',
    },
  })
  taskId.value = data.data.taskId
  status.value = data.data.status
  persist()
  ElMessage.success(`任务 ${taskId.value}`)
}

async function sha256Of(file: File): Promise<string> {
  const buf = await file.arrayBuffer()
  const hash = await crypto.subtle.digest('SHA-256', buf)
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

function onFile(shot: string, e: Event) {
  files[shot] = (e.target as HTMLInputElement).files?.[0] ?? null
}

async function uploadOne(shot: string, attempt = 1, badSha = false) {
  const file = files[shot]
  if (!file) return ElMessage.warning(`请先选择 ${shot} 图片`)
  const sha = badSha ? '0'.repeat(64) : await sha256Of(file)
  const form = new FormData()
  form.append('file', file)
  form.append('shotCode', shot)
  form.append('captureRound', String(captureRound.value))
  form.append('attemptNo', String(attempt))
  form.append('sha256', sha)
  form.append('fileSize', String(file.size))
  try {
    const data = await call('post', `/robot/tasks/${taskId.value}/images`, { data: form })
    uploaded[shot] = true
    persist()
    return data
  } catch { /* 异常按钮需要展示失败响应，不中断 */ }
}

async function uploadAll() {
  for (const shot of SHOTS) {
    if (!uploaded[shot] && files[shot]) await uploadOne(shot)
  }
  ElMessage.success('上传完成（缺图方位请在完成上传后按提示补拍）')
}

async function doCompleteUpload(forceKey?: string, skipShots: string[] = []) {
  const images = SHOTS.filter((s) => uploaded[s] && !skipShots.includes(s))
    .map((s) => ({ imageId: s, shotCode: s, attemptNo: 1, sha256: '' }))
  try {
    const data = await call('post', `/robot/tasks/${taskId.value}/actions/complete-upload`, {
      headers: { 'Idempotency-Key': forceKey || crypto.randomUUID() },
      data: { captureRound: captureRound.value, images },
    })
    const d = data.data
    status.value = d.status
    if (d.status === 'NEED_RETAKE') {
      captureRound.value = d.nextCaptureRound
      Object.keys(uploaded).forEach((k) => { if (d.missingShots.includes(k)) uploaded[k] = false })
      ElMessage.warning(`需要补拍: ${d.missingShots.join(', ')}，已进入轮次 ${d.nextCaptureRound}`)
    } else if (d.imagesAccepted) {
      ElMessage.success('照片验收通过，OCR 已启动')
    }
    persist()
  } catch { /* 日志已记录 */ }
}

async function queryStatus() {
  const data = await call('get', `/robot/tasks/${taskId.value}/status`)
  status.value = data.data.status
}
async function queryResult() {
  await call('get', `/robot/tasks/${taskId.value}/result`)
}

// ---- 异常模拟 ----
let lastCreateKey = ''
async function dupCreate() {
  // 同一任务号 + 新幂等键：应返回原任务（TASK-06）
  await createTask()
}
async function dupUpload() {
  const shot = SHOTS.find((s) => uploaded[s]) || 'TOP'
  if (!files[shot]) files[shot] = await fetchSampleFile(shot)
  await uploadOne(shot)
}
async function badSha() {
  const shot = SHOTS.find((s) => uploaded[s]) || 'TOP'
  if (!files[shot]) files[shot] = await fetchSampleFile(shot)
  await uploadOne(shot, 99, true)
}
async function skipNameplateComplete() {
  await doCompleteUpload(undefined, ['NAMEPLATE'])
}
async function dupComplete() {
  await doCompleteUpload()
}

/** 无本地文件时生成一张测试图（ canvas → jpeg ） */
async function fetchSampleFile(shot: string): Promise<File> {
  const canvas = document.createElement('canvas')
  canvas.width = 800; canvas.height = 600
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = `hsl(${Math.random() * 360}, 40%, 60%)`
  ctx.fillRect(0, 0, 800, 600)
  ctx.fillStyle = '#fff'; ctx.font = '40px sans-serif'
  ctx.fillText(`${shot} ${new Date().toISOString()}`, 40, 300)
  const blob: Blob = await new Promise((r) => canvas.toBlob((b) => r(b!), 'image/jpeg'))
  return new File([blob], `${shot}.jpg`, { type: 'image/jpeg' })
}

function reset() {
  taskId.value = ''; status.value = ''; captureRound.value = 1
  Object.keys(uploaded).forEach((k) => delete uploaded[k])
  genTaskNo()
}

onMounted(() => { if (!robotTaskNo.value) genTaskNo() })
</script>

<style scoped>
.shot-grid { display: flex; flex-wrap: wrap; gap: 12px; }
.shot { width: 200px; border: 1px dashed #dcdfe6; padding: 8px; border-radius: 4px; }
.shot input { font-size: 12px; margin: 6px 0; width: 100%; }
.shot-state { display: flex; justify-content: space-between; align-items: center; }
.log-panel { max-height: 70vh; overflow: auto; }
.log-item { border-bottom: 1px solid #ebeef5; padding: 6px 0; font-size: 12px; }
.log-body { color: #606266; word-break: break-all; }
.log-rid { color: #c0c4cc; }
</style>
