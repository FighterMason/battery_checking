<template>
  <el-tag :type="tagType" size="small">{{ label }}</el-tag>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { STATUS_LABELS } from '../utils/labels'

// 全局统一状态色 + 文字（需求 §7.2-4：不仅靠颜色区分）；文案统一来自 utils/labels
const props = defineProps<{ status: string }>()

const TYPES: Record<string, string> = {
  CAPTURING: 'info',
  UPLOADING: 'info',
  NEED_RETAKE: 'warning',
  IMAGES_ACCEPTED: 'success',
  PROCESSING: 'info',
  WAITING_REVIEW: 'warning',
  MANUAL_PROCESSING: 'danger',
  READY_TO_ISSUE: 'warning',
  REPORT_ISSUED: 'success',
  FAILED: 'danger',
  CANCELLED: 'info',
  DRAFT: 'info',
  ISSUED: 'success',
  VOID: 'danger',
  UPLOADED: 'info',
  ACCEPTED: 'success',
  REJECTED: 'danger',
  SUPERSEDED: 'info',
}

const label = computed(() => STATUS_LABELS[props.status] ?? props.status)
const tagType = computed(() => (TYPES[props.status] ?? 'info') as any)
</script>
