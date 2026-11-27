<template>
  <div>
    <el-card class="filter-card" shadow="never">
      <el-form inline>
        <el-form-item label="状态">
          <el-select v-model="query.status" clearable placeholder="全部" style="width: 140px">
            <el-option label="待处理" value="OPEN" />
            <el-option label="处理中" value="PROCESSING" />
            <el-option label="已解决" value="RESOLVED" />
            <el-option label="已关闭" value="CLOSED" />
          </el-select>
        </el-form-item>
        <el-form-item label="任务号">
          <el-input v-model="query.taskId" clearable style="width: 200px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="load(1)">查询</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-table v-loading="loading" :data="rows">
      <el-table-column prop="exceptionId" label="异常号" width="190" />
      <el-table-column prop="taskId" label="任务号" width="190">
        <template #default="{ row }">
          <router-link :to="`/tasks/${row.taskId}`">{{ row.taskId }}</router-link>
        </template>
      </el-table-column>
      <el-table-column prop="exceptionType" label="类型" width="140" />
      <el-table-column prop="severity" label="级别" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.severity === 'ERROR' ? 'danger' : 'warning'">
            {{ row.severity }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="description" label="说明" show-overflow-tooltip />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag size="small"
                  :type="({ OPEN: 'danger', PROCESSING: 'warning', CLOSED: 'info', RESOLVED: 'success' } as any)[row.status]">
            {{ row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="createdAt" label="创建时间" width="170">
        <template #default="{ row }">{{ row.createdAt?.replace('T', ' ').slice(0, 19) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="150">
        <template #default="{ row }">
          <el-button v-if="row.status === 'OPEN'" link type="primary" size="small"
                     @click="onClaim(row)">认领</el-button>
          <el-button v-if="['OPEN', 'PROCESSING'].includes(row.status)" link
                     type="success" size="small" @click="onClose(row)">关闭</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination style="margin-top: 12px" layout="total, prev, pager, next"
                   :total="total" :page-size="20" :current-page="query.page"
                   @current-change="load" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { claimException, closeException, listExceptions } from '../../api'

const rows = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ page: 1, status: '', taskId: '' })

async function load(page = 1) {
  query.page = page
  loading.value = true
  try {
    const data = await listExceptions({
      page, pageSize: 20,
      status: query.status || undefined,
      taskId: query.taskId || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}

async function onClaim(row: any) {
  await claimException(row.exceptionId)
  ElMessage.success('已认领')
  load()
}

async function onClose(row: any) {
  const { value } = await ElMessageBox.prompt('请填写处理结果', '关闭异常',
    { inputValidator: (v) => !!v || '处理结果必填' })
  await closeException(row.exceptionId, value)
  ElMessage.success('已关闭')
  load()
}

onMounted(() => load(1))
</script>
