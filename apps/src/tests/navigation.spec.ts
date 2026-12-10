import { describe, expect, it } from 'vitest'
import { hasRoleAccess, menusForRole, navigationItems } from '@/router/navigation'

describe('角色路由与菜单', () => {
  it('一线员工可使用诊断、案例、导入和新增业务入口', () => {
    expect(menusForRole('employee').map((item) => item.path)).toEqual([
      '/diagnosis', '/cases', '/imports', '/knowledge/products', '/knowledge/quality', '/job-standards', '/inspection',
    ])
  })

  it('管理人员在员工入口基础上增加审核和看板', () => {
    expect(menusForRole('manager').map((item) => item.path)).toEqual([
      '/diagnosis', '/cases', '/review', '/dashboard', '/imports', '/knowledge/products', '/knowledge/quality', '/job-standards', '/inspection',
    ])
  })

  it('未登录和未知角色不返回业务菜单', () => {
    expect(menusForRole(null)).toEqual([])
    expect(menusForRole(undefined)).toEqual([])
  })

  it('管理专属路由拒绝员工，公共路由不受角色限制', () => {
    const managerOnly = navigationItems.find((item) => item.path === '/dashboard')?.roles
    expect(hasRoleAccess('employee', managerOnly)).toBe(false)
    expect(hasRoleAccess('manager', managerOnly)).toBe(true)
    expect(hasRoleAccess(null, undefined)).toBe(true)
  })
})
