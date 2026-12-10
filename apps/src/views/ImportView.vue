<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { CircleCheck, Document, Refresh, Upload, UploadFilled, WarningFilled } from '@element-plus/icons-vue'
import { ElMessage, type UploadUserFile } from 'element-plus'
import { getImportTask, uploadWordFiles } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type { ImportTask, LibraryType } from '@/api/types'
import { isPendingStatus, wait } from '@/utils/polling'
import { formatNumber, statusType, translateStatus } from '@/utils/format'

const files = ref<UploadUserFile[]>([])
const libraryType = ref<LibraryType>('TEST_CASE')
const libraries: Array<{ value: LibraryType; label: string }> = [
  { value: 'TEST_CASE', label: '测试故障案例库' },
  { value: 'PRODUCT', label: '产品知识库' },
  { value: 'QUALITY', label: '质量历史库' },
]
const acceptedExtensions = ['.docx', '.doc', '.xlsx', '.xls', '.pdf', '.pptx', '.ppt']
const task = ref<ImportTask | null>(null)
const uploading = ref(false)
const polling = ref(false)
const error = ref('')
let activeRun = 0

function extensionOf(name: string) {
  const index = name.lastIndexOf('.')
  return index >= 0 ? name.slice(index).toLowerCase() : ''
}

const progress = computed(() => {
  if (!task.value?.total) return 0
  return Math.min(100, Math.round((Number(task.value.completed || 0) / Number(task.value.total)) * 100))
})
const isRunning = computed(() => uploading.value || polling.value || isPendingStatus(task.value?.status))

async function startImport() {
  const rawFiles = files.value.map((item) => item.raw).filter(Boolean)
  if (!rawFiles.length) { ElMessage.warning('请先选择需要导入的知识文档'); return }
  if (rawFiles.some((file) => !acceptedExtensions.includes(extensionOf(file!.name)))) { ElMessage.warning('仅支持 Word、Excel、PDF、PPT 格式（含 .doc/.xls/.ppt 旧版格式）'); return }
  const run = ++activeRun
  uploading.value = true
  error.value = ''
  task.value = null
  try {
    task.value = await uploadWordFiles(rawFiles as File[], libraryType.value)
    ElMessage.success('导入任务已创建')
    await pollTask(task.value.id, run)
  } catch (err) { if (run === activeRun) error.value = getApiErrorMessage(err) } finally { if (run === activeRun) uploading.value = false }
}

async function pollTask(id: number | string, run = activeRun) {
  polling.value = true
  error.value = ''
  try {
    let current = await getImportTask(id)
    if (run !== activeRun) return
    task.value = current
    while (isPendingStatus(current.status)) {
      await wait(1600)
      current = await getImportTask(id)
      if (run !== activeRun) return
      task.value = current
    }
  } catch (err) { if (run === activeRun) error.value = getApiErrorMessage(err) } finally { if (run === activeRun) polling.value = false }
}

function clearSelection() {
  activeRun += 1
  files.value = []
  task.value = null
  error.value = ''
  uploading.value = false
  polling.value = false
}
onBeforeUnmount(() => { activeRun += 1 })
</script>

<template>
  <div class="page import-page">
    <div class="page-header"><div><span class="eyebrow">STRUCTURED KNOWLEDGE INGESTION</span><h1>知识导入</h1><p>批量导入 Word、Excel、PDF、PPT 知识文档，逐文件追踪结构化结果与关联案例。</p></div><div class="header-actions"><el-button :icon="Refresh" :disabled="!task" :loading="polling" @click="task && pollTask(task.id)">刷新任务</el-button></div></div>

    <el-alert type="info" show-icon :closable="false" class="rule-alert"><template #title>规则抽取不等于 AI 诊断</template><template #default>导入仅按文档标题、段落、表格和工作表规则完成结构化；扫描版 PDF 与纯图片 PPT 将自动识别图片文字；非 Word 案例导入需管理员审核并补充结构化字段后才会发布。</template></el-alert>

    <div class="import-grid">
      <section class="panel upload-panel">
        <div class="panel-header"><div class="panel-title"><el-icon><Upload /></el-icon><h2>选择知识文档</h2></div><el-tag size="small" effect="plain">Word / Excel / PDF / PPT</el-tag></div>
        <div class="panel-body">
          <div class="library-select">
            <span>知识库所属板块</span>
            <el-select v-model="libraryType" :disabled="isRunning" style="width: 180px">
              <el-option v-for="item in libraries" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </div>
          <el-upload v-model:file-list="files" class="word-uploader" action="#" drag multiple :auto-upload="false" accept=".docx,.doc,.xlsx,.xls,.pdf,.pptx,.ppt" :limit="20" :disabled="isRunning">
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon><div class="el-upload__text">拖拽 Word / Excel / PDF / PPT 文件到此处，或 <em>点击选择</em></div><template #tip><div class="el-upload__tip">支持 .docx/.doc、.xlsx/.xls、.pdf、.pptx/.ppt；单次最多 20 个，文件将在创建任务时实际上传。</div></template>
          </el-upload>
          <div v-if="error" class="error-state import-error"><p>{{ error }}</p><el-button v-if="task" size="small" :icon="Refresh" @click="pollTask(task.id)">重新获取任务</el-button></div>
          <div class="upload-actions"><span class="subtle">已选择 {{ files.length }} 个文件</span><div><el-button :disabled="isRunning || !files.length" @click="clearSelection">清空</el-button><el-button type="primary" :icon="Upload" :loading="uploading" :disabled="polling || !files.length" @click="startImport">上传并创建任务</el-button></div></div>
        </div>
      </section>

      <section class="panel task-panel">
        <div class="panel-header"><div class="panel-title"><el-icon><Document /></el-icon><h2>导入任务</h2></div><el-tag v-if="task" size="small" :type="statusType(task.status)">{{ translateStatus(task.status) }}</el-tag></div>
        <div v-if="!task" class="state-block"><el-empty description="尚未创建导入任务"><template #default><p class="empty-tip">上传后这里会显示后端任务的真实进度和逐文件结果。</p></template></el-empty></div>
        <template v-else>
          <div class="task-summary">
            <div class="task-id"><span>任务编号</span><strong class="mono">#{{ task.id }}</strong></div>
            <el-progress :percentage="progress" :status="task.status === 'FAILED' ? 'exception' : !isRunning && !task.failed ? 'success' : undefined" :stroke-width="9" striped :striped-flow="isRunning" />
            <div class="task-metrics"><div><span>总文件</span><strong>{{ formatNumber(task.total) }}</strong></div><div><span>已处理</span><strong>{{ formatNumber(task.completed) }}</strong></div><div><span>成功</span><strong class="text-success">{{ formatNumber(task.succeeded) }}</strong></div><div><span>失败</span><strong :class="{ 'text-danger': task.failed }">{{ formatNumber(task.failed) }}</strong></div></div>
          </div>
          <div class="task-items">
            <div class="task-items-title"><strong>逐文件处理结果</strong><span>{{ task.items.length }} 条明细</span></div>
            <el-table v-if="task.items.length" :data="task.items" max-height="430">
              <el-table-column label="文件" min-width="210"><template #default="{ row }"><div class="file-name"><el-icon><Document /></el-icon><span>{{ row.original_filename || row.filename || '未命名文件' }}</span></div></template></el-table-column>
              <el-table-column label="状态" width="95"><template #default="{ row }"><el-tag size="small" :type="statusType(row.status)">{{ translateStatus(row.status) }}</el-tag></template></el-table-column>
              <el-table-column label="关联案例 / 错误" min-width="250"><template #default="{ row }"><div v-if="row.error || row.error_message" class="import-item-error"><el-icon><WarningFilled /></el-icon>{{ row.error || row.error_message }}</div><div v-else-if="row.case_id || row.case_no" class="case-link"><el-icon><CircleCheck /></el-icon><span>{{ row.case_no || '已生成案例' }}</span><small v-if="row.case_id" class="mono">ID {{ row.case_id }}</small></div><span v-else class="muted">等待处理结果</span></template></el-table-column>
            </el-table>
            <el-empty v-else description="任务尚未返回文件明细" :image-size="72" />
          </div>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.rule-alert { margin-bottom: 14px; }
.rule-alert :deep(.el-alert__description) { font-size: 12px; line-height: 1.6; }
.import-grid { display: grid; grid-template-columns: minmax(320px, .7fr) minmax(500px, 1.3fr); gap: 15px; align-items: start; }
.word-uploader :deep(.el-upload), .word-uploader :deep(.el-upload-dragger) { width: 100%; }
.word-uploader :deep(.el-upload-dragger) { height: 210px; display: flex; flex-direction: column; align-items: center; justify-content: center; background: #f8fbfc; }
.word-uploader :deep(.el-upload-list__item) { font-size: 12px; }
.upload-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 18px; }
.import-error { margin-top: 12px; }
.task-panel { min-height: 350px; }
.task-summary { padding: 17px; border-bottom: 1px solid #e6edef; }
.task-id { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; color: #829ab1; font-size: 11px; }
.task-id strong { color: #486581; }
.task-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 16px; }
.task-metrics > div { padding: 9px; border-radius: 6px; background: #f5f8fa; }
.task-metrics span { display: block; color: #829ab1; font-size: 10px; }
.task-metrics strong { display: block; margin-top: 5px; color: #243b53; font-size: 18px; }
.task-items { padding: 15px 17px 17px; }
.task-items-title { display: flex; justify-content: space-between; margin-bottom: 11px; color: #334e68; font-size: 12px; }
.task-items-title span { color: #829ab1; font-size: 10px; }
.file-name { display: flex; align-items: center; gap: 7px; color: #334e68; }
.file-name .el-icon { flex-shrink: 0; color: #087f8c; }
.file-name span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.import-item-error, .case-link { display: flex; align-items: flex-start; gap: 5px; font-size: 11px; line-height: 1.5; }
.import-item-error { color: #c0362c; }
.case-link { align-items: center; flex-wrap: wrap; color: #18794e; }
.case-link small { color: #829ab1; }
.empty-tip { margin: 0; color: #9fb3c8; font-size: 11px; }
.error-state { color: #c0362c; }
.library-select { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; color: #334e68; font-size: 12px; }
.library-select > span { color: #486581; font-weight: 600; }
@media (max-width: 1050px) { .import-grid { grid-template-columns: 1fr; } }
@media (max-width: 600px) { .upload-actions { align-items: flex-start; flex-direction: column; } .task-metrics { grid-template-columns: repeat(2, 1fr); } }
</style>
