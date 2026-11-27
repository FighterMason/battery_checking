<template>
  <div>
    <el-card class="filter-card" shadow="never">
      <el-form inline>
        <el-form-item label="电池包编码">
          <el-input v-model="query.packCode" clearable style="width: 180px" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="query.status" clearable placeholder="全部" style="width: 130px">
            <el-option label="草稿" value="DRAFT" />
            <el-option label="已签发" value="ISSUED" />
            <el-option label="已作废" value="VOID" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="load(1)">查询</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-table v-loading="loading" :data="rows"
              @row-click="(r: any) => $router.push(`/reports/${r.reportId}`)">
      <el-table-column prop="reportNo" label="报告号" width="200" />
      <el-table-column label="版本" width="70">
        <template #default="{ row }">v{{ row.version }}</template>
      </el-table-column>
      <el-table-column prop="taskId" label="任务号" width="200" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }"><StatusTag :status="row.status" /></template>
      </el-table-column>
      <el-table-column prop="generatedAt" label="生成时间" width="180">
        <template #default="{ row }">{{ row.generatedAt?.replace('T', ' ').slice(0, 19) }}</template>
      </el-table-column>
      <el-table-column prop="issuedAt" label="签发时间" width="180">
        <template #default="{ row }">{{ row.issuedAt?.replace('T', ' ').slice(0, 19) || '—' }}</template>
      </el-table-column>
    </el-table>

    <el-pagination style="margin-top: 12px" layout="total, prev, pager, next"
                   :total="total" :page-size="20" :current-page="query.page"
                   @current-change="load" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { listReports } from '../../api'
import StatusTag from '../../components/StatusTag.vue'

const rows = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ page: 1, packCode: '', status: '' })

async function load(page = 1) {
  query.page = page
  loading.value = true
  try {
    const data = await listReports({
      page, pageSize: 20,
      packCode: query.packCode || undefined,
      status: query.status || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}
onMounted(() => load(1))
</script>
