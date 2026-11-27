<template>
  <div>
    <el-card class="filter-card" shadow="never">
      <el-form inline>
        <el-form-item label="状态">
          <el-select v-model="query.status" clearable placeholder="全部" style="width: 150px">
            <el-option v-for="s in STATUSES" :key="s" :label="STATUS_LABELS[s] ?? s" :value="s" />
          </el-select>
        </el-form-item>
        <el-form-item label="电池包编码">
          <el-input v-model="query.packCode" clearable style="width: 180px" />
        </el-form-item>
        <el-form-item label="任务号">
          <el-input v-model="query.keyword" clearable placeholder="系统/机器人任务号"
                    style="width: 200px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="load(1)">查询</el-button>
          <el-button v-if="auth.canOperate" @click="createVisible = true">人工创建任务</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-table v-loading="loading" :data="rows" @row-click="(r: any) => $router.push(`/tasks/${r.taskId}`)">
      <el-table-column prop="taskId" label="任务号" width="200" />
      <el-table-column prop="robotTaskNo" label="机器人任务号" width="180">
        <template #default="{ row }">{{ row.robotTaskNo || '—' }}</template>
      </el-table-column>
      <el-table-column prop="confirmedPackCode" label="电池包编码" width="160">
        <template #default="{ row }">{{ row.confirmedPackCode || '—' }}</template>
      </el-table-column>
      <el-table-column prop="robotCode" label="机器人" width="110">
        <template #default="{ row }">{{ row.robotCode || '人工' }}</template>
      </el-table-column>
      <el-table-column label="状态" width="120">
        <template #default="{ row }"><StatusTag :status="row.status" /></template>
      </el-table-column>
      <el-table-column label="照片" width="80">
        <template #default="{ row }">
          {{ row.photoProgress.accepted }}/{{ row.photoProgress.required }}
        </template>
      </el-table-column>
      <el-table-column prop="ocrStatus" label="OCR" width="110">
        <template #default="{ row }">{{ row.ocrStatus || '—' }}</template>
      </el-table-column>
      <el-table-column prop="reportNo" label="报告号" width="180">
        <template #default="{ row }">{{ row.reportNo || '—' }}</template>
      </el-table-column>
      <el-table-column prop="createdAt" label="创建时间" width="170">
        <template #default="{ row }">{{ row.createdAt?.replace('T', ' ').slice(0, 19) }}</template>
      </el-table-column>
    </el-table>

    <el-pagination style="margin-top: 12px" layout="total, prev, pager, next"
                   :total="total" :page-size="query.pageSize" :current-page="query.page"
                   @current-change="load" />

    <el-dialog v-model="createVisible" title="人工创建任务" width="420px">
      <el-form label-width="90px">
        <el-form-item label="工位编号">
          <el-input v-model="createForm.stationCode" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="createForm.remark" type="textarea" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" :disabled="creating"
                   @click="onCreate">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createManualTask, listTasks } from '../../api'
import { useAuthStore } from '../../stores/auth'
import { STATUS_LABELS } from '../../utils/labels'
import StatusTag from '../../components/StatusTag.vue'

const STATUSES = ['CAPTURING', 'UPLOADING', 'NEED_RETAKE', 'IMAGES_ACCEPTED',
  'PROCESSING', 'WAITING_REVIEW', 'MANUAL_PROCESSING', 'READY_TO_ISSUE',
  'REPORT_ISSUED', 'FAILED', 'CANCELLED']

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const rows = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const query = reactive({
  page: 1, pageSize: 20,
  status: (route.query.status as string) || '',
  packCode: '', keyword: '',
})
const createVisible = ref(false)
const creating = ref(false)
const createForm = reactive({ stationCode: 'STATION-01', remark: '' })

async function load(page = query.page) {
  query.page = page
  loading.value = true
  try {
    const data = await listTasks({
      page: query.page, pageSize: query.pageSize,
      status: query.status || undefined,
      packCode: query.packCode || undefined,
      keyword: query.keyword || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}

async function onCreate() {
  creating.value = true
  try {
    const data = await createManualTask({ ...createForm })
    createVisible.value = false
    ElMessage.success('任务已创建')
    router.push(`/tasks/${data.taskId}`)
  } finally {
    creating.value = false
  }
}

onMounted(() => load(1))
</script>
