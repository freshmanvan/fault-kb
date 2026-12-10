<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ChatDotSquare, Clock, Download, MagicStick, Plus, Refresh } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { downloadBlob, inspectionApi } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type { InspectionMessage, InspectionSession } from '@/api/types'
import { formatDate } from '@/utils/format'
import { wait } from '@/utils/polling'

const greeting = 'HI，我是东区智能点检数字员工，随时随地帮您干活。请告诉我需要生成的点检文件，例如“请你根据防静电的操作标准帮我生成一份 Word 版本的点检文件”。'
const sessions = ref<InspectionSession[]>([])
const session = ref<InspectionSession | null>(null)
const inputText = ref('')
const submitting = ref(false)
const analyzing = ref(false)
const error = ref('')
const selectedMessageId = ref<number | string | null>(null)
let activeRun = 0

const messages = computed(() => {
  const list = Array.isArray(session.value?.messages) ? session.value.messages : []
  return [...list].sort((a, b) => a.turn_no - b.turn_no || (a.role === b.role ? 0 : a.role === 'USER' ? -1 : 1))
})
const selectedMessage = computed<InspectionMessage | null>(() => (
  messages.value.find((item) => item.role === 'ASSISTANT' && String(item.id) === String(selectedMessageId.value)) || null
))
const output = computed(() => selectedMessage.value?.result || null)

function resetState() {
  activeRun += 1
  session.value = null
  selectedMessageId.value = null
  inputText.value = ''
  submitting.value = false
  analyzing.value = false
  error.value = ''
}

async function loadSessions() {
  try {
    sessions.value = await inspectionApi.list()
  } catch {
    sessions.value = []
  }
}

async function openSession(item: InspectionSession) {
  activeRun += 1
  error.value = ''
  session.value = await inspectionApi.get(item.id)
  selectedMessageId.value = messages.value.filter((message) => message.role === 'ASSISTANT').slice(-1)[0]?.id ?? null
  await ensureCompleted(activeRun)
}

async function startGeneration() {
  const text = inputText.value.trim()
  if (!text || submitting.value || analyzing.value) return
  const run = ++activeRun
  submitting.value = true
  analyzing.value = true
  error.value = ''
  session.value = null
  selectedMessageId.value = null
  try {
    session.value = await inspectionApi.create(text)
    inputText.value = ''
    await pollSession(run)
    await loadSessions()
  } catch (err) {
    if (run === activeRun) error.value = getApiErrorMessage(err)
  } finally {
    if (run === activeRun) { submitting.value = false; analyzing.value = false }
  }
}

async function submitFollowUp() {
  const text = inputText.value.trim()
  if (!session.value || !text || submitting.value || analyzing.value) return
  const run = ++activeRun
  submitting.value = true
  analyzing.value = true
  error.value = ''
  try {
    await inspectionApi.followUp(session.value.id, text)
    inputText.value = ''
    await pollSession(run)
    await loadSessions()
  } catch (err) {
    if (run === activeRun) error.value = getApiErrorMessage(err)
  } finally {
    if (run === activeRun) { submitting.value = false; analyzing.value = false }
  }
}

async function pollSession(run = activeRun) {
  if (!session.value) return
  let current = await inspectionApi.get(session.value.id)
  if (run !== activeRun) return
  session.value = current
  while (['CREATED', 'ANALYZING', 'PENDING'].includes(String(current.status).toUpperCase())) {
    await wait(1800)
    current = await inspectionApi.get(session.value.id)
    if (run !== activeRun) return
    session.value = current
  }
  selectLatest()
  if (String(current.status).toUpperCase() === 'FAILED') {
    const last = messages.value.filter((item) => item.role === 'ASSISTANT').slice(-1)[0]
    error.value = last?.content || '点检文件生成失败'
  }
}

async function ensureCompleted(run: number) {
  if (['CREATED', 'ANALYZING', 'PENDING'].includes(String(session.value?.status).toUpperCase())) {
    analyzing.value = true
    try { await pollSession(run) } finally { if (run === activeRun) analyzing.value = false }
  }
}

function selectLatest() {
  const assistants = messages.value.filter((item) => item.role === 'ASSISTANT')
  selectedMessageId.value = assistants[assistants.length - 1]?.id ?? null
}

function selectMessage(item: InspectionMessage) {
  if (item.role === 'ASSISTANT') selectedMessageId.value = item.id
}

async function downloadFile() {
  const file = output.value?.file
  if (!file) return
  try {
    await downloadBlob(file.download_url, file.filename)
  } catch (err) {
    ElMessage.error(getApiErrorMessage(err))
  }
}

function startNew() {
  resetState()
}

onMounted(async () => {
  await loadSessions()
  if (sessions.value.length) await openSession(sessions.value[0])
})
onBeforeUnmount(() => { activeRun += 1 })
</script>

<template>
  <div class="page inspection-page">
    <div class="page-header">
      <div>
        <span class="eyebrow">INTELLIGENT INSPECTION</span>
        <h1>智能点检</h1>
        <p>对话式检索知识库，生成可下载的 Word 点检文件；无依据或模型未配置时不会编造。</p>
      </div>
      <div class="header-actions">
        <el-button :icon="Plus" @click="startNew">新建对话</el-button>
        <el-button :icon="Refresh" :loading="analyzing" @click="loadSessions">刷新历史</el-button>
      </div>
    </div>

    <el-alert v-if="error" type="error" :closable="false" show-icon :title="error" class="page-error" />

    <div class="inspection-grid">
      <aside class="panel history-panel">
        <div class="panel-header"><div class="panel-title"><el-icon><Clock /></el-icon><h2>历史记录</h2></div></div>
        <div class="history-list">
          <button
            v-for="item in sessions"
            :key="item.id"
            class="history-item"
            :class="{ active: String(session?.id) === String(item.id) }"
            @click="openSession(item)"
          >
            <strong>{{ item.title }}</strong>
            <span>{{ formatDate(item.created_at) }}</span>
          </button>
          <el-empty v-if="!sessions.length" description="暂无历史" :image-size="64" />
        </div>
      </aside>

      <section class="panel chat-panel">
        <div class="panel-header">
          <div class="panel-title"><el-icon><MagicStick /></el-icon><h2>数字员工</h2></div>
          <el-tag v-if="analyzing" size="small" type="warning">生成中</el-tag>
        </div>
        <div class="chat-body">
          <div class="bubble assistant">{{ greeting }}</div>
          <template v-for="message in messages" :key="message.id">
            <div class="bubble" :class="message.role === 'USER' ? 'user' : 'assistant'" @click="selectMessage(message)">
              <div class="bubble-meta">
                <span>{{ message.role === 'USER' ? '我' : '智能点检' }}</span>
                <small>第 {{ message.turn_no }} 轮</small>
              </div>
              <p>{{ message.content }}</p>
            </div>
          </template>
          <div v-if="analyzing" class="bubble assistant"><p class="typing">正在检索知识并生成 Word 点检文件…</p></div>
        </div>
        <div class="chat-input">
          <el-input
            v-model="inputText"
            type="textarea"
            :rows="2"
            resize="none"
            placeholder="描述需要生成的点检文件，可继续补充要求…"
            @keydown.enter.exact.prevent="session ? submitFollowUp() : startGeneration()"
          />
          <el-button
            type="primary"
            :icon="ChatDotSquare"
            :loading="submitting || analyzing"
            :disabled="!inputText.trim()"
            @click="session ? submitFollowUp() : startGeneration()"
          >{{ session ? '继续生成' : '生成点检文件' }}</el-button>
        </div>
      </section>

      <aside class="panel output-panel">
        <div class="panel-header"><div class="panel-title"><el-icon><Download /></el-icon><h2>输出</h2></div></div>
        <div v-if="output" class="output-body">
          <div class="output-card">
            <div class="file-icon">W</div>
            <div class="file-info">
              <strong>{{ output.file?.filename || output.title }}</strong>
              <span>{{ output.title }}</span>
            </div>
            <el-button type="primary" size="small" :icon="Download" @click="downloadFile">下载</el-button>
          </div>
          <p v-if="output.scope" class="output-scope">适用范围：{{ output.scope }}</p>
          <el-table v-if="output.items?.length" :data="output.items" size="small" max-height="340">
            <el-table-column label="点检项目" prop="item" min-width="110" />
            <el-table-column label="标准" prop="standard" min-width="140" show-overflow-tooltip />
            <el-table-column label="方法" prop="method" min-width="110" show-overflow-tooltip />
            <el-table-column label="频次" prop="frequency" width="80" />
          </el-table>
          <div v-if="output.references?.length" class="reference-list">
            <h4>引用来源</h4>
            <span v-for="(item, index) in output.references" :key="index">
              {{ item.title }} · {{ item.section_title }}
            </span>
          </div>
        </div>
        <div v-else class="state-block">
          <el-empty description="生成完成后在这里下载 Word 文件" :image-size="72" />
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.page-error { margin-bottom: 12px; }
.header-actions { display: flex; gap: 10px; }
.inspection-grid { display: grid; grid-template-columns: 230px minmax(420px, 1.5fr) minmax(320px, 1fr); gap: 14px; align-items: start; }
.history-list { max-height: 640px; overflow: auto; padding: 8px; }
.history-item { width: 100%; display: flex; flex-direction: column; gap: 4px; padding: 9px 10px; border: 1px solid transparent; border-radius: 6px; background: transparent; text-align: left; cursor: pointer; }
.history-item:hover { background: #f3f8f9; }
.history-item.active { border-color: #9fd9dd; background: #edf7f7; }
.history-item strong { overflow: hidden; color: #334e68; font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }
.history-item span { color: #9fb3c8; font-size: 10px; }
.chat-panel { display: flex; flex-direction: column; min-height: 680px; }
.chat-body { flex: 1; display: flex; flex-direction: column; gap: 10px; padding: 14px; overflow: auto; max-height: 540px; }
.bubble { max-width: 88%; padding: 10px 12px; border-radius: 9px; font-size: 12px; line-height: 1.6; white-space: pre-wrap; }
.bubble.assistant { align-self: flex-start; color: #334e68; background: #f4f8fa; border: 1px solid #e6edef; }
.bubble.user { align-self: flex-end; color: #fff; background: #087f8c; cursor: default; }
.bubble-meta { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 4px; font-size: 10px; opacity: .78; }
.bubble p { margin: 0; }
.typing { color: #829ab1; }
.chat-input { display: flex; align-items: flex-end; gap: 9px; padding: 12px; border-top: 1px solid #e6edef; }
.output-panel { min-height: 320px; }
.output-body { padding: 14px; }
.output-card { display: flex; align-items: center; gap: 10px; padding: 12px; border: 1px solid #d9e2ec; border-radius: 8px; background: #fbfdfd; }
.file-icon { width: 38px; height: 38px; display: grid; place-items: center; border-radius: 7px; color: #fff; background: #185abd; font-weight: 700; }
.file-info { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 3px; }
.file-info strong { overflow: hidden; color: #243b53; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }
.file-info span { color: #829ab1; font-size: 10px; }
.output-scope { margin: 12px 0; color: #627d98; font-size: 11px; line-height: 1.6; }
.reference-list { margin-top: 12px; padding-top: 10px; border-top: 1px dashed #d9e2ec; display: flex; flex-direction: column; gap: 5px; }
.reference-list h4 { margin: 0 0 3px; color: #334e68; font-size: 11px; }
.reference-list span { color: #627d98; font-size: 10px; line-height: 1.5; }
@media (max-width: 1150px) {
  .inspection-grid { grid-template-columns: 200px 1fr; }
  .output-panel { grid-column: 1 / -1; }
}
@media (max-width: 780px) {
  .inspection-grid { grid-template-columns: 1fr; }
  .history-panel { display: none; }
  .output-panel { grid-column: auto; }
}
</style>
