<script setup lang="ts">
import { ref } from 'vue'
import { Plus } from '@element-plus/icons-vue'

const props = withDefaults(defineProps<{ modelValue: string[]; placeholder?: string }>(), { placeholder: '输入后按回车添加' })
const emit = defineEmits<{ 'update:modelValue': [value: string[]] }>()
const input = ref('')

function add() {
  const value = input.value.trim()
  if (!value) return
  if (!props.modelValue.includes(value)) emit('update:modelValue', [...props.modelValue, value])
  input.value = ''
}
function remove(index: number) {
  emit('update:modelValue', props.modelValue.filter((_, itemIndex) => itemIndex !== index))
}
</script>

<template>
  <div class="string-list-editor">
    <div v-if="modelValue.length" class="list-tags">
      <el-tag v-for="(item, index) in modelValue" :key="`${item}-${index}`" closable @close="remove(index)">{{ item }}</el-tag>
    </div>
    <div class="list-input"><el-input v-model="input" :placeholder="placeholder" clearable @keyup.enter.prevent="add" /><el-button :icon="Plus" @click="add">添加</el-button></div>
  </div>
</template>

<style scoped>
.string-list-editor { width: 100%; padding: 8px; border: 1px solid #dcdfe6; border-radius: 5px; background: #fff; }
.string-list-editor:focus-within { border-color: #087f8c; }
.list-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.list-input { display: flex; gap: 7px; }
.list-input :deep(.el-input__wrapper) { box-shadow: none; background: #f6f8fa; }
</style>
