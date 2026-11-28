<template>
  <div>
    <el-card>
      <template #header>
        机器人与工位
        <el-button type="primary" size="small" style="float: right"
                   @click="createVisible = true">新增机器人</el-button>
      </template>
      <el-table :data="robots" v-loading="loading">
        <el-table-column prop="robotCode" label="编号" width="120" />
        <el-table-column prop="name" label="名称" width="160" />
        <el-table-column prop="stationCode" label="工位" width="120" />
        <el-table-column label="在线" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.online ? 'success' : 'info'">
              {{ row.online ? '在线' : '离线' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="deviceStatus" label="设备状态" width="100">
          <template #default="{ row }">{{ row.deviceStatus || '—' }}</template>
        </el-table-column>
        <el-table-column prop="softwareVersion" label="软件版本" width="100">
          <template #default="{ row }">{{ row.softwareVersion || '—' }}</template>
        </el-table-column>
        <el-table-column prop="lastHeartbeatAt" label="最后心跳" width="170">
          <template #default="{ row }">{{ row.lastHeartbeatAt?.replace('T', ' ').slice(0, 19) || '从未' }}</template>
        </el-table-column>
        <el-table-column prop="status" label="启用" width="80" />
        <el-table-column label="操作">
          <template #default="{ row }">
            <el-button link type="warning" size="small" @click="onRotate(row)">
              轮换凭证
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card style="margin-top: 12px">
      <template #header>OCR 识别测试台</template>
      <el-descriptions :column="4" border size="small" style="margin-bottom: 14px">
        <el-descriptions-item label="引擎">{{ ocrConfig.engine || '—' }}</el-descriptions-item>
        <el-descriptions-item label="模型">{{ ocrConfig.model || '—' }}</el-descriptions-item>
        <el-descriptions-item label="服务地址">{{ ocrConfig.baseUrl || '—' }}</el-descriptions-item>
        <el-descriptions-item label="密钥">
          <el-tag v-if="ocrConfig.apiKeyConfigured" size="small" type="success">
            {{ ocrConfig.apiKeyMasked }}
          </el-tag>
          <el-tag v-else size="small" type="danger">未配置</el-tag>
        </el-descriptions-item>
      </el-descriptions>

      <el-alert v-if="ocrConfig.engine === 'MOCK'" type="info" :closable="false"
                style="margin-bottom: 12px"
                title="当前为 MOCK 引擎，返回演示数据；切换 QWEN_VL 请在 .env 配置 OCR_ENGINE 与密钥" />
      <el-alert v-else type="warning" :closable="false" style="margin-bottom: 12px"
                title="下方密钥/模型仅本次测试临时生效，不会被保存；长期使用请写入 .env 环境配置" />

      <div class="ocr-test-form">
        <el-upload :auto-upload="false" :limit="1" accept="image/jpeg,image/png"
                   :on-change="(f: any) => (testFile = f.raw)" :on-remove="() => (testFile = null)"
                   style="width: 320px">
          <el-button>选择铭牌照片</el-button>
          <template #tip><span class="tip">JPEG/PNG，≤{{ config.imageMaxSizeMb }}MB</span></template>
        </el-upload>
        <el-input v-model="testApiKey" type="password" show-password
                  placeholder="临时密钥（留空用环境配置）" style="width: 260px" />
        <el-input v-model="testModel" placeholder="临时模型（留空用默认）" style="width: 200px" />
        <el-button type="primary" :loading="testing" :disabled="!testFile"
                   @click="runTest">开始识别</el-button>
      </div>

      <template v-if="testResult">
        <el-divider />
        <div class="ocr-result-head">
          <el-tag :type="testResult.status === 'SUCCEEDED' ? 'success' : 'danger'">
            {{ testResult.status }}
          </el-tag>
          <span>{{ testResult.engineCode }}@{{ testResult.engineVersion }}</span>
          <span>耗时 {{ (testResult.durationMs / 1000).toFixed(1) }}s</span>
          <span v-if="testResult.errorMessage" class="err">
            {{ testResult.errorCode }}：{{ testResult.errorMessage }}
          </span>
        </div>
        <el-table :data="testResult.fields" size="small" style="margin-top: 10px">
          <el-table-column prop="fieldName" label="字段" width="120" />
          <el-table-column prop="rawValue" label="识别值" min-width="220" show-overflow-tooltip />
          <el-table-column label="校验" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="validTagType(row.validationStatus)">
                {{ row.validationStatus }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="validationMessage" label="校验说明" min-width="200">
            <template #default="{ row }">{{ row.validationMessage || '—' }}</template>
          </el-table-column>
        </el-table>
        <el-collapse style="margin-top: 10px">
          <el-collapse-item title="模型原始输出（rawText 留痕）" name="raw">
            <pre class="raw-text">{{ testResult.rawText || '（无）' }}</pre>
          </el-collapse-item>
        </el-collapse>
      </template>
    </el-card>

    <el-card style="margin-top: 12px">
      <template #header>系统参数（只读，来自环境配置）</template>
      <el-descriptions :column="3" border size="small">
        <el-descriptions-item label="照片上限">{{ config.imageMaxSizeMb }} MB</el-descriptions-item>
        <el-descriptions-item label="允许格式">{{ config.imageAllowedFormats?.join(', ') }}</el-descriptions-item>
        <el-descriptions-item label="最大补拍轮次">{{ config.maxRetakeRounds }}</el-descriptions-item>
        <el-descriptions-item label="OCR 引擎">{{ config.ocrEngine }}</el-descriptions-item>
        <el-descriptions-item label="OCR 重试">{{ config.ocrMaxRetry }}</el-descriptions-item>
        <el-descriptions-item label="模板版本">{{ config.templateVersion }}</el-descriptions-item>
        <el-descriptions-item label="必需方位" :span="3">
          {{ config.requiredShots?.join(', ') }}
        </el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-dialog v-model="createVisible" title="新增机器人" width="420px">
      <el-form label-width="90px">
        <el-form-item label="编号"><el-input v-model="form.robotCode" /></el-form-item>
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="工位"><el-input v-model="form.stationCode" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" @click="onCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="tokenVisible" title="设备凭证（仅此一次显示）" width="520px">
      <el-alert type="warning" :closable="false"
                title="请立即复制保存，关闭后无法再次查看（需求 §8.9）" />
      <el-input v-model="newToken" readonly style="margin-top: 12px">
        <template #append>
          <el-button @click="copyToken">复制</el-button>
        </template>
      </el-input>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createRobot, getOcrConfig, getSystemConfig, listRobots, rotateRobotToken, testOcr,
} from '../../api'

const robots = ref<any[]>([])
const config = ref<any>({})
const loading = ref(false)
const createVisible = ref(false)
const tokenVisible = ref(false)
const newToken = ref('')
const form = reactive({ robotCode: '', name: '', stationCode: 'STATION-01' })

// ---------- OCR 测试台 ----------
const ocrConfig = ref<any>({})
const testFile = ref<File | null>(null)
const testApiKey = ref('')
const testModel = ref('')
const testing = ref(false)
const testResult = ref<any>(null)

function validTagType(status: string) {
  if (status === 'VALID') return 'success'
  if (status === 'WARNING') return 'warning'
  return 'danger'
}

async function runTest() {
  if (!testFile.value || testing.value) return
  testing.value = true
  try {
    const fd = new FormData()
    fd.append('file', testFile.value)
    if (testApiKey.value.trim()) fd.append('apiKey', testApiKey.value.trim())
    if (testModel.value.trim()) fd.append('model', testModel.value.trim())
    testResult.value = await testOcr(fd)
    ElMessage.success('识别完成')
  } catch {
    /* 错误提示由拦截器统一弹出 */
  } finally {
    testing.value = false
  }
}

async function load() {
  loading.value = true
  try {
    robots.value = await listRobots()
    config.value = await getSystemConfig()
    ocrConfig.value = await getOcrConfig()
  } finally {
    loading.value = false
  }
}

async function onCreate() {
  const data = await createRobot({ ...form })
  createVisible.value = false
  newToken.value = data.deviceToken
  tokenVisible.value = true
  load()
}

async function onRotate(row: any) {
  await ElMessageBox.confirm(
    `轮换 ${row.robotCode} 的设备凭证？旧凭证将立即失效。`, '轮换凭证',
    { type: 'warning' })
  const data = await rotateRobotToken(row.robotId)
  newToken.value = data.deviceToken
  tokenVisible.value = true
}

async function copyToken() {
  await navigator.clipboard.writeText(newToken.value)
  ElMessage.success('已复制')
}

onMounted(load)
</script>

<style scoped>
.ocr-test-form { display: flex; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.ocr-test-form .tip { margin-left: 8px; color: #94a3b8; font-size: 12px; }
.ocr-result-head { display: flex; align-items: center; gap: 14px;
  color: #475569; font-size: 13px; }
.ocr-result-head .err { color: #dc2626; }
.raw-text { margin: 0; padding: 10px; background: #f8fafc; border-radius: 6px;
  font-size: 12px; line-height: 1.7; white-space: pre-wrap; word-break: break-all;
  max-height: 260px; overflow: auto; }
</style>
