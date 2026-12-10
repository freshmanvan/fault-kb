<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import {
  FolderRemove, ArrowRight, Check, Document, Edit, FolderOpened, Plus, Refresh, Search,
  Stamp, View, WarningFilled,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { casesApi } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type { CasePayload, CaseStep, FaultCase } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { formatDate, riskType, statusType, translateStatus } from '@/utils/format'
import CaseSteps from '@/components/CaseSteps.vue'
import SourceDialog from '@/components/SourceDialog.vue'
import StringListEditor from '@/components/StringListEditor.vue'

const auth = useAuthStore()
const cases = ref<FaultCase[]>([])
const loading = ref(false)
const error = ref('')
const actionId = ref<number | string | null>(null)
const filters = reactive({ query: '', status: '', fault_type: '' })
const statusOptions = [
  { value: 'DRAFT', label: '草稿' }, { value: 'PENDING_REVIEW', label: '待审核' },
  { value: 'APPROVED', label: '已通过' }, { value: 'REJECTED', label: '已驳回' },
  { value: 'PUBLISHED', label: '已发布' }, { value: 'ARCHIVED', label: '已归档' },
]
const statusLabel = computed(() => auth.isManager ? '全部状态' : '仅展示已发布')

async function loadCases() {
  loading.value = true
  error.value = ''
  try {
    cases.value = await casesApi.list({ query: filters.query || undefined, status: auth.isManager ? filters.status || undefined : 'PUBLISHED', fault_type: filters.fault_type || undefined })
  } catch (err) {
    error.value = getApiErrorMessage(err)
    cases.value = []
  } finally {
    loading.value = false
  }
}
function resetFilters() {
  filters.query = ''
  filters.status = ''
  filters.fault_type = ''
  loadCases()
}

const detailVisible = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const detail = ref<FaultCase | null>(null)
async function openDetail(row: FaultCase) {
  detailVisible.value = true
  detailLoading.value = true
  detailError.value = ''
  detail.value = row
  try { detail.value = await casesApi.get(row.id) } catch (err) { detailError.value = getApiErrorMessage(err) } finally { detailLoading.value = false }
}

const sourceVisible = ref(false)
const sourceCase = ref<FaultCase | null>(null)
function openSource(item: FaultCase) {
  sourceCase.value = item
  sourceVisible.value = true
}

function emptyCase(): CasePayload {
  return {
    case_no: '', title: '', fault_type: '', fault_name: '', error_codes: [], device_models: [],
    processes: [], symptoms: [], causes: [], steps: [], resolution_result: '', verified: false,
    source_document_id: null, source_locator: '',
  }
}
const editorVisible = ref(false)
const editorLoading = ref(false)
const editorSaving = ref(false)
const editingId = ref<number | string | null>(null)
const editorError = ref('')
const form = ref<CasePayload>(emptyCase())
const isEditing = computed(() => editingId.value !== null)

function openCreate() {
  editingId.value = null
  form.value = emptyCase()
  editorError.value = ''
  editorVisible.value = true
}
function toPayload(item: FaultCase): CasePayload {
  return {
    case_no: item.case_no || '', title: item.title || '', fault_type: item.fault_type || '', fault_name: item.fault_name || '',
    error_codes: [...(item.error_codes || [])], device_models: [...(item.device_models || [])], processes: [...(item.processes || [])],
    symptoms: [...(item.symptoms || [])], causes: [...(item.causes || [])], steps: (item.steps || []).map((step, index) => ({ ...step, sequence: index + 1 })),
    resolution_result: item.resolution_result || '', verified: Boolean(item.verified), source_document_id: item.source_document_id ?? null,
    source_locator: item.source_locator || '',
  }
}
async function openEdit(row: FaultCase) {
  editingId.value = row.id
  form.value = emptyCase()
  editorError.value = ''
  editorVisible.value = true
  editorLoading.value = true
  try { form.value = toPayload(await casesApi.get(row.id)) } catch (err) { editorError.value = getApiErrorMessage(err) } finally { editorLoading.value = false }
}
function addStep() {
  form.value.steps.push({ sequence: form.value.steps.length + 1, action: '', expected: '', risk_level: 'S1' })
}
function removeStep(index: number) {
  form.value.steps.splice(index, 1)
  form.value.steps.forEach((step, stepIndex) => { step.sequence = stepIndex + 1 })
}
async function saveCase() {
  if (!form.value.title.trim() || !form.value.fault_type.trim()) { ElMessage.warning('请至少填写案例标题和故障类型'); return }
  const incompleteStep = form.value.steps.find((step) => !step.action.trim())
  if (incompleteStep) { ElMessage.warning(`请填写步骤 ${incompleteStep.sequence} 的操作内容，或删除该步骤`); return }
  editorSaving.value = true
  editorError.value = ''
  try {
    const payload = { ...form.value, title: form.value.title.trim(), fault_type: form.value.fault_type.trim() }
    if (editingId.value !== null) await casesApi.update(editingId.value, payload)
    else await casesApi.create(payload)
    ElMessage.success(isEditing.value ? '草稿已保存' : '案例草稿已创建')
    editorVisible.value = false
    await loadCases()
  } catch (err) { editorError.value = getApiErrorMessage(err) } finally { editorSaving.value = false }
}

async function submitReview(item: FaultCase) {
  try {
    const { value } = await ElMessageBox.prompt('可补充本次送审说明，审核人员将在案例审核中查看。', '提交案例审核', { confirmButtonText: '确认送审', cancelButtonText: '取消', inputPlaceholder: '送审说明（选填）', inputType: 'textarea' })
    await performAction(item, () => casesApi.review(item.id, 'submit', value || ''), '案例已提交审核')
  } catch { /* 用户取消 */ }
}
async function reviewCase(item: FaultCase, action: 'approve' | 'reject') {
  try {
    const isReject = action === 'reject'
    const { value } = await ElMessageBox.prompt(isReject ? '请说明驳回原因，便于编辑人员修订。' : '请确认内容、步骤与风险分级已经复核。', isReject ? '驳回案例' : '通过案例审核', {
      confirmButtonText: isReject ? '确认驳回' : '确认通过', cancelButtonText: '取消', inputPlaceholder: isReject ? '驳回原因（必填）' : '审核意见（选填）', inputType: 'textarea',
      inputValidator: (input) => !isReject || Boolean(input?.trim()) || '驳回时必须填写原因',
    })
    await performAction(item, () => casesApi.review(item.id, action, value || ''), isReject ? '案例已驳回' : '审核已通过，可执行发布')
  } catch { /* 用户取消 */ }
}
async function publishCase(item: FaultCase) {
  try {
    await ElMessageBox.confirm(`发布后，一线员工将可检索并查看“${item.title}”。确认发布当前版本？`, '发布案例', { confirmButtonText: '确认发布', cancelButtonText: '取消', type: 'warning' })
    await performAction(item, () => casesApi.publish(item.id), '案例已发布')
  } catch { /* 用户取消 */ }
}
async function archiveCase(item: FaultCase) {
  try {
    await ElMessageBox.confirm('归档后案例将不再作为已发布知识使用，确认归档？', '归档案例', { confirmButtonText: '确认归档', cancelButtonText: '取消', type: 'warning' })
    await performAction(item, () => casesApi.archive(item.id), '案例已归档')
  } catch { /* 用户取消 */ }
}
async function performAction(item: FaultCase, action: () => Promise<unknown>, success: string) {
  actionId.value = item.id
  try {
    await action()
    ElMessage.success(success)
    await loadCases()
    if (detailVisible.value && detail.value?.id === item.id) detail.value = await casesApi.get(item.id)
  } catch (err) { ElMessage.error(getApiErrorMessage(err)) } finally { actionId.value = null }
}

onMounted(loadCases)
</script>

<template>
  <div class="page cases-page">
    <div class="page-header">
      <div><span class="eyebrow">VERIFIED KNOWLEDGE BASE</span><h1>故障案例库</h1><p>{{ auth.isManager ? '维护案例生命周期，以来源、版本和现场验证保障知识可靠。' : '检索已发布并经过审核的故障知识，查看适用设备与风险步骤。' }}</p></div>
      <div class="header-actions"><el-button :icon="Refresh" :loading="loading" @click="loadCases">刷新</el-button><el-button v-if="auth.isManager" type="primary" :icon="Plus" @click="openCreate">新建案例</el-button></div>
    </div>

    <section class="panel filter-panel"><div class="toolbar"><el-input v-model.trim="filters.query" :prefix-icon="Search" clearable placeholder="搜索标题、故障码、现象…" @keyup.enter="loadCases" @clear="loadCases" /><el-select v-if="auth.isManager" v-model="filters.status" clearable :placeholder="statusLabel" style="width: 150px" @change="loadCases"><el-option v-for="item in statusOptions" :key="item.value" :value="item.value" :label="item.label" /></el-select><el-tag v-else type="success" effect="plain"><el-icon><Check /></el-icon> 已发布知识</el-tag><el-input v-model.trim="filters.fault_type" clearable placeholder="故障类型" style="width: 170px" @keyup.enter="loadCases" @clear="loadCases" /><el-button type="primary" :icon="Search" @click="loadCases">查询</el-button><el-button @click="resetFilters">重置</el-button></div></section>

    <section class="panel cases-panel">
      <div class="panel-header"><div class="panel-title"><el-icon><FolderOpened /></el-icon><h2>案例列表</h2></div><span class="subtle">{{ cases.length }} 条当前结果</span></div>
      <div v-if="loading" v-loading="true" class="table-loading" />
      <div v-else-if="error" class="state-block"><div class="error-state"><p>{{ error }}</p><el-button size="small" :icon="Refresh" @click="loadCases">重新加载</el-button></div></div>
      <el-empty v-else-if="!cases.length" :description="auth.isManager ? '当前筛选条件下暂无案例' : '暂无已发布的匹配案例，请调整关键词或联系管理人员补充知识'" />
      <div v-else class="table-scroll">
        <el-table :data="cases" row-key="id">
          <el-table-column label="案例信息" min-width="260" fixed="left"><template #default="{ row }"><button class="case-title" @click="openDetail(row)">{{ row.title || '未命名案例' }}</button><div class="case-subline"><span class="mono">{{ row.case_no || `#${row.id}` }}</span><span>v{{ row.version || 1 }}</span></div></template></el-table-column>
          <el-table-column label="故障分类" min-width="145"><template #default="{ row }"><strong class="fault-type">{{ row.fault_type || '未分类' }}</strong><div class="cell-secondary">{{ row.fault_name || '—' }}</div></template></el-table-column>
          <el-table-column label="适用范围" min-width="190"><template #default="{ row }"><div class="scope-tags"><el-tag v-for="item in (row.device_models || []).slice(0, 2)" :key="item" size="small" effect="plain">{{ item }}</el-tag><span v-if="!row.device_models?.length" class="muted">未限定设备</span></div><div class="cell-secondary">{{ (row.processes || []).join('、') || '未限定工序' }}</div></template></el-table-column>
          <el-table-column label="验证状态" width="110" align="center"><template #default="{ row }"><el-tag size="small" :type="row.verified ? 'success' : 'warning'" effect="plain">{{ row.verified ? '已验证' : '待验证' }}</el-tag></template></el-table-column>
          <el-table-column v-if="auth.isManager" label="状态" width="105"><template #default="{ row }"><el-tag size="small" :type="statusType(row.status)">{{ translateStatus(row.status) }}</el-tag></template></el-table-column>
          <el-table-column label="更新时间" width="150"><template #default="{ row }"><span class="cell-secondary">{{ formatDate(row.updated_at) }}</span></template></el-table-column>
          <el-table-column label="操作" :width="auth.isManager ? 230 : 90" fixed="right"><template #default="{ row }"><div class="row-actions"><el-button link type="primary" :icon="View" @click="openDetail(row)">查看</el-button><template v-if="auth.isManager"><el-button v-if="['DRAFT', 'REJECTED'].includes(row.status)" link type="primary" :icon="Edit" @click="openEdit(row)">编辑</el-button><el-dropdown v-if="['DRAFT', 'REJECTED', 'PENDING_REVIEW', 'APPROVED', 'PUBLISHED'].includes(row.status)" trigger="click" @command="(command: string) => command === 'submit' ? submitReview(row) : command === 'approve' || command === 'reject' ? reviewCase(row, command) : command === 'publish' ? publishCase(row) : archiveCase(row)"><el-button link type="primary" :loading="actionId === row.id">流程<el-icon><ArrowRight /></el-icon></el-button><template #dropdown><el-dropdown-menu><el-dropdown-item v-if="['DRAFT', 'REJECTED'].includes(row.status)" command="submit" :icon="Stamp">提交审核</el-dropdown-item><el-dropdown-item v-if="row.status === 'PENDING_REVIEW'" command="approve" :icon="Check">审核通过</el-dropdown-item><el-dropdown-item v-if="row.status === 'PENDING_REVIEW'" command="reject" :icon="WarningFilled">驳回</el-dropdown-item><el-dropdown-item v-if="row.status === 'APPROVED'" command="publish" :icon="Check">发布</el-dropdown-item><el-dropdown-item v-if="row.status === 'PUBLISHED'" command="archive" :icon="FolderRemove">归档</el-dropdown-item></el-dropdown-menu></template></el-dropdown></template></div></template></el-table-column>
        </el-table>
      </div>
    </section>

    <el-drawer v-model="detailVisible" size="720px" :with-header="false" destroy-on-close>
      <div v-if="detailLoading" v-loading="true" class="drawer-loading" />
      <div v-else-if="detailError" class="error-state"><p>{{ detailError }}</p><el-button v-if="detail" size="small" @click="openDetail(detail)">重试</el-button></div>
      <template v-else-if="detail">
        <div class="detail-header"><span class="eyebrow">CASE DETAIL · V{{ detail.version }}</span><h2>{{ detail.title }}</h2><div class="tag-group"><el-tag :type="statusType(detail.status)">{{ translateStatus(detail.status) }}</el-tag><el-tag :type="detail.verified ? 'success' : 'warning'" effect="plain">{{ detail.verified ? '现场已验证' : '待现场验证' }}</el-tag><el-tag effect="plain">{{ detail.fault_type || '未分类' }}</el-tag></div><div class="detail-meta"><span class="mono">{{ detail.case_no }}</span><span>更新于 {{ formatDate(detail.updated_at) }}</span></div></div>
        <div class="detail-body">
          <section class="detail-section"><h3>故障与适用范围</h3><dl class="detail-grid"><div><dt>故障名称</dt><dd>{{ detail.fault_name || '—' }}</dd></div><div><dt>故障码</dt><dd>{{ detail.error_codes?.join('、') || '—' }}</dd></div><div><dt>设备型号</dt><dd>{{ detail.device_models?.join('、') || '—' }}</dd></div><div><dt>适用工序</dt><dd>{{ detail.processes?.join('、') || '—' }}</dd></div></dl></section>
          <section class="detail-section"><h3>故障现象</h3><ul class="knowledge-list"><li v-for="item in detail.symptoms" :key="item">{{ item }}</li></ul><el-empty v-if="!detail.symptoms?.length" description="未记录故障现象" :image-size="60" /></section>
          <section class="detail-section"><h3>可能原因</h3><ul class="knowledge-list"><li v-for="item in detail.causes" :key="item">{{ item }}</li></ul><el-empty v-if="!detail.causes?.length" description="未记录故障原因" :image-size="60" /></section>
          <section class="detail-section"><h3>处置步骤与风险</h3><CaseSteps :steps="detail.steps || []" /></section>
          <section class="detail-section"><h3>解决结果</h3><p class="resolution-result wrap-text">{{ detail.resolution_result || '未记录解决结果' }}</p></section>
          <section class="detail-section source-detail"><h3>版本与来源</h3><div><span>当前版本 v{{ detail.version }}</span><span>创建于 {{ formatDate(detail.created_at) }}</span></div><el-button v-if="detail.source_document_id" :icon="Document" @click="openSource(detail)">查看来源文档及定位</el-button><el-alert v-else title="该案例未关联来源文档，请结合验证状态谨慎使用。" type="warning" :closable="false" /><p v-if="detail.source_locator" class="source-locator">定位：{{ detail.source_locator }}</p></section>
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="editorVisible" :title="isEditing ? '编辑案例草稿' : '新建案例草稿'" width="900px" top="4vh" :close-on-click-modal="false">
      <div v-if="editorLoading" v-loading="true" class="drawer-loading" />
      <template v-else>
        <el-alert title="保存后仍为草稿；提交审核并通过后方可发布到员工知识库。" type="info" :closable="false" show-icon class="editor-alert" />
        <div v-if="editorError" class="error-state editor-error"><p>{{ editorError }}</p></div>
        <el-form :model="form" label-position="top" class="case-form">
          <div class="editor-grid three"><el-form-item label="案例标题" required><el-input v-model="form.title" placeholder="概括故障与设备对象" /></el-form-item><el-form-item label="故障类型" required><el-input v-model="form.fault_type" placeholder="如：机械 / 电气" /></el-form-item><el-form-item label="故障名称"><el-input v-model="form.fault_name" placeholder="具体故障名称" /></el-form-item></div>
          <div class="editor-grid"><el-form-item label="案例编号"><el-input v-model="form.case_no" placeholder="留空由后端生成" :disabled="isEditing" /></el-form-item><el-form-item label="现场验证"><el-switch v-model="form.verified" active-text="已验证" inactive-text="待验证" /></el-form-item></div>
          <div class="editor-grid"><el-form-item label="故障码"><StringListEditor v-model="form.error_codes" placeholder="输入故障码后添加" /></el-form-item><el-form-item label="设备型号"><StringListEditor v-model="form.device_models" placeholder="输入适用型号后添加" /></el-form-item></div>
          <div class="editor-grid"><el-form-item label="适用工序"><StringListEditor v-model="form.processes" placeholder="输入工序后添加" /></el-form-item><el-form-item label="故障现象"><StringListEditor v-model="form.symptoms" placeholder="输入一条现象后添加" /></el-form-item></div>
          <el-form-item label="可能原因"><StringListEditor v-model="form.causes" placeholder="输入一条原因后添加" /></el-form-item>
          <el-form-item label="有序处置步骤"><div class="steps-editor"><div v-for="(step, index) in form.steps" :key="index" class="step-editor-item"><div class="step-editor-head"><strong>步骤 {{ index + 1 }}</strong><el-select v-model="step.risk_level" style="width: 180px"><el-option value="S1" label="S1 · 常规低风险" /><el-option value="S2" label="S2 · 需防护复核" /><el-option value="S3" label="S3 · 高风险授权操作" /></el-select><el-button link type="danger" @click="removeStep(index)">删除</el-button></div><el-input v-model="step.action" type="textarea" :rows="2" placeholder="操作内容（必填）" /><el-input v-model="step.expected" placeholder="预期结果或验证标准" /></div><el-button :icon="Plus" plain @click="addStep">添加步骤</el-button></div></el-form-item>
          <el-form-item label="解决结果"><el-input v-model="form.resolution_result" type="textarea" :rows="3" placeholder="记录验证后的解决效果与判据" /></el-form-item>
          <div class="editor-grid"><el-form-item label="来源文档 ID"><el-input :model-value="form.source_document_id ?? ''" placeholder="来源文档编号（选填）" @update:model-value="(value: string) => form.source_document_id = value || null" /></el-form-item><el-form-item label="来源定位"><el-input v-model="form.source_locator" placeholder="如：第 3 页 / 章节 2.1" /></el-form-item></div>
        </el-form>
      </template>
      <template #footer><el-button @click="editorVisible = false">取消</el-button><el-button type="primary" :loading="editorSaving" :disabled="editorLoading" @click="saveCase">保存草稿</el-button></template>
    </el-dialog>

    <SourceDialog v-model="sourceVisible" :document-id="sourceCase?.source_document_id" :locator="sourceCase?.source_locator || ''" :title="sourceCase?.title" />
  </div>
</template>

<style scoped>
.filter-panel { padding: 13px 15px; margin-bottom: 14px; }
.cases-panel { min-height: 260px; }
.table-loading, .drawer-loading { min-height: 300px; }
.table-scroll { overflow-x: auto; }
.case-title { display: block; max-width: 100%; overflow: hidden; padding: 0; border: 0; color: #243b53; background: none; font-size: 13px; font-weight: 700; text-align: left; text-overflow: ellipsis; white-space: nowrap; cursor: pointer; }
.case-title:hover { color: #087f8c; }
.case-subline { display: flex; gap: 10px; margin-top: 6px; color: #829ab1; font-size: 10px; }
.fault-type { color: #334e68; font-size: 12px; }
.cell-secondary { margin-top: 5px; color: #829ab1; font-size: 11px; }
.scope-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.row-actions { display: flex; align-items: center; gap: 3px; }
.row-actions .el-button { margin-left: 4px; font-size: 12px; }
.detail-header { margin: -20px -20px 0; padding: 25px 24px 20px; color: #fff; background: linear-gradient(120deg, #102a43, #16475a); }
.detail-header .eyebrow { color: #65c7cd; }
.detail-header h2 { margin: 9px 0 12px; font-size: 21px; line-height: 1.45; }
.detail-meta { display: flex; gap: 16px; margin-top: 14px; color: #9fb3c8; font-size: 11px; }
.detail-body { padding: 4px 3px 25px; }
.detail-section { padding: 20px 0; border-bottom: 1px solid #e7edf0; }
.detail-section h3 { margin: 0 0 13px; color: #243b53; font-size: 14px; }
.detail-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 13px; margin: 0; }
.detail-grid div { min-width: 0; }
.detail-grid dt { color: #829ab1; font-size: 11px; }
.detail-grid dd { margin: 5px 0 0; color: #334e68; font-size: 13px; line-height: 1.55; }
.knowledge-list { margin: 0; padding-left: 19px; color: #486581; font-size: 13px; line-height: 1.9; }
.resolution-result { margin: 0; padding: 12px; border-left: 3px solid #35a58d; color: #334e68; background: #f2faf7; font-size: 13px; line-height: 1.7; }
.source-detail > div { display: flex; gap: 15px; margin-bottom: 12px; color: #829ab1; font-size: 11px; }
.source-locator { margin: 12px 0 0; color: #627d98; font-size: 12px; line-height: 1.65; overflow-wrap: anywhere; word-break: break-word; }
.editor-alert { margin-bottom: 17px; }
.editor-error { margin-bottom: 14px; }
.editor-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.editor-grid.three { grid-template-columns: 1.5fr 1fr 1fr; }
.case-form :deep(.el-form-item) { margin-bottom: 16px; }
.steps-editor { width: 100%; display: flex; flex-direction: column; gap: 10px; }
.step-editor-item { display: flex; flex-direction: column; gap: 8px; padding: 12px; border: 1px solid #dfe7eb; border-radius: 7px; background: #f8fafb; }
.step-editor-head { display: flex; align-items: center; gap: 10px; }
.step-editor-head strong { flex: 1; color: #334e68; font-size: 12px; }
@media (max-width: 800px) { .editor-grid, .editor-grid.three { grid-template-columns: 1fr; gap: 0; } .detail-grid { grid-template-columns: 1fr; } }
</style>
