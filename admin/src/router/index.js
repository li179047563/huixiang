import { createRouter, createWebHashHistory } from 'vue-router'
import { getAdminToken } from '../api/request'
import AdminLayout from '../layout/AdminLayout.vue'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/Login.vue') },
  {
    path: '/',
    component: AdminLayout,
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: 'dashboard', meta: { title: '工作台', icon: 'Odometer' }, component: () => import('../views/Dashboard.vue') },
      { path: 'prompts', name: 'prompts', meta: { title: '提示词注册中心', icon: 'Document' }, component: () => import('../views/Prompts.vue') },
      { path: 'flows', name: 'flows', meta: { title: '流程画布', icon: 'Share' }, component: () => import('../views/FlowCanvas.vue') },
      { path: 'conversations', name: 'conversations', meta: { title: '对话观测', icon: 'ChatDotRound' }, component: () => import('../views/Conversations.vue') },
      { path: 'moderation', name: 'moderation', meta: { title: '内容监管', icon: 'Warning' }, component: () => import('../views/Moderation.vue') },
      { path: 'role-types', name: 'role-types', meta: { title: '角色类型', icon: 'User' }, component: () => import('../views/RoleTypes.vue') },
      { path: 'membership', name: 'membership', meta: { title: '会员与订单', icon: 'CreditCard' }, component: () => import('../views/Membership.vue') },
      { path: 'evaluations', name: 'evaluations', meta: { title: '评测中心', icon: 'DataAnalysis' }, component: () => import('../views/Evaluations.vue') },
      { path: 'settings', name: 'settings', meta: { title: '系统设置', icon: 'Setting' }, component: () => import('../views/Settings.vue') }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' }
]

const router = createRouter({ history: createWebHashHistory(), routes })

router.beforeEach((to) => {
  if (to.path !== '/login' && !getAdminToken()) return '/login'
  if (to.path === '/login' && getAdminToken()) return '/dashboard'
  return true
})

export default router
