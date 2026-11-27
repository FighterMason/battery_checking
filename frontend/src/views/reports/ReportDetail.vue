<template>
  <div v-loading="loading">
    <el-page-header :title="report.reportNo" @back="$router.push('/reports')">
      <template #content>
        <span style="margin-right: 12px">{{ report.reportNo }} v{{ report.version }}</span>
        <StatusTag :status="report.status" />
      </template>
      <template #extra>
        <el-button size="small" @click="download">下载</el-button>
        <el-button v-if="auth.canIssue && report.status === 'DRAFT'" size="small"
                   type="warning" plain @click="onReject">退回</el-button>
        <el-button v-if="auth.canIssue && report.status === 'DRAFT'" size="small"
                   type="primary" @click="onIssue">签发</el-button>
        <el-button v-if="auth.canIssue && report.status === 'ISSUED'" size="small"
                   type="warning" plain @click="onRevise">修订</el-button>
        <el-button v-if="auth.canIssue && report.status === 'ISSUED'" size="small"
                   type="danger" plain @click="onVoid">作废</el-button>
      </template>
    </el-page-header>

    <el-row :gutter="16" style="margin-top: 12px">
      <el-col :span="17">
        <iframe v-if="pdfUrl" :src="pdfUrl" class="pdf-frame" />
        <el-alert v-else type="warning" :closable="false"
                  title="PDF 加载失败或尚未生成" />
      </el-col>
      <el-col :span="7">
        <el-card>
          <template #header>报告信息</template>
          <el-descriptions :column="1" size="small" border>
            <el-descriptions-item label="任务号">
              <router-link :to="`/tasks/${report.taskId}`">{{ report.taskId }}</router-link>
            </el-descriptions-item>
            <el-descriptions-item label="模板版本">{{ report.templateVersion }}</el-descriptions-item>
            <el-descriptions-item label="文件摘要">{{ report.sha256?.slice(0, 16) }}…</el-descriptions-item>
            <el-descriptions-item label="生成时间">{{ fmt(report.generatedAt) }}</el-descriptions-item>
            <el-descriptions-item label="签发时间">{{ fmt(report.issuedAt) }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { fetchReportUrl, getReport, issueReport, rejectReport, reviseReport, voidReport } from '../../api'
import { useAuthStore } from '../../stores/auth'
import StatusTag from '../../components/StatusTag.vue'

const route = useRoute()
const auth = useAuthStore()
const reportId = route.params.reportId as string
const report = ref<any>({})
const pdfUrl = ref('')
const loading = ref(false)
const fmt = (s?: string) => s?.replace('T', ' ').slice(0, 19) ?? '—'

async function load() {
  loading.value = true
  try {
    report.value = await getReport(reportId)
    if (report.value.storageKey !== null || report.value.status) {
      try { pdfUrl.value = await fetchReportUrl(reportId) } catch { /* 提示由拦截器处理 */ }
    }
  } finally {
    loading.value = false
  }
}

async function onIssue() {
  await ElMessageBox.confirm('签发后报告内容锁定，不可修改。确认签发？', '签发确认',
    { type: 'warning' })
  await issueReport(reportId, '复核资料完整，同意签发')
  ElMessage.success('已签发')
  await load()
}

async function onReject() {
  const { value } = await ElMessageBox.prompt('请填写退回原因', '退回草稿', {
    inputValidator: (v) => !!v || '原因必填',
  })
  await rejectReport(reportId, { targetStatus: 'WAITING_REVIEW', reason: value })
  ElMessage.success('已退回待复核')
  await load()
}

async function onRevise() {
  const { value } = await ElMessageBox.prompt('请填写修订原因（将生成新版本草稿）', '修订报告',
    { inputValidator: (v) => !!v || '原因必填' })
  const data = await reviseReport(reportId, value)
  ElMessage.success(`已生成修订草稿 v${data.version}`)
  await load()
}

async function onVoid() {
  const { value } = await ElMessageBox.prompt('作废后报告不可恢复。请填写作废原因', '作废报告',
    { inputValidator: (v) => !!v || '原因必填', type: 'warning' })
  await ElMessageBox.confirm('确认作废该报告？', '二次确认', { type: 'error' })
  await voidReport(reportId, value)
  ElMessage.success('已作废')
  await load()
}

async function download() {
  const url = await fetchReportUrl(reportId)
  const a = document.createElement('a')
  a.href = url
  a.download = `${report.value.reportNo}_v${report.value.version}.pdf`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(load)
</script>

<style scoped>
.pdf-frame { width: 100%; height: 78vh; border: 1px solid #dcdfe6; }
</style>
