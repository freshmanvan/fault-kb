<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Download, Refresh, Search, Tickets, Upload } from '@element-plus/icons-vue'
import { ElMessage, type UploadFile } from 'element-plus'
import { downloadBlob, fetchBlob, jobStandardsApi } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type { JobStandard } from '@/api/types'
import { formatDate, statusType, translateStatus } from '@/utils/format'

const query = ref('')
const items = ref<JobStandard[]>([])
const loading = ref(false)
const uploading = ref(false)
const error = ref('')
const previewVisible = ref(false)
const previewUrl = ref('')
const previewTitle = ref('')

async function loadItems() {
  loading.value = true
  error.value = ''
  try {
    items.value = await jobStandardsApi.list(query.value.trim())
  } catch (err) {
    error.value = getApiErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function handleUpload(file: UploadFile) {
  if (!file.raw) return
  uploading.value = true
  error.value = ''
  try {
    await jobStandardsApi.upload(file.raw)
    ElMessage.success('文件已上传')
    await loadItems()
  } catch (err) {
    error.value = getApiErrorMessage(err)
  } finally {
    uploading.value = false
  }
}

async function openPreview(item: JobStandard) {
  try {
    const blob = await fetchBlob(item.preview_url)
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = URL.createObjectURL(blob)
    previewTitle.value = item.title
    previewVisible.value = true
  } catch (err) {
    ElMessage.error(getApiErrorMessage(err))
  }
}

async function download(item: JobStandard) {
  try {
    await downloadBlob(item.download_url, item.original_filename || item.title)
  } catch (err) {
    ElMessage.error(getApiErrorMessage(err))
  }
}

function closePreview() {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
}

onMounted(loadItems)
onBeforeUnmount(closePreview)
</script>

<template>
  <div class="page job-page">
    <div class="page-header">
      <div>
        <span class="eyebrow">JOB STANDARD</span>
        <h1>岗位标准化</h1>
        <p>上传和查询岗位标准文件，支持 Word、PDF、Excel 在线预览与原文件下载。</p>
      </div>
      <div class="header-actions">
        <el-button :icon="Refresh" :loading="loading" @click="loadItems">刷新</el-button>
        <el-upload :show-file-list="false" :auto-upload="false" accept=".docx,.pdf,.xls,.xlsx" :on-change="handleUpload">
          <el-button type="primary" :icon="Upload" :loading="uploading">导入文件</el-button>
        </el-upload>
      </div>
    </div>

    <div class="search-bar">
      <el-input v-model="query" placeholder="按文件名模糊搜索" clearable @keyup.enter="loadItems">
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>
      <el-button type="primary" :icon="Search" :loading="loading" @click="loadItems">搜索</el-button>
    </div>

    <el-alert v-if="error" type="error" :closable="false" show-icon :title="error" class="page-error" />

    <section class="panel">
      <div class="panel-header">
        <div class="panel-title"><el-icon><Tickets /></el-icon><h2>标准文件</h2></div>
        <span class="muted">{{ items.length }} 条</span>
      </div>
      <div v-loading="loading" class="file-list">
        <div v-for="item in items" :key="item.id" class="file-row">
          <div class="file-main">
            <strong>{{ item.title }}</strong>
            <span>{{ item.original_filename }}</span>
          </div>
          <el-tag size="small" :type="statusType(item.status)">{{ translateStatus(item.status) }}</el-tag>
          <span class="file-time">{{ formatDate(item.created_at) }}</span>
          <div class="file-actions">
            <el-button size="small" @click="openPreview(item)">打开</el-button>
            <el-button size="small" :icon="Download" @click="download(item)">下载</el-button>
          </div>
        </div>
        <el-empty v-if="!items.length && !loading" description="暂无岗位标准文件" :image-size="80" />
      </div>
    </section>

    <el-dialog v-model="previewVisible" :title="previewTitle" width="80%" top="5vh" destroy-on-close @closed="closePreview">
      <iframe v-if="previewUrl" :src="previewUrl" class="preview-frame" title="标准文件预览" />
    </el-dialog>
  </div>
</template>

<style scoped>
.search-bar { display: flex; gap: 10px; margin-bottom: 14px; max-width: 620px; }
.page-error { margin-bottom: 12px; }
.header-actions { display: flex; align-items: center; gap: 10px; }
.file-list { padding: 8px 12px 14px; }
.file-row { display: grid; grid-template-columns: minmax(260px, 1.4fr) 90px 150px 170px; align-items: center; gap: 12px; padding: 12px 8px; border-bottom: 1px solid #edf2f4; }
.file-main { min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.file-main strong { color: #243b53; font-size: 13px; }
.file-main span { overflow: hidden; color: #829ab1; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }
.file-time { color: #627d98; font-size: 11px; }
.file-actions { display: flex; justify-content: flex-end; gap: 6px; }
.preview-frame { width: 100%; height: 72vh; border: 1px solid #dce5ea; border-radius: 6px; background: #fff; }
@media (max-width: 900px) {
  .file-row { grid-template-columns: 1fr auto; }
  .file-time { display: none; }
  .file-actions { grid-column: 1 / -1; justify-content: flex-start; }
}
</style>
