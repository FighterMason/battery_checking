<template>
  <div v-loading="loading">
    <el-page-header :title="task.taskId" @back="$router.push('/tasks')">
      <template #content>
        <span style="margin-right: 12px">{{ task.taskId }}</span>
        <StatusTag :status="task.status" />
      </template>
      <template #extra>
        <el-button v-if="auth.canOperate && retakeable" type="warning" plain size="small"
                   @click="retakeVisible = true">要求补拍</el-button>
        <el-button v-if="auth.canOperate && task.status === 'FAILED'" type="primary" plain
                   size="small" @click="onRetry">重试</el-button>
        <el-button v-if="auth.canOperate && !['REPORT_ISSUED', 'CANCELLED'].includes(task.status)"
                   type="danger" plain size="small" @click="onCancel">取消任务</el-button>
      </template>
    </el-page-header>

    <el-alert v-if="fields?.duplicatePackCode" type="warning" style="margin-top: 12px"
              :closable="false">
      电池包编码 {{ fields.duplicatePackCode.value }} 已存在于历史任务：
      <router-link v-for="t in fields.duplicatePackCode.historyTasks" :key="t.taskId"
                   :to="`/tasks/${t.taskId}`" style="margin-right: 8px">{{ t.taskId }}</router-link>
      （仅预警，可继续）
    </el-alert>

    <el-tabs v-model="tab" style="margin-top: 12px">
      <!-- A. 概览 -->
      <el-tab-pane label="概览" name="overview">
        <el-descriptions :column="3" border>
          <el-descriptions-item label="系统任务号">{{ task.taskId }}</el-descriptions-item>
          <el-descriptions-item label="机器人任务号">{{ task.robotTaskNo || '—' }}</el-descriptions-item>
          <el-descriptions-item label="来源">{{ task.source === 'ROBOT' ? '机器人' : '人工' }}</el-descriptions-item>
          <el-descriptions-item label="机器人">{{ task.robotCode || '—' }}</el-descriptions-item>
          <el-descriptions-item label="工位">{{ task.stationCode }}</el-descriptions-item>
          <el-descriptions-item label="拍摄轮次">{{ task.captureRound }}</el-descriptions-item>
          <el-descriptions-item label="照片进度">
            {{ task.photoProgress?.accepted }}/{{ task.photoProgress?.required }}
          </el-descriptions-item>
          <el-descriptions-item label="OCR 状态">{{ task.ocrStatus || '—' }}</el-descriptions-item>
          <el-descriptions-item label="电池包编码">{{ task.confirmedPackCode || '—' }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ fmt(task.createdAt) }}</el-descriptions-item>
          <el-descriptions-item label="复核时间">{{ fmt(task.reviewedAt) }}</el-descriptions-item>
          <el-descriptions-item v-if="task.failedStage" label="失败阶段">
            <el-tag type="danger" size="small">{{ task.failedStage }}</el-tag>
          </el-descriptions-item>
        </el-descriptions>
      </el-tab-pane>

      <!-- B. 照片 -->
      <el-tab-pane label="照片" name="photos">
        <div class="photo-grid">
          <el-card v-for="img in images.current" :key="img.imageId" class="photo-card">
            <AuthedImage :image-id="img.imageId" variant="thumbnail" :alt="img.shotCode" />
            <div class="photo-meta">
              <b>{{ shotLabel(img.shotCode) }}</b>
              <StatusTag v-if="img.receiveStatus !== 'ACCEPTED'" :status="img.receiveStatus" />
            </div>
            <div class="photo-sub">
              轮次 {{ img.captureRound }} / 尝试 {{ img.attemptNo }} ·
              {{ (img.fileSize / 1024).toFixed(0) }}KB
            </div>
            <el-button link type="primary" size="small"
                       @click="previewOriginal(img.imageId)">查看原图</el-button>
          </el-card>
        </div>
        <el-empty v-if="!images.current?.length" description="暂无照片" />
        <template v-if="images.history?.length">
          <el-divider>历史版本（{{ images.history.length }}）</el-divider>
          <div class="photo-grid">
            <el-card v-for="img in images.history" :key="img.imageId" class="photo-card old">
              <AuthedImage :image-id="img.imageId" variant="thumbnail" :alt="img.shotCode" />
              <div class="photo-sub">{{ shotLabel(img.shotCode) }} · 轮次 {{ img.captureRound }} /
                尝试 {{ img.attemptNo }} · {{ img.receiveStatus }}</div>
            </el-card>
          </div>
        </template>
      </el-tab-pane>

      <!-- C. 识别复核 -->
      <el-tab-pane label="识别复核" name="review">
        <el-row :gutter="16">
          <el-col :span="10">
            <el-card>
              <template #header>
                铭牌原图
                <span v-if="ocrRun" style="float: right; color: #909399; font-size: 12px">
                  {{ ocrRun.engineCode }} · 置信度 {{ ocrRun.confidence ?? '—' }} ·
                  {{ ocrRun.durationMs }}ms
                </span>
              </template>
              <AuthedImage v-if="nameplateImage" :image-id="nameplateImage.imageId"
                           variant="original" alt="铭牌" style="width: 100%" />
              <el-empty v-else description="无铭牌照片" :image-size="60" />
            </el-card>
          </el-col>
          <el-col :span="14">
            <el-alert v-if="ocrRun?.engineCode === 'DEMO_OCR'" type="info" :closable="false"
                      title="当前为模拟识别结果（DEMO_OCR），接入真实 OCR 后替换" />
            <!-- 24 位国标编码解析（GB/T 34014） -->
            <div v-if="fields?.packCodeParsed" class="pack-parse">
              <span class="pp-title">国标编码解析</span>
              <el-tag size="small" effect="plain">{{ fields.packCodeParsed.productTypeName }}</el-tag>
              <el-tag size="small" effect="plain" type="info">
                厂商 {{ fields.packCodeParsed.manufacturerCode }}
              </el-tag>
              <el-tag size="small" effect="plain" type="info">
                {{ fields.packCodeParsed.batteryTypeName }}（{{ fields.packCodeParsed.batteryTypeCode }}）
              </el-tag>
              <el-tag size="small" effect="plain" type="info">
                规格 {{ fields.packCodeParsed.specCode }}
              </el-tag>
              <el-tag size="small" effect="plain" type="info">
                追溯 {{ fields.packCodeParsed.traceCode }}
              </el-tag>
              <el-tag size="small" effect="plain" type="info">
                生产日期 {{ fields.packCodeParsed.productionDate ?? '无法解析' }}
              </el-tag>
              <el-tag size="small" effect="plain" type="info">
                序列号 {{ fields.packCodeParsed.serialNo }}
              </el-tag>
            </div>
            <el-table :data="editFields" size="small" style="margin-top: 8px">
              <el-table-column label="字段" width="110">
                <template #default="{ row }">
                  {{ row.fieldName }}<span v-if="row.isRequired" style="color: red"> *</span>
                </template>
              </el-table-column>
              <el-table-column label="OCR 原值" width="150">
                <template #default="{ row }">
                  <span :class="{ low: row.confidence != null && row.confidence < 0.8 }">
                    {{ row.rawValue ?? '—' }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column label="置信度" width="70">
                <template #default="{ row }">{{ row.confidence?.toFixed(2) ?? '—' }}</template>
              </el-table-column>
              <el-table-column label="确认值">
                <template #default="{ row }">
                  <el-input v-model="row.editValue" size="small"
                            :disabled="!auth.canOperate || !reviewEditable" />
                </template>
              </el-table-column>
              <el-table-column label="修改原因" width="170">
                <template #default="{ row }">
                  <el-input v-if="row.editValue !== (row.confirmedValue ?? '')"
                            v-model="row.editReason" size="small" placeholder="必填" />
                </template>
              </el-table-column>
              <el-table-column label="校验" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="validType(row.validationStatus)">
                    {{ row.validationStatus }}
                  </el-tag>
                </template>
              </el-table-column>
            </el-table>
            <el-form label-width="90px" style="margin-top: 12px">
              <el-form-item label="外观备注">
                <el-input v-model="appearanceNote" :disabled="!reviewEditable" />
              </el-form-item>
              <el-form-item label="复核意见">
                <el-input v-model="reviewComment" :disabled="!reviewEditable" />
              </el-form-item>
            </el-form>
            <div v-if="auth.canOperate">
              <el-button :disabled="!reviewEditable" :loading="saving" @click="onSave">保存暂存</el-button>
              <el-button :disabled="!reviewEditable" @click="onReprocess">重新识别</el-button>
              <el-button type="primary" :disabled="!confirmable" :loading="confirming"
                         @click="onConfirm">确认复核并生成报告</el-button>
            </div>
            <!-- 字段修改留痕（field_change_log，需求 §10.8） -->
            <el-collapse v-if="changeLogs.length" style="margin-top: 12px">
              <el-collapse-item :title="`修改记录（${changeLogs.length}）`" name="changes">
                <el-table :data="changeLogs" size="small">
                  <el-table-column label="时间" width="150">
                    <template #default="{ row }">{{ fmt(row.createdAt) }}</template>
                  </el-table-column>
                  <el-table-column prop="fieldCode" label="字段" width="120" />
                  <el-table-column label="原值" width="140">
                    <template #default="{ row }">{{ row.oldValue ?? '—' }}</template>
                  </el-table-column>
                  <el-table-column label="新值" width="140">
                    <template #default="{ row }">{{ row.newValue ?? '—' }}</template>
                  </el-table-column>
                  <el-table-column prop="modifyReason" label="修改原因" />
                </el-table>
              </el-collapse-item>
            </el-collapse>
          </el-col>
        </el-row>
      </el-tab-pane>

      <!-- D. 报告 -->
      <el-tab-pane label="报告" name="report">
        <template v-if="task.report">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="报告号">{{ task.report.reportNo }}</el-descriptions-item>
            <el-descriptions-item label="版本">v{{ task.report.version }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <StatusTag :status="task.report.status" />
            </el-descriptions-item>
            <el-descriptions-item label="模板版本">{{ task.report.templateVersion }}</el-descriptions-item>
            <el-descriptions-item label="生成时间">{{ fmt(task.report.generatedAt) }}</el-descriptions-item>
            <el-descriptions-item label="签发时间">{{ fmt(task.report.issuedAt) }}</el-descriptions-item>
          </el-descriptions>
          <div style="margin: 12px 0">
            <el-button @click="previewPdf">预览 PDF</el-button>
            <el-button @click="downloadPdf">下载</el-button>
            <el-button v-if="auth.canOperate && task.status === 'READY_TO_ISSUE'"
                       @click="onRegenerate">重新生成草稿</el-button>
            <el-button v-if="auth.canIssue && task.report.status === 'DRAFT'"
                       type="primary" :loading="issuing" @click="onIssue">签发</el-button>
          </div>
          <iframe v-if="pdfUrl" :src="pdfUrl" class="pdf-frame" />
        </template>
        <el-empty v-else description="尚未生成报告（复核确认后自动生成草稿）" />
      </el-tab-pane>

      <!-- E. 日志 -->
      <el-tab-pane label="状态日志" name="logs">
        <el-timeline>
          <el-timeline-item v-for="(log, i) in task.statusLogs" :key="i"
                            :timestamp="fmt(log.createdAt)" placement="top">
            <b>{{ statusLabel(log.fromStatus) }} → {{ statusLabel(log.toStatus) }}</b>
            <span style="color: #909399; margin-left: 8px">
              {{ triggerLabel(log.trigger) }} · {{ actorLabel(log.actorType) }}
            </span>
            <div v-if="log.reason" style="color: #606266">{{ log.reason }}</div>
            <div style="color: #c0c4cc; font-size: 12px">{{ log.requestId }}</div>
          </el-timeline-item>
        </el-timeline>
      </el-tab-pane>
    </el-tabs>

    <el-image-viewer v-if="viewerUrl" :url-list="[viewerUrl]" @close="closeViewer" />

    <el-dialog v-model="retakeVisible" title="要求补拍" width="480px">
      <el-form label-width="90px">
        <el-form-item label="补拍方位">
          <el-checkbox-group v-model="retakeShots">
            <el-checkbox v-for="(label, code) in SHOT_LABELS" :key="code" :value="code">
              {{ label }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="原因">
          <el-checkbox-group v-model="retakeReasons">
            <el-checkbox v-for="r in RETAKE_REASONS" :key="r" :value="r">{{ r }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="retakeComment" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="retakeVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!retakeShots.length || !retakeReasons.length"
                   @click="onRetake">确认补拍</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  cancelTask, confirmReview, fetchImageUrl, fetchReportUrl, getChangeLogs, getFields,
  getOcrLatest, getTask, issueReport, listImages, regenerateReport, reprocessOcr,
  retakeTask, retryTask, saveReview,
} from '../../api'
import { useAuthStore } from '../../stores/auth'
import { actorLabel, statusLabel, triggerLabel } from '../../utils/labels'
import StatusTag from '../../components/StatusTag.vue'
import AuthedImage from '../../components/AuthedImage.vue'

const route = useRoute()
const auth = useAuthStore()
const taskId = route.params.taskId as string

const loading = ref(false)
const tab = ref('overview')
const task = ref<any>({})
const images = ref<any>({ current: [], history: [] })
const fields = ref<any>(null)
const editFields = ref<any[]>([])
const ocrRun = ref<any>(null)
const changeLogs = ref<any[]>([])
const appearanceNote = ref('')
const reviewComment = ref('')
const saving = ref(false)
const confirming = ref(false)
const issuing = ref(false)
const pdfUrl = ref('')
const viewerUrl = ref('')

const SHOT_LABELS: Record<string, string> = {
  TOP: '上面', BOTTOM: '下面', FRONT: '前面', REAR: '后面',
  LEFT: '左面', RIGHT: '右面', NAMEPLATE: '铭牌',
}
const shotLabel = (c: string) => SHOT_LABELS[c] ?? c
const fmt = (s?: string) => s?.replace('T', ' ').slice(0, 19) ?? '—'

const nameplateImage = computed(() =>
  images.value.current?.find((i: any) => i.shotCode === 'NAMEPLATE'))
const reviewEditable = computed(() =>
  ['WAITING_REVIEW', 'MANUAL_PROCESSING', 'READY_TO_ISSUE'].includes(task.value.status))
const confirmable = computed(() =>
  auth.canOperate && ['WAITING_REVIEW', 'MANUAL_PROCESSING'].includes(task.value.status))
const retakeable = computed(() =>
  ['WAITING_REVIEW', 'MANUAL_PROCESSING', 'READY_TO_ISSUE'].includes(task.value.status))

const retakeVisible = ref(false)
const retakeShots = ref<string[]>([])
const retakeReasons = ref<string[]>([])
const retakeComment = ref('')
const RETAKE_REASONS = ['模糊', '反光', '遮挡', '角度不对', '曝光异常', '其他']

function validType(s: string) {
  return ({ VALID: 'success', WARNING: 'warning', INVALID: 'danger', MISSING: 'info' } as any)[s] ?? 'info'
}

async function loadAll() {
  loading.value = true
  try {
    task.value = await getTask(taskId)
    images.value = await listImages(taskId)
    try {
      ocrRun.value = await getOcrLatest(taskId)
    } catch { ocrRun.value = null }
    fields.value = await getFields(taskId)
    appearanceNote.value = fields.value.appearanceNote ?? ''
    reviewComment.value = fields.value.reviewComment ?? ''
    editFields.value = fields.value.fields.map((f: any) => ({
      ...f, editValue: f.confirmedValue ?? f.rawValue ?? '', editReason: '',
    }))
    changeLogs.value = (await getChangeLogs(taskId)).items
  } finally {
    loading.value = false
  }
}

function buildPayload() {
  return {
    fields: editFields.value
      .filter((f) => f.editValue !== (f.confirmedValue ?? '') || f.confirmedValue != null)
      .map((f) => ({
        fieldCode: f.fieldCode,
        confirmedValue: f.editValue || null,
        modifyReason: f.editReason || null,
      })),
    appearanceNote: appearanceNote.value || null,
    reviewComment: reviewComment.value || null,
  }
}

async function onSave() {
  saving.value = true
  try {
    await saveReview(taskId, buildPayload())
    ElMessage.success('已暂存')
    await loadAll()
  } finally { saving.value = false }
}

async function onReprocess() {
  await reprocessOcr(taskId)
  ElMessage.success('已触发重新识别')
  setTimeout(loadAll, 1500)
}

async function onConfirm() {
  confirming.value = true
  try {
    const data = await confirmReview(taskId, buildPayload())
    ElMessage.success(data.reportId ? '复核完成，草稿报告已生成' : '复核完成（报告生成失败，可重试）')
    tab.value = 'report'
    await loadAll()
  } finally { confirming.value = false }
}

async function onRegenerate() {
  await regenerateReport(taskId)
  ElMessage.success('草稿已重新生成')
  await loadAll()
}

async function onIssue() {
  await ElMessageBox.confirm('签发后报告内容锁定，不可修改。确认签发？', '签发确认',
    { type: 'warning' })
  issuing.value = true
  try {
    await issueReport(task.value.report.reportId, '复核资料完整，同意签发')
    ElMessage.success('已签发')
    await loadAll()
  } finally { issuing.value = false }
}

async function onCancel() {
  const { value } = await ElMessageBox.prompt('请填写取消原因', '取消任务',
    { inputValidator: (v) => !!v || '原因必填', type: 'warning' })
  await cancelTask(taskId, value)
  ElMessage.success('任务已取消')
  await loadAll()
}

async function onRetake() {
  await retakeTask(taskId, {
    shotCodes: retakeShots.value,
    reasons: retakeReasons.value,
    comment: retakeComment.value || null,
  })
  retakeVisible.value = false
  retakeShots.value = []
  retakeReasons.value = []
  retakeComment.value = ''
  ElMessage.success('已下发补拍指令')
  await loadAll()
}

async function onRetry() {
  await retryTask(taskId)
  ElMessage.success('已重新入队')
  setTimeout(loadAll, 1500)
}

async function previewOriginal(imageId: string) {
  viewerUrl.value = await fetchImageUrl(imageId, 'original')
}
function closeViewer() {
  if (viewerUrl.value) URL.revokeObjectURL(viewerUrl.value)
  viewerUrl.value = ''
}
async function previewPdf() {
  pdfUrl.value = await fetchReportUrl(task.value.report.reportId)
}
async function downloadPdf() {
  const url = await fetchReportUrl(task.value.report.reportId)
  const a = document.createElement('a')
  a.href = url
  a.download = `${task.value.report.reportNo}_v${task.value.report.version}.pdf`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(async () => {
  await loadAll()
  if (task.value.report?.reportId) previewPdf()
})
</script>

<style scoped>
.photo-grid { display: flex; flex-wrap: wrap; gap: 12px; }
.photo-card { width: 200px; }
.photo-card.old { opacity: 0.7; }
.photo-meta { display: flex; justify-content: space-between; margin-top: 6px; }
.photo-sub { color: #909399; font-size: 12px; margin-top: 2px; }
.low { color: #e6a23c; font-weight: 600; }
.pack-parse { display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
  margin-top: 8px; padding: 8px 10px; background: #f8fafc; border-radius: 8px;
  border: 1px solid #ebeef5; }
.pp-title { font-size: 12px; color: #64748b; margin-right: 4px; }
.pdf-frame { width: 100%; height: 70vh; border: 1px solid #dcdfe6; }
</style>
