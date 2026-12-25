<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <h2>回响 · 管理后台</h2>
      <p class="muted">请输入管理员 Token（后端 ADMIN_TOKEN 配置）</p>
      <el-form @submit.prevent="submit">
        <el-form-item>
          <el-input
            v-model="token" type="password" show-password
            placeholder="X-Admin-Token" size="large" @keyup.enter="submit"
          />
        </el-form-item>
        <el-button type="primary" size="large" class="submit" :loading="checking" @click="submit">
          进入后台
        </el-button>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { setAdminToken, clearAdminToken } from '../api/request'
import { getDashboard } from '../api/admin'

const token = ref('')
const checking = ref(false)
const router = useRouter()

async function submit() {
  if (!token.value.trim()) return ElMessage.warning('请输入管理员 Token')
  checking.value = true
  setAdminToken(token.value.trim())
  try {
    // 用工作台接口探活验证 Token；接口未就绪（404）时放行进后台看骨架，401/403 才拦截
    await getDashboard()
    router.replace('/dashboard')
  } catch (e) {
    if (e.status === 401 || e.status === 403) {
      clearAdminToken()
      ElMessage.error('Token 不正确')
    } else {
      ElMessage.warning('后端接口尚未就绪，先进入后台骨架')
      router.replace('/dashboard')
    }
  } finally {
    checking.value = false
  }
}
</script>

<style scoped>
.login-wrap { height: 100vh; display: flex; align-items: center; justify-content: center; }
.login-card { width: 400px; padding: 12px 8px; }
.login-card h2 { margin: 0 0 8px; }
.submit { width: 100%; }
</style>
