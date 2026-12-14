<template>
  <view class="login-page">
    <view class="brand">
      <view class="logo">浙</view>
      <view class="brand-title">浙大一院预约挂号</view>
      <view class="brand-sub">安全 · 便捷 · 实名就诊</view>
    </view>

    <view class="form card">
      <view class="field">
        <text class="field-label">账号</text>
        <input class="field-input" v-model="accountNo" placeholder="请输入手机号" placeholder-class="ph" maxlength="20" />
      </view>
      <view class="field">
        <text class="field-label">密码</text>
        <input class="field-input" v-model="password" :password="!showPwd" placeholder="请输入密码" placeholder-class="ph" maxlength="64" />
        <text class="eye" @tap="showPwd = !showPwd">{{ showPwd ? '隐藏' : '显示' }}</text>
      </view>
      <button class="primary-btn" :disabled="submitting" @tap="doLogin">
        {{ submitting ? '登录中…' : '登 录' }}
      </button>
      <view class="hint">演示账号：<text class="code">18800006362</text>　密码：<text class="code">123456</text></view>
      <!-- App 端需要手动指定后端地址（不硬编码在代码里） -->
      <!-- #ifdef APP-PLUS -->
      <view class="server-box">
        <view class="server-label">服务器地址</view>
        <input
          class="server-input"
          v-model="serverBase"
          placeholder="如 http://192.168.1.10:5000"
          placeholder-class="ph"
          @blur="saveServer" />
        <view class="server-tip">填运行后端的电脑地址，手机需与电脑同一 WiFi</view>
      </view>
      <!-- #endif -->
      <view class="links">
        <text class="link" @tap="goRegister">立即注册</text>
        <text class="sep">·</text>
        <text class="link" @tap="goReset">找回密码</text>
      </view>
    </view>

    <view class="footer">本系统为课程演示项目 · 线下就诊环节不在范围内</view>
  </view>
</template>

<script>
import store from '../../store'
import { getServerBase, setServerBase } from '../../utils/api'

export default {
  data() {
    return {
      accountNo: '18800006362',
      password: '',
      showPwd: false,
      submitting: false,
      serverBase: ''
    }
  },
  onLoad() {
    // App 端读取已保存的服务器地址
    this.serverBase = getServerBase() || ''
    // 已登录用户直接进首页（避免手动回到登录页）
    if (store.state.isLogged) {
      uni.reLaunch({ url: '/pages/index/index' })
    }
  },
  methods: {
    goRegister() { uni.navigateTo({ url: '/pages/register/register' }) },
    goReset() { uni.navigateTo({ url: '/pages/reset-password/reset-password' }) },
    saveServer() {
      const v = (this.serverBase || '').trim()
      if (v && !/^https?:\/\//i.test(v)) {
        uni.showToast({ title: '地址需以 http:// 开头', icon: 'none' })
        return
      }
      setServerBase(v)
    },
    async doLogin() {
      const account = this.accountNo.trim()
      if (!account) { uni.showToast({ title: '请输入账号', icon: 'none' }); return }
      if (!this.password) { uni.showToast({ title: '请输入密码', icon: 'none' }); return }
      // App 端：登录前先落盘服务器地址，否则请求会因为没地址直接失败
      // #ifdef APP-PLUS
      if (!(this.serverBase || '').trim()) {
        uni.showToast({ title: '请先填写服务器地址', icon: 'none' })
        return
      }
      this.saveServer()
      // #endif
      this.submitting = true
      try {
        const res = await store.login(account, this.password)
        if (!res.ok) {
          uni.showToast({ title: res.message || '登录失败', icon: 'none' })
        }
      } finally {
        this.submitting = false
      }
    }
  }
}
</script>

<style scoped>
.login-page { min-height: 100vh; background: linear-gradient(160deg, #1a6fb5 0%, #4a97d0 40%, #f4f7fa 40.2%); }
.brand { padding: 100rpx 0 64rpx; text-align: center; color: #fff; }
.logo { width: 128rpx; height: 128rpx; line-height: 128rpx; margin: 0 auto 24rpx; border-radius: 28rpx; background: rgba(255,255,255,0.2); border: 3rpx solid rgba(255,255,255,0.6); font-size: 60rpx; font-weight: 700; }
.brand-title { font-size: 38rpx; font-weight: 700; }
.brand-sub { font-size: 24rpx; opacity: 0.85; margin-top: 12rpx; letter-spacing: 2rpx; }
.form { background: #fff; border-radius: 20rpx; margin: 0 32rpx; padding: 40rpx 32rpx; box-shadow: 0 8rpx 30rpx rgba(26,111,181,0.12); position: relative; }
.card { background: #fff; }
.field { display: flex; align-items: center; border-bottom: 2rpx solid #eef2f6; padding: 22rpx 0; position: relative; }
.field-label { width: 100rpx; font-size: 28rpx; color: #374151; flex-shrink: 0; }
.field-input { flex: 1; font-size: 28rpx; color: #1f2937; }
.ph { color: #b0b8c4; }
.eye { font-size: 24rpx; color: #1a6fb5; padding-left: 16rpx; }
.primary-btn { margin-top: 44rpx; width: 100%; height: 88rpx; line-height: 88rpx; background: #1a6fb5; color: #fff; border-radius: 12rpx; font-size: 30rpx; border: none; letter-spacing: 6rpx; }
.primary-btn[disabled] { opacity: 0.6; }
.hint { font-size: 22rpx; color: #9ca3af; text-align: center; margin-top: 28rpx; }
.code { color: #1a6fb5; font-weight: 600; }
.server-box { margin-top: 24rpx; padding-top: 20rpx; border-top: 2rpx dashed #e2e8f0; }
.server-label { font-size: 23rpx; color: #6b7280; margin-bottom: 10rpx; }
.server-input { border: 2rpx solid #e2e8f0; border-radius: 10rpx; padding: 16rpx 18rpx; font-size: 24rpx; color: #1f2937; background: #f8fafc; }
.server-tip { font-size: 20rpx; color: #9ca3af; margin-top: 8rpx; line-height: 1.5; }
.links { display: flex; justify-content: center; align-items: center; gap: 20rpx; margin-top: 20rpx; font-size: 25rpx; }
.link { color: #1a6fb5; }
.sep { color: #d1d5db; }
.footer { text-align: center; font-size: 20rpx; color: #b0b8c4; margin-top: 40rpx; }
</style>
