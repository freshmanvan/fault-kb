<script setup lang="ts">
import { WarningFilled } from '@element-plus/icons-vue'
import type { CaseStep } from '@/api/types'
import { riskType } from '@/utils/format'

defineProps<{ steps: CaseStep[]; emptyText?: string }>()
</script>

<template>
  <div v-if="steps?.length" class="case-steps">
    <div v-for="(step, index) in steps" :key="`${step.sequence}-${index}`" class="step-item">
      <div class="step-rail">
        <span class="step-number">{{ step.sequence || index + 1 }}</span>
        <span v-if="index < steps.length - 1" class="step-line" />
      </div>
      <div class="step-content">
        <div class="step-heading">
          <strong>操作步骤</strong>
          <el-tag size="small" effect="plain" :type="riskType(step.risk_level)">
            {{ step.risk_level || '未定级' }}
          </el-tag>
          <span v-if="step.risk_level === 'S3'" class="risk-copy"><el-icon><WarningFilled /></el-icon>高风险，须由授权人员执行</span>
          <span v-else-if="step.risk_level === 'S2'" class="risk-copy warning">需采取防护并复核设备状态</span>
        </div>
        <p class="step-action wrap-text">{{ step.action || '未记录操作内容' }}</p>
        <div v-if="step.expected" class="step-expected"><span>预期结果</span>{{ step.expected }}</div>
      </div>
    </div>
  </div>
  <el-empty v-else :description="emptyText || '暂无有序处置步骤'" :image-size="72" />
</template>

<style scoped>
.case-steps { display: flex; flex-direction: column; }
.step-item { display: grid; grid-template-columns: 34px minmax(0, 1fr); gap: 10px; }
.step-rail { display: flex; align-items: center; flex-direction: column; }
.step-number { flex: 0 0 28px; width: 28px; height: 28px; display: grid; place-items: center; border-radius: 50%; background: #e8f5f5; border: 1px solid #b8dadd; color: #087f8c; font: 700 12px Consolas, monospace; }
.step-line { width: 1px; min-height: 26px; flex: 1; background: #d7e5e8; }
.step-content { padding: 2px 0 18px; min-width: 0; }
.step-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; color: #334e68; font-size: 12px; }
.step-action { margin: 8px 0 7px; color: #172b3a; font-size: 14px; line-height: 1.65; }
.step-expected { padding: 8px 10px; border-left: 2px solid #82c8ce; background: #f4f9fa; color: #627d98; font-size: 12px; line-height: 1.6; }
.step-expected span { margin-right: 10px; color: #087f8c; font-weight: 700; }
.risk-copy { display: inline-flex; align-items: center; gap: 3px; color: #c0362c; font-size: 11px; }
.risk-copy.warning { color: #b25e09; }
</style>
