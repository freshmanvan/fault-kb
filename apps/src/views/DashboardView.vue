<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  Bell, Check, CircleCheck, DataAnalysis, DataLine, Refresh, TrendCharts, WarningFilled,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { alertsApi, getFaultAnalytics } from '@/api'
import { getApiErrorMessage, toNumber } from '@/api/client'
import type { AlertItem, AnalyticsItem, FaultAnalytics } from '@/api/types'
import { formatDate, formatNumber, percent, statusType, textValue, translateStatus } from '@/utils/format'

const analytics = ref<FaultAnalytics | null>(null)
const alerts = ref<AlertItem[]>([])
const loading = ref(false)
const analyticsError = ref('')
const alertsError = ref('')

async function loadDashboard() {
  loading.value = true
  analyticsError.value = ''
  alertsError.value = ''
  const [analyticsResult, alertsResult] = await Promise.allSettled([getFaultAnalytics(), alertsApi.list()])
  if (analyticsResult.status === 'fulfilled') analytics.value = analyticsResult.value
  else analyticsError.value = getApiErrorMessage(analyticsResult.reason)
  if (alertsResult.status === 'fulfilled') alerts.value = alertsResult.value
  else alertsError.value = getApiErrorMessage(alertsResult.reason)
  loading.value = false
}

function rowName(row: AnalyticsItem) {
  return textValue(row.name ?? row.label ?? row.fault_name ?? row.fault_type ?? row.device_code ?? row.device_model ?? row.process_name ?? row.month, '未分类')
}
function rowCount(row: AnalyticsItem) {
  return toNumber(row.count ?? row.total_events ?? row.total ?? row.value)
}
function chartRows(rows?: AnalyticsItem[]) {
  const source = Array.isArray(rows) ? rows : []
  const max = Math.max(...source.map(rowCount), 0)
  return source.map((row) => ({ ...row, displayName: rowName(row), displayCount: rowCount(row), width: max > 0 ? `${Math.max(0, rowCount(row) / max * 100)}%` : '0%' }))
}
const faultTypeRows = computed(() => chartRows(analytics.value?.by_fault_type))
const deviceRows = computed(() => chartRows(analytics.value?.by_device))
const processRows = computed(() => chartRows(analytics.value?.by_process))
const monthly = computed(() => Array.isArray(analytics.value?.monthly) ? analytics.value.monthly : [])
const topFaults = computed(() => Array.isArray(analytics.value?.top_faults) ? analytics.value.top_faults : [])
const pendingAlerts = computed(() => alerts.value.filter((item) => !['CLOSED', 'ACKNOWLEDGED'].includes(item.status?.toUpperCase() || '')).length)

async function handleAlert(alert: AlertItem, action: 'ACKNOWLEDGE' | 'CLOSE') {
  try {
    const isClose = action === 'CLOSE'
    const { value } = await ElMessageBox.prompt(isClose ? '记录关闭说明，确认该告警已完成处置。' : '确认已知悉该告警，可补充现场说明。', isClose ? '关闭告警' : '确认告警', {
      confirmButtonText: isClose ? '确认关闭' : '确认知悉', cancelButtonText: '取消', inputType: 'textarea', inputPlaceholder: '处理说明（选填）',
    })
    await alertsApi.action(alert.id, action, value || '')
    ElMessage.success(isClose ? '告警已关闭' : '告警已确认')
    alerts.value = await alertsApi.list()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(getApiErrorMessage(error))
  }
}

onMounted(loadDashboard)
</script>

<template>
  <div class="page dashboard-page">
    <div class="page-header"><div><span class="eyebrow">OPERATIONS INTELLIGENCE</span><h1>故障运营看板</h1><p>从故障事件与现场反馈观察知识应用效果，所有统计均来自后端分析接口。</p></div><div class="header-actions"><el-button :icon="Refresh" :loading="loading" @click="loadDashboard">刷新数据</el-button></div></div>

    <div v-if="analyticsError" class="error-state dashboard-error"><p>统计数据加载失败：{{ analyticsError }}</p><el-button size="small" :icon="Refresh" @click="loadDashboard">重试</el-button></div>
    <div v-if="loading && !analytics" v-loading="true" class="dashboard-loading" />

    <template v-if="analytics">
      <section class="metric-grid">
        <article class="metric-card"><div class="metric-icon teal"><el-icon><DataAnalysis /></el-icon></div><div><span>故障事件总数</span><strong>{{ formatNumber(analytics.total_events) }}</strong><small>累计记录的诊断故障事件</small></div><i class="metric-line" /></article>
        <article class="metric-card"><div class="metric-icon green"><el-icon><CircleCheck /></el-icon></div><div><span>已解决事件</span><strong>{{ formatNumber(analytics.resolved_events) }}</strong><small>现场反馈为已解决的事件</small></div><i class="metric-line" /></article>
        <article class="metric-card"><div class="metric-icon blue"><el-icon><TrendCharts /></el-icon></div><div><span>整体解决率</span><strong>{{ percent(analytics.resolution_rate) }}</strong><small>已解决事件 / 已反馈故障事件</small></div><i class="metric-line" /></article>
        <article class="metric-card"><div class="metric-icon amber"><el-icon><Bell /></el-icon></div><div><span>待关注告警</span><strong>{{ formatNumber(pendingAlerts) }}</strong><small>未确认且未关闭的当前告警</small></div><i class="metric-line" /></article>
      </section>

      <section class="chart-grid">
        <div class="panel chart-panel"><div class="panel-header"><div><h2>故障类型分布</h2><p>按事件数量排序</p></div><el-icon><DataLine /></el-icon></div><div class="panel-body"><div v-if="faultTypeRows.length" class="bar-chart"><div v-for="(row, index) in faultTypeRows" :key="`${row.displayName}-${index}`" class="bar-row"><div class="bar-label"><span>{{ row.displayName }}</span><strong>{{ formatNumber(row.displayCount) }}</strong></div><div class="bar-track"><i :style="{ width: row.width }" /></div></div></div><el-empty v-else description="暂无故障类型统计" :image-size="65" /></div></div>
        <div class="panel chart-panel"><div class="panel-header"><div><h2>设备分布</h2><p>故障事件关联设备 / 型号</p></div><el-icon><DataLine /></el-icon></div><div class="panel-body"><div v-if="deviceRows.length" class="bar-chart"><div v-for="(row, index) in deviceRows" :key="`${row.displayName}-${index}`" class="bar-row"><div class="bar-label"><span>{{ row.displayName }}</span><strong>{{ formatNumber(row.displayCount) }}</strong></div><div class="bar-track blue"><i :style="{ width: row.width }" /></div></div></div><el-empty v-else description="暂无设备统计" :image-size="65" /></div></div>
        <div class="panel chart-panel"><div class="panel-header"><div><h2>工序分布</h2><p>故障事件关联生产工序</p></div><el-icon><DataLine /></el-icon></div><div class="panel-body"><div v-if="processRows.length" class="bar-chart"><div v-for="(row, index) in processRows" :key="`${row.displayName}-${index}`" class="bar-row"><div class="bar-label"><span>{{ row.displayName }}</span><strong>{{ formatNumber(row.displayCount) }}</strong></div><div class="bar-track amber"><i :style="{ width: row.width }" /></div></div></div><el-empty v-else description="暂无工序统计" :image-size="65" /></div></div>
      </section>

      <section class="analytics-grid">
        <div class="panel"><div class="panel-header"><div><h2>月度故障趋势</h2><p>按月统计事件与解决情况</p></div></div><el-table v-if="monthly.length" :data="monthly" max-height="360"><el-table-column label="月份" min-width="100"><template #default="{ row }">{{ rowName(row) }}</template></el-table-column><el-table-column label="事件数" align="right"><template #default="{ row }">{{ formatNumber(rowCount(row)) }}</template></el-table-column><el-table-column label="已解决" align="right"><template #default="{ row }">{{ formatNumber(row.resolved_events ?? row.resolved) }}</template></el-table-column><el-table-column label="解决率" align="right"><template #default="{ row }">{{ row.resolution_rate !== undefined ? percent(row.resolution_rate) : '—' }}</template></el-table-column></el-table><el-empty v-else description="暂无月度统计" /></div>
        <div class="panel"><div class="panel-header"><div><h2>Top 故障</h2><p>高频故障及事件数量</p></div></div><el-table v-if="topFaults.length" :data="topFaults" max-height="360"><el-table-column label="排名" type="index" width="58" align="center" /><el-table-column label="故障" min-width="170"><template #default="{ row }"><strong class="top-fault-name">{{ rowName(row) }}</strong><div v-if="row.fault_type" class="cell-sub">{{ row.fault_type }}</div></template></el-table-column><el-table-column label="事件数" width="90" align="right"><template #default="{ row }"><strong>{{ formatNumber(rowCount(row)) }}</strong></template></el-table-column></el-table><el-empty v-else description="暂无高频故障统计" /></div>
      </section>
    </template>

    <section class="panel alerts-panel">
      <div class="panel-header"><div class="panel-title"><el-icon><Bell /></el-icon><div><h2>运行告警</h2><p>确认知悉或在完成处置后关闭</p></div></div><el-tag size="small" type="warning" effect="plain">{{ pendingAlerts }} 条待关注</el-tag></div>
      <div v-if="alertsError" class="state-block"><div class="error-state"><p>告警加载失败：{{ alertsError }}</p><el-button size="small" @click="loadDashboard">重试</el-button></div></div>
      <div v-else-if="alerts.length" class="alert-list"><article v-for="alert in alerts" :key="alert.id" class="alert-item"><span class="alert-level" :class="(alert.severity || alert.level || '').toLowerCase()"><el-icon><WarningFilled /></el-icon></span><div class="alert-content"><div><strong>{{ alert.title || `告警 #${alert.id}` }}</strong><el-tag size="small" :type="statusType(alert.status)">{{ translateStatus(alert.status) }}</el-tag><el-tag v-if="alert.severity || alert.level" size="small" effect="plain">{{ alert.severity || alert.level }}</el-tag></div><p>{{ alert.message || alert.description || '后端未提供告警详情' }}</p><small><span v-if="alert.device_code">设备 {{ alert.device_code }} · </span>{{ formatDate(alert.created_at) }}<span v-if="alert.fault_event_id"> · 事件 #{{ alert.fault_event_id }}</span></small></div><div class="alert-actions"><el-button v-if="!['ACKNOWLEDGED', 'CLOSED'].includes(alert.status?.toUpperCase() || '')" size="small" :icon="Check" @click="handleAlert(alert, 'ACKNOWLEDGE')">确认</el-button><el-button v-if="alert.status?.toUpperCase() !== 'CLOSED'" size="small" type="danger" plain @click="handleAlert(alert, 'CLOSE')">关闭</el-button></div></article></div>
      <el-empty v-else description="当前没有告警记录" />
    </section>
  </div>
</template>

<style scoped>
.dashboard-error { margin-bottom: 14px; }
.dashboard-loading { min-height: 300px; }
.metric-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 13px; margin-bottom: 14px; }
.metric-card { position: relative; min-width: 0; display: flex; align-items: flex-start; gap: 13px; padding: 17px; overflow: hidden; border: 1px solid #dce5ea; border-radius: 9px; background: #fff; box-shadow: 0 3px 12px rgba(16,42,67,.03); }
.metric-icon { flex: 0 0 38px; width: 38px; height: 38px; display: grid; place-items: center; border-radius: 9px; font-size: 19px; }
.metric-icon.teal { color: #087f8c; background: #e5f5f5; }
.metric-icon.green { color: #188463; background: #e8f7f0; }
.metric-icon.blue { color: #3c6fb6; background: #edf3fb; }
.metric-icon.amber { color: #b26718; background: #fff4e5; }
.metric-card > div:nth-child(2) { min-width: 0; display: flex; flex-direction: column; }
.metric-card span { color: #627d98; font-size: 11px; }
.metric-card strong { margin-top: 4px; color: #102a43; font-size: 27px; line-height: 1.25; letter-spacing: -.5px; }
.metric-card small { overflow: hidden; margin-top: 4px; color: #9fb3c8; font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }
.metric-line { position: absolute; inset: auto 0 0; height: 2px; background: linear-gradient(90deg, #179ba5, transparent 75%); opacity: .65; }
.chart-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-bottom: 14px; }
.chart-panel .panel-header .el-icon { color: #9fb3c8; }
.bar-chart { display: flex; flex-direction: column; gap: 14px; min-height: 150px; }
.bar-row { min-width: 0; }
.bar-label { display: flex; justify-content: space-between; gap: 10px; margin-bottom: 6px; font-size: 11px; }
.bar-label span { overflow: hidden; color: #486581; text-overflow: ellipsis; white-space: nowrap; }
.bar-label strong { color: #334e68; font: 700 11px Consolas, monospace; }
.bar-track { height: 7px; overflow: hidden; border-radius: 2px; background: #edf2f4; }
.bar-track i { display: block; height: 100%; min-width: 0; border-radius: 2px; background: linear-gradient(90deg, #087f8c, #48b9be); transition: width .4s ease; }
.bar-track.blue i { background: linear-gradient(90deg, #3e6eac, #75a3d4); }
.bar-track.amber i { background: linear-gradient(90deg, #ba771f, #dfae5f); }
.analytics-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 14px; }
.cell-sub { margin-top: 4px; color: #9fb3c8; font-size: 10px; }
.top-fault-name { color: #334e68; font-size: 12px; }
.alerts-panel .panel-title > .el-icon { font-size: 17px; }
.alert-list { padding: 3px 17px; }
.alert-item { display: flex; align-items: center; gap: 12px; padding: 14px 0; border-bottom: 1px solid #e8eef1; }
.alert-item:last-child { border-bottom: 0; }
.alert-level { flex: 0 0 32px; width: 32px; height: 32px; display: grid; place-items: center; border-radius: 7px; color: #b25e09; background: #fff3e2; }
.alert-level.high, .alert-level.critical { color: #c0362c; background: #fff0ee; }
.alert-level.low { color: #087f8c; background: #eaf6f6; }
.alert-content { flex: 1; min-width: 0; }
.alert-content > div { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; }
.alert-content strong { color: #334e68; font-size: 12px; }
.alert-content p { margin: 6px 0; color: #627d98; font-size: 12px; line-height: 1.55; }
.alert-content small { color: #9fb3c8; font-size: 10px; }
.alert-actions { display: flex; flex-shrink: 0; }
@media (max-width: 1200px) { .metric-grid { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 900px) { .chart-grid { grid-template-columns: 1fr; } .bar-chart { min-height: 0; } }
@media (max-width: 700px) { .analytics-grid { grid-template-columns: 1fr; } .alert-item { align-items: flex-start; flex-wrap: wrap; } .alert-actions { width: 100%; justify-content: flex-end; } }
@media (max-width: 480px) { .metric-grid { grid-template-columns: 1fr; } }
</style>
