<template>
  <el-container class="layout">
    <el-aside width="220px" class="aside">
      <div class="logo">回响 · 管理后台</div>
      <el-menu :default-active="route.path" router class="menu">
        <el-menu-item v-for="item in menuItems" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.title }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <span class="header-title">{{ route.meta.title || '工作台' }}</span>
        <el-button text @click="logout">退出登录</el-button>
      </el-header>
      <el-main>
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { clearAdminToken } from '../api/request'

const route = useRoute()
const router = useRouter()

// 菜单由路由 children 的 meta 生成，新增页面只需加路由
const menuItems = computed(() => {
  const root = router.options.routes.find((r) => r.path === '/')
  return (root.children || []).map((c) => ({
    path: `/${c.path}`,
    title: c.meta.title,
    icon: c.meta.icon
  }))
})

function logout() {
  clearAdminToken()
  router.replace('/login')
}
</script>

<style scoped>
.layout { height: 100vh; }
.aside { background: #fff; border-right: 1px solid #e4e7ed; display: flex; flex-direction: column; }
.logo { padding: 18px 20px; font-size: 17px; font-weight: 600; border-bottom: 1px solid #e4e7ed; }
.menu { border-right: none; flex: 1; }
.header {
  background: #fff; border-bottom: 1px solid #e4e7ed;
  display: flex; align-items: center; justify-content: space-between;
}
.header-title { font-size: 16px; font-weight: 600; }
</style>
