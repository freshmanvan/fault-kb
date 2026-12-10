<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Collection, Download, Refresh, Reading, Search } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { downloadBlob, knowledgeApi } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type { KnowledgeDocument, KnowledgeHit, KnowledgeSection, LibraryType } from '@/api/types'
import { formatDate, statusType, translateStatus } from '@/utils/format'

const route = useRoute()
const libraryType = computed(() => (route.meta.libraryType as LibraryType) || 'PRODUCT')
const isQuality = computed(() => libraryType.value === 'QUALITY')
const pageTitle = computed(() => (isQuality.value ? '质量历史库' : '产品知识库'))
const pageHint = computed(() => (
  isQuality.value
    ? '按文档标题日期归档的质量历史记录，支持文件名、章节与正文模糊查找。'
    : '按 Word 标题层级组织的产品知识长文档，支持章节定位与模糊查找。'
))

const query = ref('')
const documents = ref<KnowledgeDocument[]>([])
const hits = ref<KnowledgeHit[]>([])
const detail = ref<KnowledgeDocument | null>(null)
const loading = ref(false)
const detailLoading = ref(false)
const error = ref('')

const textChunks = computed(() => (detail.value?.chunks || []).filter((chunk) => chunk.chunk_type === 'TEXT'))
const sectionList = computed(() => flattenSections(detail.value?.sections || []))

function flattenSections(nodes: KnowledgeSection[], result: KnowledgeSection[] = []) {
  for (const node of nodes) {
    result.push(node)
    flattenSections(node.children || [], result)
  }
  return result
}
function docDate(item: KnowledgeDocument) {
  return item.doc_date || item.created_at
}
function docStatus(item: KnowledgeDocument) {
  return translateStatus(item.status)
}

async function loadDocuments() {
  loading.value = true
  error.value = ''
  try {
    documents.value = await knowledgeApi.list({ library_type: libraryType.value, query: query.value.trim() })
    if (detail.value && !documents.value.some((item) => String(item.id) === String(detail.value?.id))) {
      detail.value = null
    }
    if (!detail.value && documents.value.length) await openDocument(documents.value[0])
  } catch (err) {
    error.value = getApiErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function search() {
  hits.value = []
  await loadDocuments()
  const keyword = query.value.trim()
  if (!keyword) return
  try {
    hits.value = await knowledgeApi.search(keyword, libraryType.value)
  } catch {
    hits.value = []
  }
}

async function openDocument(item: KnowledgeDocument) {
  detailLoading.value = true
  error.value = ''
  try {
    detail.value = await knowledgeApi.get(item.id)
  } catch (err) {
    error.value = getApiErrorMessage(err)
  } finally {
    detailLoading.value = false
  }
}

async function openHit(hit: KnowledgeHit) {
  const target = documents.value.find((item) => String(item.id) === String(hit.document_id))
  await openDocument(target || { id: hit.document_id } as KnowledgeDocument)
  const element = window.document.getElementById(`chunk-${hit.source_locator.replace(/[^a-zA-Z0-9_-]/g, '-')}`)
  element?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function scrollToSection(section: KnowledgeSection) {
  const element = window.document.getElementById(`section-${section.id}`)
  element?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

async function downloadDocument() {
  if (!detail.value) return
  try {
    await downloadBlob(detail.value.download_url, detail.value.filename || `${detail.value.title}.docx`)
  } catch (err) {
    ElMessage.error(getApiErrorMessage(err))
  }
}

onMounted(loadDocuments)
watch(libraryType, () => {
  query.value = ''
  hits.value = []
  detail.value = null
  loadDocuments()
})
</script>

<template>
  <div class="page knowledge-page">
    <div class="page-header">
      <div>
        <span class="eyebrow">KNOWLEDGE LIBRARY</span>
        <h1>{{ pageTitle }}</h1>
        <p>{{ pageHint }}</p>
      </div>
      <div class="header-actions">
        <el-button :icon="Refresh" :loading="loading" @click="loadDocuments">刷新</el-button>
      </div>
    </div>

    <div class="search-bar">
      <el-input v-model="query" :placeholder="isQuality ? '搜索日期、标题或正文关键词' : '搜索章节标题或正文关键词'" clearable @keyup.enter="search">
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>
      <el-button type="primary" :icon="Search" :loading="loading" @click="search">搜索</el-button>
    </div>

    <el-alert v-if="error" type="error" :closable="false" show-icon :title="error" class="page-error" />

    <div class="knowledge-grid">
      <section class="panel list-panel">
        <div class="panel-header">
          <div class="panel-title">
            <el-icon><Collection v-if="isQuality" /><Reading v-else /></el-icon>
            <h2>{{ isQuality ? '历史记录' : '文档列表' }}</h2>
          </div>
          <span class="muted">{{ documents.length }} 条</span>
        </div>
        <div v-loading="loading" class="list-body">
          <button
            v-for="item in documents"
            :key="item.id"
            class="doc-item"
            :class="{ active: String(detail?.id) === String(item.id) }"
            @click="openDocument(item)"
          >
            <span class="doc-date" v-if="isQuality">{{ formatDate(docDate(item), false) }}</span>
            <span class="doc-title">{{ item.title }}</span>
            <span class="doc-meta">
              <el-tag size="small" :type="statusType(item.status)">{{ docStatus(item) }}</el-tag>
              <small>{{ item.filename }}</small>
            </span>
          </button>
          <el-empty v-if="!documents.length && !loading" description="暂无可见文档" :image-size="70" />
        </div>
      </section>

      <section class="panel view-panel">
        <div class="panel-header">
          <div class="panel-title">
            <el-icon><Reading /></el-icon>
            <h2>{{ detail?.title || '文档内容' }}</h2>
          </div>
          <el-button v-if="detail" size="small" :icon="Download" @click="downloadDocument">下载原文件</el-button>
        </div>
        <div v-if="!detail" class="state-block"><el-empty description="选择左侧文档查看内容" /></div>
        <div v-else v-loading="detailLoading" class="detail-body">
          <div class="doc-summary">
            <span>{{ detail.filename }}</span>
            <span>{{ formatDate(docDate(detail)) }}</span>
            <el-tag size="small" :type="statusType(detail.status)">{{ docStatus(detail) }}</el-tag>
          </div>
          <div v-if="sectionList.length" class="section-nav">
            <button
              v-for="section in sectionList"
              :key="section.id"
              :style="{ paddingLeft: `${(section.level - 1) * 12 + 8}px` }"
              @click="scrollToSection(section)"
            >{{ section.title }}</button>
          </div>
          <article class="doc-content">
            <template v-for="chunk in textChunks" :key="chunk.id">
              <h3
                v-if="chunk.heading_level"
                :id="`section-${chunk.id}`"
                :class="`heading-${chunk.heading_level}`"
              >{{ chunk.content }}</h3>
              <p v-else :id="`chunk-${chunk.source_locator.replace(/[^a-zA-Z0-9_-]/g, '-')}`">{{ chunk.content }}</p>
            </template>
            <el-empty v-if="!textChunks.length" description="该文档暂无可展示正文" :image-size="70" />
          </article>
          <div v-if="hits.length" class="hit-list">
            <h4>命中片段</h4>
            <button v-for="(hit, index) in hits" :key="`${hit.document_id}-${index}`" @click="openHit(hit)">
              <strong>{{ hit.section_title }}</strong>
              <span>{{ hit.snippet }}</span>
            </button>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.search-bar { display: flex; gap: 10px; margin-bottom: 14px; max-width: 680px; }
.page-error { margin-bottom: 12px; }
.knowledge-grid { display: grid; grid-template-columns: minmax(260px, .75fr) minmax(480px, 1.6fr); gap: 15px; align-items: start; }
.list-body { max-height: 640px; overflow: auto; padding: 8px; }
.doc-item { width: 100%; display: flex; flex-direction: column; align-items: flex-start; gap: 6px; padding: 11px 12px; border: 1px solid transparent; border-radius: 7px; background: transparent; text-align: left; cursor: pointer; }
.doc-item:hover { background: #f3f8f9; }
.doc-item.active { border-color: #9fd9dd; background: #edf7f7; }
.doc-date { color: #087f8c; font-size: 11px; font-weight: 650; }
.doc-title { color: #243b53; font-size: 13px; line-height: 1.4; }
.doc-meta { display: flex; align-items: center; gap: 8px; max-width: 100%; }
.doc-meta small { overflow: hidden; color: #829ab1; font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }
.detail-body { padding: 16px 18px 22px; max-height: 680px; overflow: auto; }
.doc-summary { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding-bottom: 12px; margin-bottom: 12px; border-bottom: 1px solid #e6edef; color: #627d98; font-size: 11px; }
.section-nav { display: flex; flex-direction: column; gap: 2px; padding: 10px; margin-bottom: 14px; border-radius: 7px; background: #f6fafb; }
.section-nav button { border: 0; background: transparent; color: #486581; font-size: 12px; text-align: left; cursor: pointer; padding: 4px 8px; border-radius: 4px; }
.section-nav button:hover { color: #087f8c; background: #e8f4f5; }
.doc-content { color: #334e68; font-size: 13px; line-height: 1.8; }
.doc-content p { margin: 0 0 10px; white-space: pre-wrap; }
.doc-content h3 { margin: 18px 0 8px; color: #102a43; }
.doc-content .heading-1 { font-size: 20px; }
.doc-content .heading-2 { font-size: 17px; }
.doc-content .heading-3 { font-size: 15px; }
.hit-list { margin-top: 20px; padding-top: 14px; border-top: 1px dashed #d9e2ec; }
.hit-list h4 { margin: 0 0 8px; color: #334e68; font-size: 12px; }
.hit-list button { width: 100%; display: flex; flex-direction: column; gap: 4px; padding: 8px; margin-bottom: 6px; border: 1px solid #e6edef; border-radius: 6px; background: #fbfdfd; text-align: left; cursor: pointer; }
.hit-list button:hover { border-color: #9fd9dd; }
.hit-list strong { color: #087f8c; font-size: 12px; }
.hit-list span { color: #627d98; font-size: 11px; line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
@media (max-width: 1050px) { .knowledge-grid { grid-template-columns: 1fr; } }
</style>
