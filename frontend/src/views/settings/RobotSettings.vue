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
  createRobot, getSystemConfig, listRobots, rotateRobotToken,
} from '../../api'

const robots = ref<any[]>([])
const config = ref<any>({})
const loading = ref(false)
const createVisible = ref(false)
const tokenVisible = ref(false)
const newToken = ref('')
const form = reactive({ robotCode: '', name: '', stationCode: 'STATION-01' })

async function load() {
  loading.value = true
  try {
    robots.value = await listRobots()
    config.value = await getSystemConfig()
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
