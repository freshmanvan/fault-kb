<script setup lang="ts">
import { computed } from 'vue'
import { Connection, Refresh, Warning } from '@element-plus/icons-vue'
import { useCapabilityStore } from '@/stores/capabilities'

const props = withDefaults(defineProps<{ compact?: boolean; extraMessage?: string }>(), {
  compact: false,
  extraMessage: '',
})
const store = useCapabilityStore()

const notices = computed(() => {
  const messages = [...(store.data?.messages || [])]
  if (props.extraMessage && !messages.includes(props.extraMessage)) messages.unshift(props.extraMessage)
  if (!store.data) return messages
  if (!store.data.llm && !messages.some((item) => item.includes('语言') || item.includes('LLM'))) {
    messages.push('生成式分析不可用，系统将返回知识库证据，不会编造诊断结论。')
  }
  if (!store.data.vlm && !messages.some((item) => item.includes('图像') || item.includes('VLM'))) {
    messages.push('图像理解不可用，截图仅作为会话附件留存，请完整填写文字现象。')
  }
  if (!store.data.embedding) messages.push('语义向量检索不可用，已降级为关键词匹配，建议补充故障码与设备型号。')
  return messages
})

const showDegraded = computed(() => Boolean(store.data && (store.degraded || notices.value.length)))
</script>

<template>
  <div v-if="store.error || showDegraded" class="capability-alert" :class="{ compact }" data-test="capability-alert">
    <el-alert v-if="store.error" type="error" :closable="false" show-icon>
      <template #title>
        <div class="alert-line">
          <span>能力状态获取失败：{{ store.error }}</span>
          <el-button link type="danger" :icon="Refresh" :loading="store.loading" @click="store.load(true)">重试</el-button>
        </div>
      </template>
    </el-alert>
    <el-alert v-else type="warning" :closable="false" :show-icon="!compact">
      <template #title>
        <div class="alert-title">
          <el-icon><Connection /></el-icon>
          <span>当前检索模式：{{ store.modeLabel }} · 部分能力已降级，请依据原始证据复核结论</span>
        </div>
      </template>
      <template #default>
        <ul v-if="!compact && notices.length" class="notice-list">
          <li v-for="message in notices" :key="message">{{ message }}</li>
        </ul>
      </template>
    </el-alert>
  </div>
</template>

<style scoped>
.capability-alert { margin-bottom: 14px; }
.capability-alert :deep(.el-alert__content) { min-width: 0; flex: 1; }
.alert-line, .alert-title { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.alert-line { justify-content: space-between; }
.alert-title { font-size: 12px; }
.notice-list { margin: 4px 0 0; padding-left: 18px; color: #8a4b08; font-size: 12px; line-height: 1.7; }
.compact { margin-bottom: 10px; }
.compact :deep(.el-alert) { padding: 7px 10px; }
</style>
