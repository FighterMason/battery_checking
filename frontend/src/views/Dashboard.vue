<template>
  <div class="dash">
    <!-- 问候横幅 -->
    <div class="banner">
      <div class="banner-text">
        <div class="hello">{{ greeting }}，{{ auth.user?.displayName || '同事' }}</div>
        <div class="subline">{{ today }} · 今天有 {{ summary.todayTasks ?? 0 }} 个入库任务，
          {{ pendingTotal }} 项等待人工处理</div>
      </div>
      <svg class="banner-art" viewBox="0 0 220 120" fill="none">
        <rect x="30" y="28" width="140" height="64" rx="12" stroke="rgba(255,255,255,.55)" stroke-width="2.5"/>
        <rect x="170" y="46" width="12" height="28" rx="4" fill="rgba(255,255,255,.55)"/>
        <rect x="44" y="42" width="22" height="36" rx="5" fill="rgba(255,255,255,.30)"/>
        <rect x="72" y="42" width="22" height="36" rx="5" fill="rgba(255,255,255,.30)"/>
        <rect x="100" y="42" width="22" height="36" rx="5" fill="rgba(255,255,255,.30)"/>
        <path d="M136 46 L128 62 h10 L132 78 L146 58 h-10 L142 46 Z" fill="#7dd3fc"/>
      </svg>
    </div>

    <!-- 统计卡片 -->
    <div class="stat-row">
      <div v-for="card in cards" :key="card.label" class="stat-card"
           :style="{ '--accent': card.color }" @click="goList(card.filter)">
        <div class="chip" :style="{ background: card.gradient }">
          <el-icon :size="22" color="#fff"><component :is="card.icon" /></el-icon>
        </div>
        <div class="meta">
          <div class="num">{{ card.value }}</div>
          <div class="label">{{ card.label }}</div>
        </div>
        <el-icon class="arrow"><ArrowRight /></el-icon>
      </div>
    </div>

    <el-row :gutter="16" style="margin-top: 16px">
      <el-col :span="16">
        <!-- 状态分布：横向条形列表（每行直接标注，颜色仅作状态语义强化） -->
        <el-card shadow="never" class="panel">
          <template #header>
            <span class="panel-title">任务状态分布</span>
            <span class="panel-extra">共 {{ totalTasks }} 个任务</span>
          </template>
          <div v-if="distRows.length" class="dist">
            <div v-for="row in distRows" :key="row.label" class="dist-row"
                 :title="`${row.label}：${row.value} 个任务`">
              <span class="dist-label">{{ row.label }}</span>
              <div class="dist-track">
                <div class="dist-bar"
                     :style="{ width: barWidth(row.value), background: row.gradient }" />
              </div>
              <span class="dist-value">{{ row.value }}</span>
              <span class="dist-pct">{{ pct(row.value) }}</span>
            </div>
          </div>
          <el-empty v-else description="暂无任务数据" :image-size="70" />
        </el-card>

        <el-card shadow="never" class="panel" style="margin-top: 16px">
          <template #header>
            <span class="panel-title">最近任务</span>
            <router-link class="panel-extra link" to="/tasks">查看全部</router-link>
          </template>
          <el-table :data="summary.recentTasks" size="small"
                    @row-click="(r: any) => $router.push(`/tasks/${r.taskId}`)">
            <el-table-column prop="taskId" label="任务号" width="200" />
            <el-table-column prop="confirmedPackCode" label="电池包编码">
              <template #default="{ row }">
                <span v-if="row.confirmedPackCode" class="mono">{{ row.confirmedPackCode }}</span>
                <span v-else>—</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }"><StatusTag :status="row.status" /></template>
            </el-table-column>
            <el-table-column label="照片" width="80">
              <template #default="{ row }">
                {{ row.photoProgress.accepted }}/{{ row.photoProgress.required }}
              </template>
            </el-table-column>
            <el-table-column prop="createdAt" label="创建时间" width="180">
              <template #default="{ row }">{{ fmt(row.createdAt) }}</template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>

      <el-col :span="8">
        <el-card shadow="never" class="panel">
          <template #header><span class="panel-title">机器人状态</span></template>
          <div v-for="r in summary.robots" :key="r.robotCode" class="robot">
            <div class="robot-avatar" :class="{ on: r.online }">
              <el-icon :size="20"><Cpu /></el-icon>
              <span class="pulse" :class="{ on: r.online }" />
            </div>
            <div>
              <div class="robot-name">{{ r.robotCode }}
                <span class="robot-sub">{{ r.name || '' }} · {{ r.stationCode }}</span>
              </div>
              <div class="hb">{{ r.online ? '在线' : '离线' }} · 最后心跳：
                {{ r.lastHeartbeatAt ? fmt(r.lastHeartbeatAt) : '从未上报' }}</div>
            </div>
          </div>
          <el-empty v-if="!summary.robots?.length" description="暂无机器人" :image-size="60" />
        </el-card>

        <el-card shadow="never" class="panel" style="margin-top: 16px">
          <template #header><span class="panel-title">快捷入口</span></template>
          <div class="quick">
            <div v-for="q in quickLinks" :key="q.label" class="quick-tile"
                 @click="$router.push(q.to)">
              <el-icon :size="20" :color="q.color"><component :is="q.icon" /></el-icon>
              <span>{{ q.label }}</span>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import {
  Document, RefreshLeft, View, WarningFilled, CircleCheck, ArrowRight,
  Cpu, Tickets, MessageBox, DataAnalysis, Monitor,
} from '@element-plus/icons-vue'
import { getDashboard } from '../api'
import { useAuthStore } from '../stores/auth'
import StatusTag from '../components/StatusTag.vue'

const summary = ref<any>({})
const router = useRouter()
const auth = useAuthStore()

const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 6) return '夜深了'
  if (h < 12) return '早上好'
  if (h < 18) return '下午好'
  return '晚上好'
})
const today = new Date().toLocaleDateString('zh-CN',
  { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })

const cards = computed(() => [
  { label: '今日任务', value: summary.value.todayTasks ?? 0, filter: {},
    icon: Document, color: '#409eff', gradient: 'linear-gradient(135deg,#60a5fa,#2563eb)' },
  { label: '待补拍', value: summary.value.needRetake ?? 0, filter: { status: 'NEED_RETAKE' },
    icon: RefreshLeft, color: '#e6a23c', gradient: 'linear-gradient(135deg,#fbbf24,#d97706)' },
  { label: '待复核', value: summary.value.waitingReview ?? 0, filter: { status: 'WAITING_REVIEW' },
    icon: View, color: '#8b5cf6', gradient: 'linear-gradient(135deg,#a78bfa,#7c3aed)' },
  { label: '异常处理中', value: summary.value.openExceptions ?? 0, filter: {},
    icon: WarningFilled, color: '#f56c6c', gradient: 'linear-gradient(135deg,#f87171,#dc2626)' },
  { label: '今日已签发', value: summary.value.issuedToday ?? 0, filter: { status: 'REPORT_ISSUED' },
    icon: CircleCheck, color: '#67c23a', gradient: 'linear-gradient(135deg,#4ade80,#16a34a)' },
])
const pendingTotal = computed(() =>
  (summary.value.needRetake ?? 0) + (summary.value.waitingReview ?? 0)
  + (summary.value.openExceptions ?? 0))

// 11 态按处理语义归组；颜色=状态语义（行内文字直接标注，不依赖颜色辨识）
const DIST_GROUPS: Array<{ label: string; statuses: string[]; gradient: string }> = [
  { label: '进行中', statuses: ['CAPTURING', 'UPLOADING', 'IMAGES_ACCEPTED', 'PROCESSING'],
    gradient: 'linear-gradient(90deg,#60a5fa,#3b82f6)' },
  { label: '待补拍', statuses: ['NEED_RETAKE'], gradient: 'linear-gradient(90deg,#fbbf24,#f59e0b)' },
  { label: '待复核', statuses: ['WAITING_REVIEW', 'MANUAL_PROCESSING'],
    gradient: 'linear-gradient(90deg,#fbbf24,#f59e0b)' },
  { label: '待签发', statuses: ['READY_TO_ISSUE'], gradient: 'linear-gradient(90deg,#fbbf24,#f59e0b)' },
  { label: '已签发', statuses: ['REPORT_ISSUED'], gradient: 'linear-gradient(90deg,#4ade80,#22c55e)' },
  { label: '失败', statuses: ['FAILED'], gradient: 'linear-gradient(90deg,#f87171,#ef4444)' },
  { label: '已取消', statuses: ['CANCELLED'], gradient: 'linear-gradient(90deg,#cbd5e1,#94a3b8)' },
]

const distRows = computed(() => {
  const dist = summary.value.statusDistribution || {}
  return DIST_GROUPS
    .map((g) => ({ ...g, value: g.statuses.reduce((s, k) => s + (dist[k] || 0), 0) }))
    .filter((r) => r.value > 0)
})
const totalTasks = computed(() =>
  distRows.value.reduce((s, r) => s + r.value, 0))
const maxDist = computed(() => Math.max(1, ...distRows.value.map((r) => r.value)))
const barWidth = (v: number) => `${Math.max(2, (v / maxDist.value) * 100)}%`
const pct = (v: number) =>
  totalTasks.value ? `${Math.round((v / totalTasks.value) * 100)}%` : ''

const quickLinks = computed(() => [
  { label: '复核队列', to: '/review', icon: Tickets, color: '#7c3aed' },
  { label: '异常中心', to: '/exceptions', icon: WarningFilled, color: '#dc2626' },
  { label: '报告中心', to: '/reports', icon: DataAnalysis, color: '#2563eb' },
  ...(auth.isAdmin
    ? [{ label: '机器人模拟器', to: '/dev/robot-simulator', icon: Monitor, color: '#0891b2' }]
    : []),
])

function goList(filter: any) {
  router.push({ path: '/tasks', query: filter })
}
function fmt(s: string) { return s?.replace('T', ' ').slice(0, 19) ?? '' }

onMounted(async () => { summary.value = await getDashboard() })
</script>

<style scoped>
.dash { max-width: 1400px; }

/* ---------- 问候横幅 ---------- */
.banner {
  position: relative; display: flex; align-items: center; justify-content: space-between;
  padding: 26px 32px; border-radius: 16px; overflow: hidden;
  background: linear-gradient(120deg, #0f2b5b 0%, #1d4ed8 55%, #0ea5e9 100%);
  box-shadow: 0 12px 32px rgba(29, 78, 216, 0.25);
}
.banner::after {
  content: ''; position: absolute; inset: 0;
  background: radial-gradient(circle at 85% 20%, rgba(255,255,255,.18), transparent 45%);
  pointer-events: none;
}
.hello { color: #fff; font-size: 22px; font-weight: 600; letter-spacing: .5px; }
.subline { color: rgba(224, 236, 255, .85); font-size: 13px; margin-top: 8px; }
.banner-art { width: 200px; flex: none; opacity: .9; }

/* ---------- 统计卡片 ---------- */
.stat-row { display: grid; grid-template-columns: repeat(5, 1fr); gap: 16px; margin-top: 16px; }
.stat-card {
  --accent: #409eff;
  position: relative; display: flex; align-items: center; gap: 14px;
  padding: 20px; background: #fff; border-radius: 14px;
  border: 1px solid #edf0f5; cursor: pointer; overflow: hidden;
  transition: transform .18s ease, box-shadow .18s ease;
}
.stat-card::before {
  content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 4px;
  background: var(--accent); opacity: 0; transition: opacity .18s;
}
.stat-card:hover { transform: translateY(-3px);
  box-shadow: 0 12px 28px rgba(15, 23, 42, .10); }
.stat-card:hover::before { opacity: 1; }
.chip { width: 48px; height: 48px; border-radius: 13px; display: flex;
  align-items: center; justify-content: center; flex: none;
  box-shadow: 0 6px 14px rgba(15, 23, 42, .18); }
.meta .num { font-size: 27px; font-weight: 700; color: #0f172a; line-height: 1.1; }
.meta .label { color: #64748b; font-size: 13px; margin-top: 3px; }
.arrow { margin-left: auto; color: #cbd5e1; transition: transform .18s, color .18s; }
.stat-card:hover .arrow { transform: translateX(3px); color: var(--accent); }

/* ---------- 面板 ---------- */
.panel { border-radius: 14px; border: 1px solid #edf0f5; }
.panel :deep(.el-card__header) { padding: 14px 20px; }
.panel-title { font-weight: 600; color: #0f172a; padding-left: 10px;
  border-left: 4px solid #2563eb; line-height: 1; }
.panel-extra { float: right; color: #94a3b8; font-size: 12px; }
.panel-extra.link { color: #2563eb; text-decoration: none; }
.mono { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px;
  background: #f1f5f9; padding: 2px 8px; border-radius: 6px; }

/* ---------- 状态分布 ---------- */
.dist-row { display: flex; align-items: center; gap: 12px; padding: 8px 6px;
  border-radius: 8px; transition: background .15s; }
.dist-row:hover { background: #f8fafc; }
.dist-label { width: 56px; text-align: right; color: #475569; font-size: 13px; flex: none; }
.dist-track { flex: 1; background: #f1f5f9; border-radius: 6px; height: 16px; }
.dist-bar { height: 16px; border-radius: 0 6px 6px 0;
  transition: width .5s cubic-bezier(.22,.61,.36,1);
  box-shadow: 0 2px 6px rgba(15, 23, 42, .12); }
.dist-value { width: 32px; color: #0f172a; font-weight: 600; font-size: 13px; flex: none; }
.dist-pct { width: 38px; color: #94a3b8; font-size: 12px; flex: none; }

/* ---------- 机器人 ---------- */
.robot { display: flex; gap: 12px; align-items: center; padding: 12px 0;
  border-bottom: 1px dashed #ebeef5; }
.robot:last-child { border-bottom: none; }
.robot-avatar { position: relative; width: 42px; height: 42px; border-radius: 12px;
  background: #f1f5f9; color: #94a3b8; display: flex; align-items: center;
  justify-content: center; flex: none; }
.robot-avatar.on { background: linear-gradient(135deg,#dbeafe,#bfdbfe); color: #2563eb; }
.pulse { position: absolute; right: -2px; bottom: -2px; width: 11px; height: 11px;
  border-radius: 50%; background: #cbd5e1; border: 2px solid #fff; }
.pulse.on { background: #22c55e; box-shadow: 0 0 0 3px rgba(34, 197, 94, .2); }
.robot-name { font-weight: 600; color: #0f172a; }
.robot-sub { font-weight: 400; color: #64748b; font-size: 12px; margin-left: 6px; }
.hb { color: #94a3b8; font-size: 12px; margin-top: 3px; }

/* ---------- 快捷入口 ---------- */
.quick { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.quick-tile {
  display: flex; flex-direction: column; align-items: center; gap: 8px;
  padding: 16px 8px; border-radius: 12px; border: 1px solid #edf0f5;
  background: #fbfcfe; cursor: pointer; font-size: 13px; color: #334155;
  transition: all .18s ease;
}
.quick-tile:hover { border-color: #bfdbfe; background: #eff6ff;
  transform: translateY(-2px); box-shadow: 0 8px 18px rgba(37, 99, 235, .10); }
</style>
