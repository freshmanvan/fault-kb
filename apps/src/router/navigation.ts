import type { Component } from 'vue'
import {
  Collection, DataAnalysis, Document, Files, FolderOpened, MagicStick, Monitor, Reading, Stamp, Tickets,
} from '@element-plus/icons-vue'
import type { Role } from '@/api/types'

export interface NavigationItem {
  path: string
  title: string
  shortTitle: string
  icon: Component
  roles: Role[]
}

export const navigationItems: NavigationItem[] = [
  { path: '/diagnosis', title: '智能诊断', shortTitle: '诊断', icon: Monitor, roles: ['employee', 'manager'] },
  { path: '/cases', title: '测试故障案例库', shortTitle: '案例', icon: FolderOpened, roles: ['employee', 'manager'] },
  { path: '/review', title: '反馈审核', shortTitle: '审核', icon: Stamp, roles: ['manager'] },
  { path: '/dashboard', title: '运营看板', shortTitle: '看板', icon: DataAnalysis, roles: ['manager'] },
  { path: '/imports', title: '知识导入', shortTitle: '导入', icon: Document, roles: ['employee', 'manager'] },
  { path: '/knowledge/products', title: '产品知识库', shortTitle: '产品', icon: Reading, roles: ['employee', 'manager'] },
  { path: '/knowledge/quality', title: '质量历史库', shortTitle: '质量', icon: Collection, roles: ['employee', 'manager'] },
  { path: '/job-standards', title: '岗位标准化', shortTitle: '标准', icon: Tickets, roles: ['employee', 'manager'] },
  { path: '/inspection', title: '智能点检', shortTitle: '点检', icon: MagicStick, roles: ['employee', 'manager'] },
]

export function menusForRole(role?: Role | null) {
  return navigationItems.filter((item) => role && item.roles.includes(role))
}

export function hasRoleAccess(role: Role | null | undefined, roles?: Role[]) {
  return !roles || roles.length === 0 || Boolean(role && roles.includes(role))
}

export const workspaceIcon = Files
