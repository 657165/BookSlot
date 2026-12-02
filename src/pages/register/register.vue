<template>
  <view class="reg-page">
    <view class="brand">
      <view class="logo">浙</view>
      <view class="brand-title">注册就诊账号</view>
      <view class="brand-sub">实名注册 · 安全就诊</view>
    </view>

    <view class="form card">
      <view class="field">
        <text class="field-label">手机号</text>
        <input class="field-input" v-model="accountNo" placeholder="11 位手机号（登录账号）" maxlength="11" />
      </view>
      <view class="field">
        <text class="field-label">真实姓名</text>
        <input class="field-input" v-model="patientName" placeholder="请输入身份证上的姓名" maxlength="30" />
      </view>
      <view class="field">
        <text class="field-label">身份证号</text>
        <input class="field-input" v-model="idCardNo" placeholder="18 位身份证号" maxlength="18" />
      </view>
      <view class="field">
        <text class="field-label">密码</text>
        <input class="field-input" v-model="password" :password="!showPwd" placeholder="至少 6 位" maxlength="64" />
        <text class="eye" @tap="showPwd = !showPwd">{{ showPwd ? '隐藏' : '显示' }}</text>
      </view>
      <view class="field">
        <text class="field-label">确认密码</text>
        <input class="field-input" v-model="confirmPwd" :password="!showPwd" placeholder="再次输入密码" maxlength="64" />
      </view>
      <button class="primary-btn" :disabled="submitting" @tap="doRegister">
        {{ submitting ? '注册中…' : '注 册' }}
      </button>
      <view class="login-link" @tap="goLogin">已有账号？返回登录</view>
    </view>

    <view class="footer">注册即代表同意实名就诊规则 · 课程演示项目</view>
  </view>
</template>

<script>
import store from '../../store'

export default {
  data() {
    return {
      accountNo: '', patientName: '', idCardNo: '', password: '',
      confirmPwd: '', showPwd: false, submitting: false
    }
  },
  methods: {
    async doRegister() {
      const account = this.accountNo.trim()
      const name = this.patientName.trim()
      const idNo = this.idCardNo.trim().toUpperCase()
      if (!/^1[3-9]\d{9}$/.test(account)) { uni.showToast({ title: '请输入正确的手机号', icon: 'none' }); return }
      if (!name) { uni.showToast({ title: '请输入真实姓名', icon: 'none' }); return }
      if (!idNo) { uni.showToast({ title: '请输入身份证号', icon: 'none' }); return }
      if (!this.password || this.password.length < 6) { uni.showToast({ title: '密码至少 6 位', icon: 'none' }); return }
      if (this.password !== this.confirmPwd) { uni.showToast({ title: '两次密码不一致', icon: 'none' }); return }
      this.submitting = true
      try {
        const res = await store.register({
          accountNo: account, patientName: name, idCardNo: idNo, password: this.password
        })
        if (res.ok) {
          uni.showToast({ title: '注册成功', icon: 'success' })
        } else {
          uni.showToast({ title: res.message || '注册失败', icon: 'none' })
        }
      } finally {
        this.submitting = false
      }
    },
    goLogin() { uni.navigateBack() }
  }
}
</script>

<style scoped>
.reg-page { min-height: 100vh; background: linear-gradient(160deg, #1a6fb5 0%, #4a97d0 30%, #f4f7fa 30.2%); }
.brand { padding: 70rpx 0 48rpx; text-align: center; color: #fff; }
.logo { width: 112rpx; height: 112rpx; line-height: 112rpx; margin: 0 auto 20rpx; border-radius: 26rpx; background: rgba(255,255,255,0.2); border: 3rpx solid rgba(255,255,255,0.6); font-size: 54rpx; font-weight: 700; }
.brand-title { font-size: 36rpx; font-weight: 700; }
.brand-sub { font-size: 23rpx; opacity: 0.85; margin-top: 10rpx; letter-spacing: 2rpx; }
.form { background: #fff; border-radius: 20rpx; margin: 0 32rpx; padding: 32rpx; box-shadow: 0 8rpx 30rpx rgba(26,111,181,0.12); }
.field { display: flex; align-items: center; border-bottom: 2rpx solid #eef2f6; padding: 20rpx 0; }
.field-label { width: 150rpx; font-size: 27rpx; color: #374151; flex-shrink: 0; }
.field-input { flex: 1; font-size: 27rpx; color: #1f2937; }
.eye { font-size: 24rpx; color: #1a6fb5; padding-left: 12rpx; }
.primary-btn { margin-top: 40rpx; width: 100%; height: 86rpx; line-height: 86rpx; background: #1a6fb5; color: #fff; border-radius: 12rpx; font-size: 30rpx; border: none; letter-spacing: 6rpx; }
.primary-btn[disabled] { opacity: 0.6; }
.login-link { text-align: center; color: #1a6fb5; font-size: 25rpx; margin-top: 26rpx; }
.footer { text-align: center; font-size: 20rpx; color: #b0b8c4; margin-top: 34rpx; }
</style>
