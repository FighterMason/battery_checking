<template>
  <div>
    <el-alert type="info" :closable="false" style="margin-bottom: 12px"
              title="复核队列：待复核与待人工处理任务，点击行进入复核页" />
    <el-table v-loading="loading" :data="rows"
              @row-click="(r: any) => $router.push(`/tasks/${r.taskId}`)">
      <el-table-column prop="taskId" label="任务号" width="200" />
      <el-table-column prop="robotCode" label="机器人" width="110">
        <template #default="{ row }">{{ row.robotCode || '人工' }}</template>
      </el-table-column>
      <el-table-column label="状态" width="130">
        <template #default="{ row }"><StatusTag :status="row.status" /></template>
      </el-table-column>
      <el-table-column prop="ocrStatus" label="OCR" width="110" />
      <el-table-column label="照片" width="90">
        <template #default="{ row }">
          {{ row.photoProgress.accepted }}/{{ row.photoProgress.required }}
        </template>
      </el-table-column>
      <el-table-column prop="createdAt" label="创建时间" width="180">
        <template #default="{ row }">{{ row.createdAt?.replace('T', ' ').slice(0, 19) }}</template>
      </el-table-column>
      <el-table-column label="等待时长">
        <template #default="{ row }">{{ waitTime(row.createdAt) }}</template>
      </el-table-column>
    </el-table>
    <el-pagination style="margin-top: 12px" layout="total, prev, pager, next"
                   :total="total" :page-size="20" :current-page="page"
                   @current-change="load" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { listTasks } from '../../api'
import StatusTag from '../../components/StatusTag.vue'

const rows = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const page = ref(1)

function waitTime(created: string) {
  const mins = Math.floor((Date.now() - new Date(created).getTime()) / 60000)
  return mins < 60 ? `${mins} 分钟` : `${Math.floor(mins / 60)} 小时 ${mins % 60} 分`
}

async function load(p = 1) {
  page.value = p
  loading.value = true
  try {
    // 待复核 + 待人工处理（需求 §8.5）
    const [a, b] = await Promise.all([
      listTasks({ page: p, pageSize: 20, status: 'WAITING_REVIEW' }),
      listTasks({ page: 1, pageSize: 20, status: 'MANUAL_PROCESSING' }),
    ])
    rows.value = [...b.items, ...a.items]
    total.value = a.total + b.total
  } finally {
    loading.value = false
  }
}
onMounted(() => load(1))
</script>
