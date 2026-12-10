<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight, ChatDotSquare, Check, CircleCheck, Close, Document, Refresh, Stamp, User,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { casesApi, diagnosisApi, knowledgeTasksApi, reviewApi } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type { DiagnosisSession, FaultCase, KnowledgeTask, ReviewTask } from '@/api/types'
import { formatDate, statusType, textValue, translateStatus } from '@/utils/format'
import CaseSteps from '@/components/CaseSteps.vue'

const router = useRouter()
const activeTab = ref<'FEEDBACK' | 'KNOWLEDGE'>('FEEDBACK')
const tasks = ref<ReviewTask[]>([])
const loading = ref(false)
const error = ref('')
const statusFilter = ref('PENDING')
const filteredTasks = computed(() => statusFilter.value ? tasks.value.filter((item) => {
  const status = (item.status || 'PENDING').toUpperCase()
  return statusFilter.value === 'PENDING' ? ['PENDING', 'PENDING_REVIEW'].includes(status) : status === statusFilter.value
}) : tasks.value)

async function loadTasks() {
  loading.value = true
  error.value = ''
  try { tasks.value = await reviewApi.list() } catch (err) { error.value = getApiErrorMessage(err); tasks.value = [] } finally { loading.value = false }
}

const detailVisible = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const current = ref<ReviewTask | null>(null)
const loadedSession = ref<DiagnosisSession | null>(null)
const loadedCase = ref<FaultCase | null>(null)
const sessionData = computed(() => current.value?.session || loadedSession.value)
const candidateCase = computed(() => current.value?.candidate_case || loadedCase.value)
const feedbackData = computed<Record<string, unknown> | null>(() => {
  if (!current.value) return null
  if (current.value.feedback) return current.value.feedback
  return current.value.actual_steps || current.value.actual_cause ? current.value : null
})

async function openDetail(task: ReviewTask) {
  current.value = task
  loadedSession.value = null
  loadedCase.value = null
  detailError.value = ''
  detailVisible.value = true
  detailLoading.value = true
  const requests: Array<Promise<void>> = []
  if (!task.session && task.session_id) {
    requests.push(diagnosisApi.get(task.session_id).then((data) => { loadedSession.value = data }).catch((err) => { detailError.value += `原会话：${getApiErrorMessage(err)} ` }))
  }
  if (!task.candidate_case && task.candidate_case_id) {
    requests.push(casesApi.get(task.candidate_case_id).then((data) => { loadedCase.value = data }).catch((err) => { detailError.value += `候选案例：${getApiErrorMessage(err)}` }))
  }
  await Promise.all(requests)
  detailLoading.value = false
}

function feedbackValue(task: ReviewTask, key: string) {
  const data = task.feedback || task
  return textValue(data[key], '—')
}
function displayValue(key: string, value: unknown) {
  if (value === null || value === undefined || value === '') return '—'
  if (key === 'status') return translateStatus(String(value))
  if (key === 'high_risk_executed') return value ? '是' : '否'
  if (key === 'created_at') return formatDate(String(value))
  if (Array.isArray(value)) return value.join('、') || '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}
const feedbackLabels: Record<string, string> = {
  status: '解决状态', actual_cause: '实际原因', actual_steps: '实际处理步骤', duration_minutes: '实际耗时（分钟）',
  used_case_ids: '使用案例 ID', high_risk_executed: '执行过高风险操作', technical_confirmer: '技术确认人', created_at: '反馈时间',
}
const feedbackRows = computed(() => Object.entries(feedbackLabels).filter(([key]) => feedbackData.value?.[key] !== undefined).map(([key, label]) => ({ key, label, value: displayValue(key, feedbackData.value?.[key]) })))
function faultIdentification(session?: DiagnosisSession | null) {
  const value = session?.result?.fault_identification
  if (!value) return '未形成明确故障识别'
  if (typeof value === 'string') return value
  return textValue(value.fault_name ?? value.description, '未形成明确故障识别')
}
function canDecide(task: ReviewTask) {
  return !['APPROVED', 'REJECTED', 'CLOSED'].includes((task.status || 'PENDING').toUpperCase())
}

async function decide(task: ReviewTask, decision: 'APPROVE' | 'REJECT') {
  const approve = decision === 'APPROVE'
  try {
    const { value } = await ElMessageBox.prompt(
      approve ? '确认现场反馈真实、候选知识完整且风险分级合理。通过后可前往案例库发布。' : '请说明候选知识不满足发布条件的原因。',
      approve ? '通过反馈审核' : '驳回反馈审核',
      {
        confirmButtonText: approve ? '确认通过' : '确认驳回', cancelButtonText: '取消', inputType: 'textarea',
        inputPlaceholder: approve ? '审核意见（选填）' : '驳回原因（必填）',
        inputValidator: (input) => approve || Boolean(input?.trim()) || '驳回时必须填写原因',
      },
    )
    await reviewApi.decision(task.id, decision, value || '')
    ElMessage.success(approve ? '审核已通过，可到案例库检查并发布候选案例' : '审核任务已驳回')
    detailVisible.value = false
    await loadTasks()
  } catch (err) {
    if (err !== 'cancel' && err !== 'close') ElMessage.error(getApiErrorMessage(err))
  }
}

const knowledgeTasks = ref<KnowledgeTask[]>([])
const knowledgeLoading = ref(false)
const knowledgeFilter = ref('PENDING')
const knowledgeVisible = ref(false)
const knowledgeCurrent = ref<KnowledgeTask | null>(null)
const knowledgeProblem = ref('')
const knowledgeSolution = ref('')
const knowledgeComments = ref('')
const filteredKnowledgeTasks = computed(() => (
  knowledgeFilter.value
    ? knowledgeTasks.value.filter((item) => String(item.status).toUpperCase() === knowledgeFilter.value)
    : knowledgeTasks.value
))

async function loadKnowledgeTasks() {
  knowledgeLoading.value = true
  try {
    knowledgeTasks.value = await knowledgeTasksApi.list(knowledgeFilter.value)
  } catch (err) {
    ElMessage.error(getApiErrorMessage(err))
    knowledgeTasks.value = []
  } finally {
    knowledgeLoading.value = false
  }
}

function knowledgeTypeLabel(value: string) {
  if (value === 'MATERIAL_SUPPLEMENT') return '物料问题补充'
  if (value === 'IMPORT_REVIEW') return '导入审核'
  if (value === 'JOB_STANDARD_REVIEW') return '岗位标准审核'
  return value
}

function openKnowledge(task: KnowledgeTask) {
  knowledgeCurrent.value = task
  knowledgeProblem.value = task.problem_detail || ''
  knowledgeSolution.value = task.solution || ''
  knowledgeComments.value = ''
  knowledgeVisible.value = true
}

async function decideKnowledge(decision: 'APPROVE' | 'REJECT') {
  if (!knowledgeCurrent.value) return
  if (decision === 'APPROVE' && knowledgeCurrent.value.task_type === 'MATERIAL_SUPPLEMENT') {
    if (!knowledgeProblem.value.trim() || !knowledgeSolution.value.trim()) {
      ElMessage.warning('请先补充问题详情和解决方案')
      return
    }
  }
  if (decision === 'REJECT' && !knowledgeComments.value.trim()) {
    ElMessage.warning('驳回时请填写原因')
    return
  }
  try {
    await knowledgeTasksApi.decision(knowledgeCurrent.value.id, {
      decision,
      problem_detail: knowledgeProblem.value,
      solution: knowledgeSolution.value,
      comments: knowledgeComments.value,
    })
    ElMessage.success(decision === 'APPROVE' ? '已通过并发布' : '已驳回')
    knowledgeVisible.value = false
    await loadKnowledgeTasks()
  } catch (err) {
    ElMessage.error(getApiErrorMessage(err))
  }
}

async function refresh() {
  if (activeTab.value === 'FEEDBACK') await loadTasks()
  else await loadKnowledgeTasks()
}

onMounted(() => {
  loadTasks()
  loadKnowledgeTasks()
})
</script>

<template>
  <div class="page review-page">
    <div class="page-header"><div><span class="eyebrow">FIELD FEEDBACK GOVERNANCE</span><h1>反馈审核</h1><p>核对原诊断会话与真实处置结果，处理反馈审核、物料问题补充和导入审核。</p></div><div class="header-actions"><el-button :icon="Refresh" :loading="loading || knowledgeLoading" @click="refresh">刷新</el-button><el-button @click="router.push('/cases')">前往案例库<el-icon><ArrowRight /></el-icon></el-button></div></div>

    <div class="review-tabs">
      <button :class="{ active: activeTab === 'FEEDBACK' }" @click="activeTab = 'FEEDBACK'">反馈审核</button>
      <button :class="{ active: activeTab === 'KNOWLEDGE' }" @click="activeTab = 'KNOWLEDGE'">知识审核 / 待补充</button>
    </div>

    <section v-if="activeTab === 'FEEDBACK'" class="panel review-panel">
      <div class="panel-header"><div class="panel-title"><el-icon><Stamp /></el-icon><h2>候选知识审核任务</h2></div><el-radio-group v-model="statusFilter" size="small"><el-radio-button value="PENDING">待处理</el-radio-button><el-radio-button value="APPROVED">已通过</el-radio-button><el-radio-button value="REJECTED">已驳回</el-radio-button><el-radio-button value="">全部</el-radio-button></el-radio-group></div>
      <div v-if="loading" v-loading="true" class="review-loading" />
      <div v-else-if="error" class="state-block"><div class="error-state"><p>{{ error }}</p><el-button size="small" :icon="Refresh" @click="loadTasks">重新加载</el-button></div></div>
      <el-empty v-else-if="!filteredTasks.length" :description="statusFilter === 'PENDING' ? '当前没有待处理的反馈审核任务' : '当前状态下没有审核任务'" />
      <div v-else class="review-table"><el-table :data="filteredTasks" row-key="id"><el-table-column label="任务" width="110"><template #default="{ row }"><strong class="mono task-id">#{{ row.id }}</strong><div class="cell-secondary">{{ formatDate(row.created_at) }}</div></template></el-table-column><el-table-column label="原诊断会话" min-width="230"><template #default="{ row }"><button class="session-link" @click="openDetail(row)"><el-icon><ChatDotSquare /></el-icon>{{ row.session?.input_text || `会话 #${row.session_id || '—'}` }}</button><div class="cell-secondary">{{ row.session?.device_code || '点击查看原始输入与设备信息' }}</div></template></el-table-column><el-table-column label="实际处理" min-width="180"><template #default="{ row }"><el-tag size="small" :type="statusType(feedbackValue(row, 'status'))">{{ translateStatus(feedbackValue(row, 'status')) }}</el-tag><div class="actual-preview">{{ row.feedback?.actual_steps || row.actual_steps || row.feedback?.actual_cause || '查看实际处理详情' }}</div></template></el-table-column><el-table-column label="候选案例" min-width="180"><template #default="{ row }"><strong class="candidate-title">{{ row.candidate_case?.title || (row.candidate_case_id ? `案例 #${row.candidate_case_id}` : '未返回候选案例') }}</strong><div class="cell-secondary">{{ row.candidate_case?.case_no || '详情中核对案例内容' }}</div></template></el-table-column><el-table-column label="状态" width="95"><template #default="{ row }"><el-tag size="small" :type="statusType(row.status || 'PENDING')">{{ translateStatus(row.status || 'PENDING') }}</el-tag></template></el-table-column><el-table-column label="操作" width="210" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openDetail(row)">查看详情</el-button><template v-if="canDecide(row)"><el-button link type="success" :icon="Check" @click="decide(row, 'APPROVE')">通过</el-button><el-button link type="danger" :icon="Close" @click="decide(row, 'REJECT')">驳回</el-button></template></template></el-table-column></el-table></div>
    </section>

    <section v-if="activeTab === 'KNOWLEDGE'" class="panel review-panel">
      <div class="panel-header">
        <div class="panel-title"><el-icon><Document /></el-icon><h2>知识审核与物料问题补充</h2></div>
        <el-radio-group v-model="knowledgeFilter" size="small" @change="loadKnowledgeTasks">
          <el-radio-button value="PENDING">待处理</el-radio-button>
          <el-radio-button value="APPROVED">已通过</el-radio-button>
          <el-radio-button value="REJECTED">已驳回</el-radio-button>
          <el-radio-button value="">全部</el-radio-button>
        </el-radio-group>
      </div>
      <div v-if="knowledgeLoading" v-loading="true" class="review-loading" />
      <el-empty v-else-if="!filteredKnowledgeTasks.length" description="当前没有知识审核或待补充任务" />
      <div v-else class="review-table">
        <el-table :data="filteredKnowledgeTasks" row-key="id">
          <el-table-column label="类型" width="130">
            <template #default="{ row }"><el-tag size="small" effect="plain">{{ knowledgeTypeLabel(row.task_type) }}</el-tag></template>
          </el-table-column>
          <el-table-column label="内容" min-width="260">
            <template #default="{ row }">
              <strong class="candidate-title">{{ row.case?.title || row.document?.title || row.job_standard?.title || `任务 #${row.id}` }}</strong>
              <div class="cell-secondary">{{ row.problem_detail || row.session?.input_text || row.document?.filename || '—' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="95">
            <template #default="{ row }"><el-tag size="small" :type="statusType(row.status)">{{ translateStatus(row.status) }}</el-tag></template>
          </el-table-column>
          <el-table-column label="操作" width="150" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openKnowledge(row)">{{ row.task_type === 'MATERIAL_SUPPLEMENT' ? '补充并审核' : '查看审核' }}</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <el-drawer v-model="knowledgeVisible" size="720px" :with-header="false" destroy-on-close>
      <template v-if="knowledgeCurrent">
        <div class="review-detail-header">
          <span class="eyebrow">KNOWLEDGE TASK · #{{ knowledgeCurrent.id }}</span>
          <h2>{{ knowledgeTypeLabel(knowledgeCurrent.task_type) }}</h2>
          <div class="tag-group"><el-tag :type="statusType(knowledgeCurrent.status)">{{ translateStatus(knowledgeCurrent.status) }}</el-tag><span>创建于 {{ formatDate(knowledgeCurrent.created_at) }}</span></div>
        </div>
        <div class="review-detail-body">
          <section class="review-section">
            <div class="review-section-title"><span>01</span><h3>任务内容</h3></div>
            <div class="candidate-heading">
              <div><h4>{{ knowledgeCurrent.case?.title || knowledgeCurrent.document?.title || knowledgeCurrent.job_standard?.title || '未命名内容' }}</h4><p>{{ knowledgeCurrent.document?.filename || knowledgeCurrent.job_standard?.original_filename || '' }}</p></div>
            </div>
            <div v-if="knowledgeCurrent.session" class="original-question"><span>现场问题</span><p class="wrap-text">{{ knowledgeCurrent.session.input_text || '—' }}</p></div>
          </section>
          <section class="review-section">
            <div class="review-section-title"><span>02</span><h3>问题详情与解决方案</h3></div>
            <div class="supplement-form">
              <label>问题详情</label>
              <el-input v-model="knowledgeProblem" type="textarea" :rows="4" :disabled="knowledgeCurrent.status !== 'PENDING'" placeholder="补充问题现象、现场条件和已排查情况" />
              <label>解决方案</label>
              <el-input v-model="knowledgeSolution" type="textarea" :rows="4" :disabled="knowledgeCurrent.status !== 'PENDING'" placeholder="填写最终解决方案，可按 1. 2. 3. 编号" />
              <label>审核意见</label>
              <el-input v-model="knowledgeComments" type="textarea" :rows="2" :disabled="knowledgeCurrent.status !== 'PENDING'" placeholder="通过选填，驳回必填" />
            </div>
          </section>
        </div>
        <div v-if="knowledgeCurrent.status === 'PENDING'" class="review-decision-bar">
          <span><el-icon><CircleCheck /></el-icon>物料问题补充完整后将直接发布到案例库</span>
          <div>
            <el-button type="danger" plain :icon="Close" @click="decideKnowledge('REJECT')">驳回</el-button>
            <el-button type="primary" :icon="Check" @click="decideKnowledge('APPROVE')">通过并发布</el-button>
          </div>
        </div>
      </template>
    </el-drawer>

    <el-drawer v-model="detailVisible" size="820px" :with-header="false" destroy-on-close>
      <div v-if="detailLoading" v-loading="true" class="review-loading" />
      <template v-else-if="current">
        <div class="review-detail-header"><span class="eyebrow">REVIEW TASK · #{{ current.id }}</span><h2>现场反馈与候选知识复核</h2><div class="tag-group"><el-tag :type="statusType(current.status || 'PENDING')">{{ translateStatus(current.status || 'PENDING') }}</el-tag><span>创建于 {{ formatDate(current.created_at) }}</span></div></div>
        <div v-if="detailError" class="error-state detail-error"><p>{{ detailError }}</p></div>
        <div class="review-detail-body">
          <section class="review-section"><div class="review-section-title"><span>01</span><h3>原诊断会话</h3><small class="mono">SESSION #{{ current.session_id || sessionData?.id || '—' }}</small></div><template v-if="sessionData"><div class="original-question"><span>现场问题</span><p class="wrap-text">{{ sessionData.input_text || '原会话未返回文字描述' }}</p></div><dl class="session-metadata"><div><dt>设备编号</dt><dd>{{ sessionData.device_code || '—' }}</dd></div><div><dt>设备型号</dt><dd>{{ sessionData.device_model || '—' }}</dd></div><div><dt>工序</dt><dd>{{ sessionData.process_name || '—' }}</dd></div><div><dt>软件版本</dt><dd>{{ sessionData.software_version || '—' }}</dd></div></dl><div class="original-result"><span>原故障识别</span><strong>{{ faultIdentification(sessionData) }}</strong><el-tag v-if="sessionData.result?.answer_type" size="small" effect="plain">{{ sessionData.result.answer_type }}</el-tag></div></template><el-empty v-else description="未获取到原会话详情" :image-size="65" /></section>

          <section class="review-section"><div class="review-section-title"><span>02</span><h3>实际处理与验证</h3><small><el-icon><User /></el-icon>现场反馈</small></div><template v-if="feedbackRows.length"><div class="feedback-facts"><div v-for="row in feedbackRows" :key="row.key" :class="{ wide: ['actual_cause', 'actual_steps'].includes(row.key) }"><span>{{ row.label }}</span><p class="wrap-text">{{ row.value }}</p></div></div></template><el-empty v-else description="审核任务未返回实际处理详情" :image-size="65" /></section>

          <section class="review-section"><div class="review-section-title"><span>03</span><h3>候选案例</h3><small v-if="candidateCase" class="mono">{{ candidateCase.case_no }} · V{{ candidateCase.version }}</small></div><template v-if="candidateCase"><div class="candidate-heading"><div><h4>{{ candidateCase.title }}</h4><p>{{ candidateCase.fault_type }} · {{ candidateCase.fault_name || '未命名故障' }}</p></div><el-tag :type="statusType(candidateCase.status)">{{ translateStatus(candidateCase.status) }}</el-tag></div><div class="candidate-tags"><div><span>故障码</span><p>{{ candidateCase.error_codes?.join('、') || '—' }}</p></div><div><span>设备型号</span><p>{{ candidateCase.device_models?.join('、') || '—' }}</p></div><div><span>适用工序</span><p>{{ candidateCase.processes?.join('、') || '—' }}</p></div></div><div class="candidate-knowledge"><h5>故障现象</h5><ul><li v-for="item in candidateCase.symptoms" :key="item">{{ item }}</li></ul><h5>可能原因</h5><ul><li v-for="item in candidateCase.causes" :key="item">{{ item }}</li></ul></div><h5 class="steps-title">处置步骤与风险</h5><CaseSteps :steps="candidateCase.steps || []" /><div class="candidate-resolution"><span>解决结果</span><p class="wrap-text">{{ candidateCase.resolution_result || '—' }}</p></div><div class="candidate-source"><el-icon><Document /></el-icon><span>{{ candidateCase.source_document_id ? `来源文档 #${candidateCase.source_document_id} · ${candidateCase.source_locator || '未提供定位'}` : '未关联来源文档' }}</span></div></template><el-empty v-else description="未获取到候选案例；通过前请确认后端是否已生成候选知识" :image-size="65" /></section>
        </div>
        <div v-if="canDecide(current)" class="review-decision-bar"><span><el-icon><CircleCheck /></el-icon>请确认来源、步骤与风险等级均已复核</span><div><el-button type="danger" plain :icon="Close" @click="decide(current, 'REJECT')">驳回</el-button><el-button type="primary" :icon="Check" @click="decide(current, 'APPROVE')">通过审核</el-button></div></div>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped>
.review-panel { min-height: 340px; }
.review-tabs { display: flex; gap: 8px; margin-bottom: 12px; }
.review-tabs button { padding: 7px 16px; border: 1px solid #d9e2ec; border-radius: 6px; color: #486581; background: #fff; font-size: 12px; cursor: pointer; }
.review-tabs button.active { border-color: #087f8c; color: #fff; background: #087f8c; }
.supplement-form { display: flex; flex-direction: column; gap: 7px; }
.supplement-form label { margin-top: 6px; color: #486581; font-size: 11px; font-weight: 600; }
.review-loading { min-height: 340px; }
.review-table { overflow-x: auto; }
.task-id { color: #334e68; font-size: 12px; }
.cell-secondary { margin-top: 5px; color: #9fb3c8; font-size: 10px; }
.session-link { display: -webkit-box; overflow: hidden; max-width: 100%; padding: 0; border: 0; color: #334e68; background: none; font-size: 12px; text-align: left; line-height: 1.5; cursor: pointer; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.session-link:hover { color: #087f8c; }
.session-link .el-icon { margin-right: 4px; }
.actual-preview { display: -webkit-box; overflow: hidden; margin-top: 6px; color: #829ab1; font-size: 11px; line-height: 1.5; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.candidate-title { color: #334e68; font-size: 12px; }
.review-detail-header { margin: -20px -20px 0; padding: 25px 24px 20px; color: #fff; background: linear-gradient(120deg, #102a43, #16475a); }
.review-detail-header .eyebrow { color: #63c8cd; }
.review-detail-header h2 { margin: 8px 0 13px; font-size: 20px; }
.review-detail-header .tag-group { align-items: center; }
.review-detail-header .tag-group > span { color: #9fb3c8; font-size: 10px; }
.detail-error { margin: 14px 0 0; }
.review-detail-body { padding: 0 3px 85px; }
.review-section { padding: 22px 0; border-bottom: 1px solid #e5ecef; }
.review-section-title { display: flex; align-items: center; gap: 8px; margin-bottom: 14px; }
.review-section-title > span { color: #087f8c; font: 700 10px Consolas, monospace; }
.review-section-title h3 { margin: 0; color: #243b53; font-size: 14px; }
.review-section-title small { display: flex; align-items: center; gap: 4px; margin-left: auto; color: #9fb3c8; font-size: 10px; }
.original-question { padding: 12px; border-left: 3px solid #159aa4; background: #f3f9fa; }
.original-question span, .original-result > span { color: #829ab1; font-size: 10px; }
.original-question p { margin: 6px 0 0; color: #334e68; font-size: 13px; line-height: 1.7; }
.session-metadata { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 13px 0; }
.session-metadata dt { color: #9fb3c8; font-size: 10px; }
.session-metadata dd { margin: 4px 0 0; color: #486581; font-size: 12px; }
.original-result { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; color: #334e68; font-size: 12px; }
.feedback-facts { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }
.feedback-facts > div { padding: 10px 12px; border: 1px solid #e2e9ed; border-radius: 6px; background: #fafcfc; }
.feedback-facts > div.wide { grid-column: 1 / -1; }
.feedback-facts span { color: #829ab1; font-size: 10px; }
.feedback-facts p { margin: 5px 0 0; color: #334e68; font-size: 12px; line-height: 1.7; }
.candidate-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.candidate-heading h4 { margin: 0; color: #243b53; font-size: 16px; }
.candidate-heading p { margin: 5px 0 0; color: #829ab1; font-size: 11px; }
.candidate-tags { display: grid; grid-template-columns: repeat(3, 1fr); gap: 9px; margin: 15px 0; }
.candidate-tags > div { padding: 9px; background: #f4f7f9; }
.candidate-tags span { color: #9fb3c8; font-size: 10px; }
.candidate-tags p { margin: 5px 0 0; color: #486581; font-size: 11px; line-height: 1.5; }
.candidate-knowledge h5, .steps-title { margin: 14px 0 7px; color: #486581; font-size: 12px; }
.candidate-knowledge ul { margin: 0; padding-left: 18px; color: #627d98; font-size: 12px; line-height: 1.8; }
.candidate-resolution { padding: 11px; border-left: 3px solid #3eaa8a; background: #f2faf7; }
.candidate-resolution span { color: #538373; font-size: 10px; }
.candidate-resolution p { margin: 5px 0 0; color: #334e68; font-size: 12px; line-height: 1.6; }
.candidate-source { display: flex; align-items: center; gap: 6px; margin-top: 12px; color: #829ab1; font-size: 11px; }
.review-decision-bar { position: absolute; z-index: 2; inset: auto 0 0; display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 13px 20px; border-top: 1px solid #dce5ea; background: rgba(255,255,255,.97); box-shadow: 0 -4px 12px rgba(16,42,67,.04); }
.review-decision-bar > span { display: flex; align-items: center; gap: 5px; color: #627d98; font-size: 10px; }
@media (max-width: 650px) { .session-metadata, .candidate-tags { grid-template-columns: repeat(2, 1fr); } .feedback-facts { grid-template-columns: 1fr; } .feedback-facts > div.wide { grid-column: auto; } .review-decision-bar > span { display: none; } .review-decision-bar { justify-content: flex-end; } }
</style>
