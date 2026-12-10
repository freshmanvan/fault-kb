<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Check, DataAnalysis, Key, Lock, Search, User } from '@element-plus/icons-vue'
import type { FormInstance, FormRules } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { getApiErrorMessage } from '@/api/client'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const formRef = ref<FormInstance>()
const error = ref('')
const form = reactive({ username: '', password: '' })
const rules: FormRules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

function fillAccount(role: 'employee' | 'manager') {
  form.username = role
  form.password = role === 'manager' ? 'Manager123!' : 'Employee123!'
  error.value = ''
}

async function submit() {
  if (!await formRef.value?.validate().catch(() => false)) return
  error.value = ''
  try {
    const user = await auth.login(form.username, form.password)
    const redirect = typeof route.query.redirect === 'string' && route.query.redirect.startsWith('/') ? route.query.redirect : ''
    await router.replace(redirect || (user.role === 'manager' ? '/dashboard' : '/diagnosis'))
  } catch (err) {
    error.value = getApiErrorMessage(err)
  }
}
</script>

<template>
  <div class="login-page">
    <section class="brand-section">
      <div class="industrial-grid" />
      <div class="brand-content">
        <div class="login-brand">
          <span class="login-logo"><el-icon><DataAnalysis /></el-icon></span>
          <div><strong>商测智诊</strong><span>SHANGCE INTELLIGENT DIAGNOSIS</span></div>
        </div>
        <div class="brand-statement">
          <div class="statement-kicker"><span />工业知识 · 安全闭环</div>
          <h1>让每一次故障处置<br />都有<span>证据可循</span></h1>
          <p>面向工业现场的故障知识库工作台，连接诊断、验证与知识沉淀，保留每个结论的来源与风险边界。</p>
        </div>
        <div class="feature-list">
          <div><span><el-icon><Search /></el-icon></span><div><strong>证据优先</strong><p>检索相似案例，清晰标注证据回答与 AI 辅助模式</p></div></div>
          <div><span><el-icon><Key /></el-icon></span><div><strong>风险受控</strong><p>S1 / S2 / S3 风险分级，高风险操作必须技术确认</p></div></div>
          <div><span><el-icon><Check /></el-icon></span><div><strong>现场验证</strong><p>实际处理反馈进入审核闭环，验证后沉淀为知识</p></div></div>
        </div>
      </div>
      <div class="brand-footer">KNOWLEDGE-DRIVEN · TRACEABLE · RELIABLE</div>
    </section>

    <main class="login-section">
      <div class="login-box">
        <div class="mobile-login-brand"><el-icon><DataAnalysis /></el-icon><strong>商测智诊</strong></div>
        <div class="login-heading"><span class="eyebrow">WORKBENCH ACCESS</span><h2>登录工作台</h2><p>使用企业账号进入工业故障诊断系统</p></div>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="login-error" />
        <el-form ref="formRef" :model="form" :rules="rules" size="large" label-position="top" @keyup.enter="submit">
          <el-form-item label="账号" prop="username">
            <el-input v-model.trim="form.username" :prefix-icon="User" placeholder="请输入账号" autocomplete="username" />
          </el-form-item>
          <el-form-item label="密码" prop="password">
            <el-input v-model="form.password" :prefix-icon="Lock" type="password" show-password placeholder="请输入密码" autocomplete="current-password" />
          </el-form-item>
          <el-button class="login-button" type="primary" native-type="submit" :loading="auth.loading" @click.prevent="submit">
            {{ auth.loading ? '正在验证身份…' : '进入工作台' }}<el-icon v-if="!auth.loading" class="el-icon--right"><ArrowRight /></el-icon>
          </el-button>
        </el-form>
        <div class="dev-accounts">
          <div class="dev-title"><span>开发环境 · 本地账号</span></div>
          <p>点击仅填充账号与密码，不会自动登录</p>
          <div class="account-buttons">
            <button type="button" @click="fillAccount('employee')"><span class="role-dot employee" /><span><strong>一线员工</strong><small>employee</small></span><el-icon><ArrowRight /></el-icon></button>
            <button type="button" @click="fillAccount('manager')"><span class="role-dot manager" /><span><strong>管理人员</strong><small>manager</small></span><el-icon><ArrowRight /></el-icon></button>
          </div>
        </div>
        <div class="security-note"><el-icon><Lock /></el-icon>登录凭证仅保存在当前浏览器，请勿在公共设备上留存</div>
      </div>
    </main>
  </div>
</template>

<style scoped>
.login-page { min-height: 100vh; display: grid; grid-template-columns: minmax(420px, 1.08fr) minmax(440px, .92fr); background: #fff; }
.brand-section { position: relative; min-height: 100vh; display: flex; flex-direction: column; overflow: hidden; color: #fff; background: radial-gradient(circle at 82% 18%, rgba(9,143,155,.23), transparent 32%), linear-gradient(142deg, #102a43, #091e30 72%); }
.industrial-grid { position: absolute; inset: 0; opacity: .14; background-image: linear-gradient(rgba(135,193,205,.2) 1px, transparent 1px), linear-gradient(90deg, rgba(135,193,205,.2) 1px, transparent 1px); background-size: 42px 42px; mask-image: linear-gradient(to bottom right, #000, transparent 82%); }
.brand-section::after { content: ""; position: absolute; width: 380px; height: 380px; right: -180px; bottom: 8%; border: 1px solid rgba(66,193,199,.17); border-radius: 50%; box-shadow: 0 0 0 60px rgba(66,193,199,.025), 0 0 0 120px rgba(66,193,199,.018); }
.brand-content { position: relative; z-index: 1; width: 100%; max-width: 650px; margin: auto; padding: 44px 9%; }
.login-brand { display: flex; align-items: center; gap: 12px; }
.login-logo { width: 42px; height: 42px; display: grid; place-items: center; border-radius: 10px; color: #e5ffff; background: linear-gradient(135deg, #13a5af, #08717d); font-size: 24px; box-shadow: 0 7px 20px rgba(0,0,0,.18); }
.login-brand > div { display: flex; flex-direction: column; }
.login-brand strong { font-size: 22px; letter-spacing: 3px; }
.login-brand span { margin-top: 4px; color: #829ab1; font-size: 8px; letter-spacing: 1.25px; }
.brand-statement { margin-top: clamp(48px, 9vh, 90px); }
.statement-kicker { display: flex; align-items: center; gap: 8px; color: #75cbd1; font-size: 11px; font-weight: 650; letter-spacing: 2px; }
.statement-kicker span { width: 22px; height: 2px; background: #32b7bf; }
.brand-statement h1 { margin: 18px 0 20px; font-size: clamp(32px, 3.2vw, 46px); line-height: 1.42; letter-spacing: 1px; font-weight: 650; }
.brand-statement h1 span { color: #65d2d7; }
.brand-statement > p { max-width: 520px; margin: 0; color: #a9bccc; font-size: 13px; line-height: 2; }
.feature-list { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-top: clamp(38px, 7vh, 66px); }
.feature-list > div { min-width: 0; padding-top: 15px; border-top: 1px solid rgba(255,255,255,.13); }
.feature-list > div > span { color: #52c3c9; font-size: 18px; }
.feature-list strong { display: block; margin-top: 9px; font-size: 13px; }
.feature-list p { margin: 6px 0 0; color: #829ab1; font-size: 11px; line-height: 1.7; }
.brand-footer { position: relative; z-index: 1; padding: 20px 9%; color: #486581; font-size: 9px; letter-spacing: 2px; }
.login-section { display: grid; place-items: center; min-height: 100vh; padding: 40px; background: linear-gradient(135deg, #fff, #f8fafb); }
.login-box { width: 100%; max-width: 390px; }
.login-heading { margin-bottom: 28px; }
.login-heading h2 { margin: 8px 0; color: #102a43; font-size: 28px; letter-spacing: -.5px; }
.login-heading p { margin: 0; color: #829ab1; font-size: 13px; }
.login-error { margin-bottom: 16px; }
.login-box :deep(.el-form-item) { margin-bottom: 20px; }
.login-box :deep(.el-input__wrapper) { padding: 3px 13px; box-shadow: 0 0 0 1px #d9e2ec inset; }
.login-box :deep(.el-input__wrapper.is-focus) { box-shadow: 0 0 0 1px #087f8c inset; }
.login-button { width: 100%; height: 44px; margin-top: 3px; letter-spacing: 1px; }
.dev-accounts { margin-top: 28px; }
.dev-title { display: flex; align-items: center; gap: 10px; color: #627d98; font-size: 11px; }
.dev-title::before, .dev-title::after { content: ""; flex: 1; height: 1px; background: #e4ebef; }
.dev-accounts > p { margin: 9px 0 12px; color: #9fb3c8; text-align: center; font-size: 10px; }
.account-buttons { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }
.account-buttons button { display: flex; align-items: center; gap: 8px; padding: 11px; border: 1px solid #dfe8ec; border-radius: 7px; color: #829ab1; background: #fff; text-align: left; cursor: pointer; transition: border-color .15s, background .15s; }
.account-buttons button:hover { border-color: #80c5ca; background: #f2fafa; }
.account-buttons button > span:nth-child(2) { display: flex; flex: 1; flex-direction: column; }
.account-buttons strong { color: #486581; font-size: 11px; }
.account-buttons small { margin-top: 3px; color: #9fb3c8; font-size: 9px; }
.role-dot { width: 7px; height: 7px; border-radius: 50%; }
.role-dot.employee { background: #28a899; }
.role-dot.manager { background: #4878d0; }
.security-note { display: flex; align-items: center; justify-content: center; gap: 5px; margin-top: 24px; color: #9fb3c8; font-size: 9px; }
.mobile-login-brand { display: none; }
@media (max-width: 900px) {
  .login-page { display: block; background: #f4f7f9; }
  .brand-section { display: none; }
  .login-section { padding: 28px 20px; background: radial-gradient(circle at 100% 0, rgba(8,127,140,.09), transparent 38%), #f4f7f9; }
  .login-box { padding: 28px 24px; border: 1px solid #dfe8ec; border-radius: 12px; background: #fff; box-shadow: 0 15px 45px rgba(16,42,67,.06); }
  .mobile-login-brand { display: flex; align-items: center; gap: 8px; margin-bottom: 30px; color: #087f8c; font-size: 22px; }
  .mobile-login-brand strong { color: #102a43; font-size: 19px; letter-spacing: 2px; }
}
@media (max-width: 420px) { .login-section { padding: 0; } .login-box { min-height: 100vh; padding: 26px 20px; border: 0; border-radius: 0; } }
</style>
