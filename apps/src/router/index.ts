import { createRouter, createWebHistory } from 'vue-router'
import type { Role } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { hasRoleAccess } from './navigation'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { public: true, title: '登录' },
    },
    {
      path: '/',
      component: () => import('@/layouts/AppLayout.vue'),
      children: [
        { path: '', redirect: '/diagnosis' },
        { path: 'diagnosis', name: 'diagnosis', component: () => import('@/views/DiagnosisView.vue'), meta: { title: '智能诊断', roles: ['employee', 'manager'] as Role[] } },
        { path: 'cases', name: 'cases', component: () => import('@/views/CasesView.vue'), meta: { title: '测试故障案例库', roles: ['employee', 'manager'] as Role[] } },
        { path: 'imports', name: 'imports', component: () => import('@/views/ImportView.vue'), meta: { title: '知识导入', roles: ['employee', 'manager'] as Role[] } },
        { path: 'review', name: 'review', component: () => import('@/views/ReviewView.vue'), meta: { title: '反馈审核', roles: ['manager'] as Role[] } },
        { path: 'dashboard', name: 'dashboard', component: () => import('@/views/DashboardView.vue'), meta: { title: '运营看板', roles: ['manager'] as Role[] } },
        {
          path: 'knowledge/products',
          name: 'product-knowledge',
          component: () => import('@/views/KnowledgeLibraryView.vue'),
          meta: { title: '产品知识库', roles: ['employee', 'manager'] as Role[], libraryType: 'PRODUCT' },
        },
        {
          path: 'knowledge/quality',
          name: 'quality-history',
          component: () => import('@/views/KnowledgeLibraryView.vue'),
          meta: { title: '质量历史库', roles: ['employee', 'manager'] as Role[], libraryType: 'QUALITY' },
        },
        { path: 'job-standards', name: 'job-standards', component: () => import('@/views/JobStandardsView.vue'), meta: { title: '岗位标准化', roles: ['employee', 'manager'] as Role[] } },
        { path: 'inspection', name: 'inspection', component: () => import('@/views/InspectionView.vue'), meta: { title: '智能点检', roles: ['employee', 'manager'] as Role[] } },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (to.meta.public) {
    return auth.isAuthenticated ? auth.homePath : true
  }
  if (!auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (!auth.user) {
    try {
      await auth.fetchMe()
    } catch {
      auth.logout()
      return { name: 'login', query: { redirect: to.fullPath } }
    }
  }
  if (!hasRoleAccess(auth.user?.role, to.meta.roles as Role[] | undefined)) {
    return auth.homePath
  }
  document.title = `${String(to.meta.title || '工作台')} · 商测智诊`
  return true
})

export default router
