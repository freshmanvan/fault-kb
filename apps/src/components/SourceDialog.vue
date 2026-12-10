<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Document, Refresh } from '@element-plus/icons-vue'
import { getDocument } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type { DocumentDetail } from '@/api/types'

const props = defineProps<{
  modelValue: boolean
  documentId?: number | string | null
  locator?: string
  title?: string
}>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const loading = ref(false)
const error = ref('')
const document = ref<DocumentDetail | null>(null)
const visible = computed({ get: () => props.modelValue, set: (value) => emit('update:modelValue', value) })
const metadataEntries = computed(() => Object.entries(document.value?.metadata || {}).filter(([key]) => !['chunks', 'content'].includes(key)))

async function load() {
  if (!props.documentId) {
    error.value = '该来源缺少文档编号，无法读取原文'
    return
  }
  loading.value = true
  error.value = ''
  try {
    document.value = await getDocument(props.documentId)
  } catch (err) {
    error.value = getApiErrorMessage(err)
    document.value = null
  } finally {
    loading.value = false
  }
}

watch(() => [props.modelValue, props.documentId] as const, ([isVisible]) => {
  if (isVisible) {
    document.value = null
    error.value = ''
    load()
  }
})
</script>

<template>
  <el-dialog v-model="visible" width="760px" destroy-on-close class="source-dialog">
    <template #header>
      <div class="source-header">
        <span class="source-icon"><el-icon><Document /></el-icon></span>
        <div><strong>来源原文定位</strong><p>{{ title || document?.title || document?.filename || `文档 #${documentId || '—'}` }}</p></div>
      </div>
    </template>
    <div v-if="locator" class="locator-box"><span>引用位置</span><strong>{{ locator }}</strong></div>
    <div v-if="loading" v-loading="loading" class="source-loading">正在读取文档及分块内容…</div>
    <div v-else-if="error" class="error-state">
      <p>{{ error }}</p>
      <el-button size="small" :icon="Refresh" @click="load">重新加载</el-button>
    </div>
    <template v-else-if="document">
      <div v-if="metadataEntries.length" class="metadata-grid">
        <div v-for="([key, value]) in metadataEntries" :key="key" class="metadata-item">
          <span>{{ key }}</span><strong>{{ typeof value === 'object' ? JSON.stringify(value) : value }}</strong>
        </div>
      </div>
      <div v-if="document.chunks.length" class="chunk-list">
        <article v-for="(chunk, index) in document.chunks" :key="String(chunk.id || index)" class="chunk-item" :class="{ highlighted: locator && (chunk.locator === locator || chunk.source_locator === locator) }">
          <div class="chunk-meta"><span>分块 {{ chunk.sequence ?? index + 1 }}</span><span>{{ chunk.locator || chunk.source_locator || '未提供页码定位' }}</span></div>
          <p class="wrap-text">{{ chunk.content || chunk.text || '该分块无可显示文本' }}</p>
        </article>
      </div>
      <el-empty v-else description="文档已读取，但没有可显示的分块内容" :image-size="80" />
    </template>
    <el-empty v-else description="暂无可显示的来源内容" :image-size="80" />
  </el-dialog>
</template>

<style scoped>
.source-header { display: flex; align-items: center; gap: 10px; padding-right: 24px; }
.source-header strong { color: #102a43; font-size: 16px; }
.source-header p { margin: 4px 0 0; color: #829ab1; font-size: 12px; font-weight: 400; }
.source-icon { width: 34px; height: 34px; display: grid; place-items: center; color: #087f8c; background: #e8f5f5; border-radius: 8px; font-size: 18px; }
.locator-box { display: flex; gap: 10px; margin-bottom: 13px; padding: 10px 12px; border: 1px solid #f0d4a9; background: #fffaf0; border-radius: 6px; font-size: 12px; }
.locator-box span { color: #9a6214; flex-shrink: 0; }
.locator-box strong { color: #72410c; word-break: break-all; }
.source-loading { min-height: 180px; display: grid; place-items: center; color: #829ab1; font-size: 13px; }
.metadata-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-bottom: 14px; }
.metadata-item { min-width: 0; padding: 8px 10px; background: #f5f8fa; border-radius: 5px; }
.metadata-item span { display: block; color: #829ab1; font-size: 11px; }
.metadata-item strong { display: block; margin-top: 3px; color: #486581; font-size: 12px; word-break: break-word; }
.chunk-list { max-height: 48vh; overflow: auto; display: flex; flex-direction: column; gap: 9px; padding-right: 3px; }
.chunk-item { padding: 12px; border: 1px solid #e2e8ee; border-radius: 7px; }
.chunk-item.highlighted { border-color: #d39b3d; background: #fffaf0; }
.chunk-meta { display: flex; justify-content: space-between; gap: 10px; color: #087f8c; font-size: 11px; font-weight: 700; }
.chunk-item p { margin: 8px 0 0; color: #334e68; font-size: 13px; line-height: 1.75; }
@media (max-width: 600px) { .metadata-grid { grid-template-columns: 1fr; } }
</style>
