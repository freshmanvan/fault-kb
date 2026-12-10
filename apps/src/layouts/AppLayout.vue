<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowDown, DataAnalysis, Fold, Grid, Menu as MenuIcon, SwitchButton, User,
} from '@element-plus/icons-vue'
import { ElMessageBox } from 'element-plus'
import CapabilityAlert from '@/components/CapabilityAlert.vue'
import { menusForRole } from '@/router/navigation'
import { useAuthStore } from '@/stores/auth'
import { useCapabilityStore } from '@/stores/capabilities'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const capabilities = useCapabilityStore()
const mobileMenu = ref(false)
const collapsed = ref(false)
const menus = computed(() => menusForRole(auth.user?.role))
const pageTitle = computed(() => String(route.meta.title || '工业故障诊断'))
const roleName = computed(() => auth.isManager ? '管理人员' : '一线员工')

onMounted(() => capabilities.load())

async function logout() {
  await ElMessageBox.confirm('退出后需重新登录才能访问工作台，确认退出？', '退出登录', {
    confirmButtonText: '确认退出', cancelButtonText: '取消', type: 'warning',
  })
  auth.logout()
  router.replace('/login')
}
</script>

<template>
  <div class="app-shell" :class="{ collapsed }">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark"><el-icon><DataAnalysis /></el-icon><i /></div>
        <div v-show="!collapsed" class="brand-copy"><strong>智能故障诊断</strong><span>INDUSTRIAL INTELLIGENCE</span></div>
      </div>
      <div v-show="!collapsed" class="workspace-label"><span class="live-dot" />故障知识库工作台</div>
      <el-menu :default-active="route.path" router :collapse="collapsed" :collapse-transition="false" class="side-menu">
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <template #title>{{ item.title }}</template>
        </el-menu-item>
      </el-menu>
      <div class="sidebar-bottom">
        <div v-if="!collapsed" class="system-mode">
          <div><span>检索引擎</span><strong>{{ capabilities.modeLabel }}</strong></div>
          <span class="mode-indicator" :class="{ warning: capabilities.degraded || capabilities.error }" />
        </div>
        <button class="collapse-button" :aria-label="collapsed ? '展开侧栏' : '收起侧栏'" @click="collapsed = !collapsed">
          <el-icon><Fold v-if="!collapsed" /><MenuIcon v-else /></el-icon><span v-if="!collapsed">收起导航</span>
        </button>
      </div>
    </aside>

    <el-drawer v-model="mobileMenu" direction="ltr" size="264px" :with-header="false" class="mobile-drawer">
      <div class="brand mobile-brand">
        <div class="brand-mark"><el-icon><DataAnalysis /></el-icon><i /></div>
        <div class="brand-copy"><strong>商测智诊</strong><span>故障知识库工作台</span></div>
      </div>
      <el-menu :default-active="route.path" router class="side-menu" @select="mobileMenu = false">
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon><template #title>{{ item.title }}</template>
        </el-menu-item>
      </el-menu>
    </el-drawer>

    <section class="workspace">
      <header class="topbar">
        <div class="topbar-left">
          <el-button class="mobile-menu-button" text :icon="MenuIcon" aria-label="打开导航" @click="mobileMenu = true" />
          <div class="breadcrumb"><span>工业智能运维</span><i>/</i><strong>{{ pageTitle }}</strong></div>
        </div>
        <div class="topbar-right">
          <div class="service-state hide-mobile"><span class="live-dot" />知识服务已连接</div>
          <el-dropdown trigger="click">
            <button class="user-button">
              <span class="avatar"><el-icon><User /></el-icon></span>
              <span class="user-copy"><strong>{{ auth.user?.display_name || auth.user?.username }}</strong><small>{{ roleName }}</small></span>
              <el-icon><ArrowDown /></el-icon>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <div class="account-info"><strong>{{ auth.user?.display_name }}</strong><span class="mono">@{{ auth.user?.username }}</span></div>
                <el-dropdown-item divided :icon="SwitchButton" @click="logout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>
      <main class="main-content">
        <CapabilityAlert />
        <router-view v-slot="{ Component, route }">
          <transition name="page-fade" mode="out-in">
            <keep-alive>
              <component :is="Component" :key="route.name || route.path" />
            </keep-alive>
          </transition>
        </router-view>
      </main>
      <footer class="workspace-footer"><span><el-icon><Grid /></el-icon>商测智诊 · 工业知识驱动</span><span>诊断结果须结合现场安全规程复核</span></footer>
    </section>
  </div>
</template>

<style scoped>
.app-shell { --sidebar-width: 224px; min-height: 100vh; }
.app-shell.collapsed { --sidebar-width: 72px; }
.sidebar { position: fixed; z-index: 20; inset: 0 auto 0 0; width: var(--sidebar-width); display: flex; flex-direction: column; color: #d9e2ec; background: linear-gradient(175deg, #102a43 0%, #0b2236 58%, #081c2c 100%); transition: width .2s ease; box-shadow: 6px 0 22px rgba(9, 30, 46, .08); overflow: hidden; }
.sidebar::before { content: ""; position: absolute; inset: 0; pointer-events: none; opacity: .12; background-image: linear-gradient(rgba(255,255,255,.1) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.1) 1px, transparent 1px); background-size: 24px 24px; }
.brand { position: relative; height: 72px; display: flex; align-items: center; gap: 11px; padding: 0 18px; border-bottom: 1px solid rgba(255,255,255,.09); flex-shrink: 0; }
.brand-mark { position: relative; flex: 0 0 36px; width: 36px; height: 36px; display: grid; place-items: center; border-radius: 9px; color: #d9fcfc; font-size: 21px; background: linear-gradient(135deg, #0b9aa5, #08717d); box-shadow: 0 5px 14px rgba(0,0,0,.2); }
.brand-mark i { position: absolute; right: -2px; bottom: -2px; width: 8px; height: 8px; border: 2px solid #102a43; background: #59d9b2; border-radius: 50%; }
.brand-copy { white-space: nowrap; display: flex; flex-direction: column; }
.brand-copy strong { color: #fff; font-size: 19px; letter-spacing: 2px; }
.brand-copy span { margin-top: 3px; color: #829ab1; font-size: 8px; letter-spacing: 1.15px; }
.workspace-label { position: relative; margin: 18px 17px 8px; color: #9fb3c8; font-size: 11px; letter-spacing: .5px; white-space: nowrap; }
.live-dot { display: inline-block; width: 6px; height: 6px; margin-right: 7px; border-radius: 50%; background: #3ecf9a; box-shadow: 0 0 0 3px rgba(62,207,154,.12); }
.side-menu { position: relative; flex: 1; border-right: none; background: transparent; --el-menu-text-color: #b7c7d5; --el-menu-hover-bg-color: rgba(45, 181, 189, .09); --el-menu-active-color: #e9ffff; --el-menu-bg-color: transparent; }
.side-menu:not(.el-menu--collapse) { width: 100%; }
.side-menu :deep(.el-menu-item) { height: 46px; margin: 3px 10px; padding: 0 12px !important; border-radius: 6px; font-size: 13px; }
.side-menu :deep(.el-menu-item.is-active) { background: linear-gradient(90deg, rgba(11,154,165,.28), rgba(11,154,165,.08)); box-shadow: inset 3px 0 #35b7c0; }
.side-menu :deep(.el-menu-item .el-icon) { font-size: 18px; }
.sidebar-bottom { position: relative; padding: 12px; }
.system-mode { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; padding: 11px; border: 1px solid rgba(255,255,255,.08); border-radius: 7px; background: rgba(255,255,255,.035); }
.system-mode div { min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.system-mode span { color: #829ab1; font-size: 10px; }
.system-mode strong { overflow: hidden; color: #d9e2ec; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }
.mode-indicator { flex: 0 0 7px; width: 7px; height: 7px; padding: 0; margin: 0; background: #3ecf9a; }
.mode-indicator.warning { background: #f0a44a; }
.collapse-button { width: 100%; height: 34px; display: flex; align-items: center; justify-content: center; gap: 8px; border: 0; border-radius: 5px; color: #829ab1; background: transparent; cursor: pointer; font-size: 11px; }
.collapse-button:hover { color: #fff; background: rgba(255,255,255,.06); }
.workspace { min-height: 100vh; display: flex; flex-direction: column; margin-left: var(--sidebar-width); transition: margin-left .2s ease; }
.topbar { position: sticky; z-index: 10; top: 0; height: 64px; flex: 0 0 64px; display: flex; align-items: center; justify-content: space-between; padding: 0 24px; border-bottom: 1px solid #dce5ea; background: rgba(255,255,255,.93); backdrop-filter: blur(12px); }
.topbar-left, .topbar-right, .user-button, .service-state { display: flex; align-items: center; }
.breadcrumb { display: flex; align-items: center; gap: 10px; font-size: 12px; }
.breadcrumb span { color: #829ab1; }
.breadcrumb i { color: #bcccdc; font-style: normal; }
.breadcrumb strong { color: #334e68; font-weight: 650; }
.topbar-right { gap: 20px; }
.service-state { color: #627d98; font-size: 11px; }
.user-button { gap: 9px; padding: 5px 0 5px 8px; border: 0; color: #627d98; background: transparent; cursor: pointer; }
.avatar { width: 32px; height: 32px; display: grid; place-items: center; border: 1px solid #c7d9df; border-radius: 8px; color: #087f8c; background: #edf7f7; font-size: 17px; }
.user-copy { display: flex; flex-direction: column; align-items: flex-start; line-height: 1.25; }
.user-copy strong { color: #334e68; font-size: 12px; }
.user-copy small { margin-top: 3px; color: #829ab1; font-size: 10px; }
.account-info { min-width: 160px; display: flex; flex-direction: column; padding: 7px 16px 10px; }
.account-info strong { color: #334e68; font-size: 13px; }
.account-info span { margin-top: 4px; color: #829ab1; font-size: 11px; }
.main-content { flex: 1; width: 100%; padding: 22px 24px 26px; }
.workspace-footer { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 0 24px 18px; color: #829ab1; font-size: 10px; }
.workspace-footer span { display: inline-flex; align-items: center; gap: 5px; }
.mobile-menu-button { display: none; }
.mobile-drawer { display: none; }
.page-fade-enter-active, .page-fade-leave-active { transition: opacity .12s ease, transform .12s ease; }
.page-fade-enter-from { opacity: 0; transform: translateY(3px); }
.page-fade-leave-to { opacity: 0; }
@media (max-width: 900px) {
  .app-shell, .app-shell.collapsed { --sidebar-width: 0px; }
  .sidebar { display: none; }
  .mobile-menu-button { display: inline-flex; margin-right: 8px; }
  .mobile-drawer { display: block; }
  .mobile-drawer :deep(.el-drawer__body) { padding: 0; background: #102a43; }
  .mobile-brand { height: 72px; }
  .mobile-brand .brand-copy span { font-size: 10px; letter-spacing: .5px; }
  .topbar { padding: 0 15px; }
  .main-content { padding: 17px 14px 22px; }
  .workspace-footer { padding: 0 14px 15px; }
}
@media (max-width: 520px) {
  .breadcrumb > span, .breadcrumb > i { display: none; }
  .user-copy { display: none; }
  .topbar-right { gap: 8px; }
  .workspace-footer { flex-direction: column; align-items: flex-start; }
}
</style>
