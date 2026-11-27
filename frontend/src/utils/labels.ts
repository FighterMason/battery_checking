/** 全局中文标签映射：状态码 / 触发器 / 操作者（与后端编码表一一对应，需求 §2.3/§15） */

// 任务 11 态 + 报告状态 + 照片接收状态
export const STATUS_LABELS: Record<string, string> = {
  CAPTURING: '采集中',
  UPLOADING: '上传中',
  NEED_RETAKE: '待补拍',
  IMAGES_ACCEPTED: '照片已验收',
  PROCESSING: '识别中',
  WAITING_REVIEW: '待复核',
  MANUAL_PROCESSING: '待人工处理',
  READY_TO_ISSUE: '待签发',
  REPORT_ISSUED: '已签发',
  FAILED: '失败',
  CANCELLED: '已取消',
  DRAFT: '草稿',
  ISSUED: '已签发',
  VOID: '已作废',
  UPLOADED: '已上传',
  ACCEPTED: '已验收',
  REJECTED: '已退回',
  SUPERSEDED: '已被替换',
}

// 状态机 trigger（state_machine.transition 的全部 trigger 值）
export const TRIGGER_LABELS: Record<string, string> = {
  'task.created': '任务创建',
  'task.cancel': '人工取消',
  'task.retry': '失败重试',
  'image.uploaded': '照片上传',
  'complete-upload.accepted': '完成上传·核验通过',
  'complete-upload.check-failed': '完成上传·核验未通过',
  'complete-upload.retake-limit': '完成上传·超过补拍上限',
  'ocr.start': 'OCR 开始',
  'ocr.completed': 'OCR 识别完成',
  'ocr.failed': 'OCR 服务失败',
  'ocr.no-result': 'OCR 无有效结果',
  'ocr.no-nameplate': '缺少铭牌照片',
  'ocr.reprocess': '人工触发重新识别',
  'review.confirmed': '复核确认',
  'review.retake': '人工退回补拍',
  'report.issued': '报告签发',
  'report.rejected': '报告退回',
}

export const ACTOR_LABELS: Record<string, string> = {
  SYSTEM: '系统',
  USER: '用户',
  ROBOT: '机器人',
}

export const statusLabel = (s?: string | null) => (s ? STATUS_LABELS[s] ?? s : '创建')
export const triggerLabel = (t?: string | null) => (t ? TRIGGER_LABELS[t] ?? t : '—')
export const actorLabel = (a?: string | null) => (a ? ACTOR_LABELS[a] ?? a : '—')
