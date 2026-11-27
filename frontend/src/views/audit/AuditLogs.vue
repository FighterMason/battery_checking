<template>
  <div>
    <el-card class="filter-card" shadow="never">
      <el-form inline>
        <el-form-item label="操作类型">
          <el-input v-model="query.action" clearable placeholder="如 auth.login"
                    style="width: 170px" />
        </el-form-item>
        <el-form-item label="requestId">
          <el-input v-model="query.requestId" clearable style="width: 220px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="load(1)">查询</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-table v-loading="loading" :data="rows" size="small">
      <el-table-column prop="createdAt" label="时间" width="170">
        <template #default="{ row }">{{ row.createdAt?.replace('T', ' ').slice(0, 19) }}</template>
      </el-table-column>
      <el-table-column prop="action" label="操作" width="170" />
      <el-table-column label="操作者" width="140">
        <template #default="{ row }">{{ row.actorType }}:{{ row.actorId?.slice(-8) ?? '—' }}</template>
      </el-table-column>
      <el-table-column label="业务对象" width="220">
        <template #default="{ row }">
          <span v-if="row.objectId">{{ row.objectType }}:{{ row.objectId }}</span>
          <span v-else>—</span>
        </template>
      </el-table-column>
      <el-table-column prop="result" label="结果" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.result === 'SUCCESS' ? 'success' : 'danger'">
            {{ row.result }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="requestId" label="requestId" width="220" />
      <el-table-column label="摘要">
        <template #default="{ row }">{{ row.summary ? JSON.stringify(row.summary) : '—' }}</template>
      </el-table-column>
    </el-table>

    <el-pagination style="margin-top: 12px" layout="total, prev, pager, next"
                   :total="total" :page-size="20" :current-page="query.page"
                   @current-change="load" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { listAuditLogs } from '../../api'

const rows = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ page: 1, action: '', requestId: '' })

async function load(page = 1) {
  query.page = page
  loading.value = true
  try {
    const data = await listAuditLogs({
      page, pageSize: 20,
      action: query.action || undefined,
      requestId: query.requestId || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}
onMounted(() => load(1))
</script>
