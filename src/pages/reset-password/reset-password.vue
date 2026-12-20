<template>
  <view class="page">
    <view class="card">
      <view class="title">找回密码</view>
      <view class="tip">请填写注册手机号与身份证号验证身份，然后设置新密码。</view>

      <view class="field">
        <text class="label">手机号</text>
        <input class="input" v-model="accountNo" placeholder="请输入注册手机号" maxlength="20" />
      </view>
      <view class="field">
        <text class="label">身份证号</text>
        <input class="input" v-model="idCardNo" placeholder="请输入身份证号" maxlength="18" />
      </view>
      <view class="field">
        <text class="label">新密码</text>
        <input class="input" v-model="newPassword" :password="!showPwd" placeholder="至少6位" maxlength="64" />
        <text class="eye" @tap="showPwd = !showPwd">{{ showPwd ? '隐藏' : '显示' }}</text>
      </view>
      <view class="field">
        <text class="label">确认密码</text>
        <input class="input" v-model="confirmPwd" :password="!showPwd" placeholder="再次输入新密码" maxlength="64" />
      </view>

      <button class="primary-btn" :disabled="submitting" @tap="doReset">
        {{ submitting ? '提交中…' : '确认重置' }}
      </button>
      <view class="hint">演示账号 18800006362 / 身份证 33010219900615324X</view>
      <view class="back-link" @tap="goLogin">已有账号？返回登录</view>
    </view>
  </view>
</template>

<script>
import store from '../../store'

export default {
  data() {
    return { accountNo: '', idCardNo: '', newPassword: '', confirmPwd: '', showPwd: false, submitting: false }
  },
  methods: {
    goLogin() {
      if (getCurrentPages().length > 1) {
        uni.navigateBack()
      } else {
        uni.reLaunch({ url: '/pages/login/login' })
      }
    },
    async doReset() {
      if (!this.accountNo.trim() || !this.idCardNo.trim()) {
        uni.showToast({ title: '请填写手机号和身份证号', icon: 'none' }); return
      }
      if (!this.newPassword || this.newPassword.length < 6) {
        uni.showToast({ title: '新密码至少6位', icon: 'none' }); return
      }
      if (this.newPassword !== this.confirmPwd) {
        uni.showToast({ title: '两次密码不一致', icon: 'none' }); return
      }
      this.submitting = true
      try {
        const res = await store.resetPassword(
          this.accountNo.trim(), this.idCardNo.trim(), this.newPassword
        )
        if (res.ok) {
          uni.showToast({ title: '密码已重置，请重新登录', icon: 'success' })
          setTimeout(() => {
            if (getCurrentPages().length > 1) uni.navigateBack()
            else uni.reLaunch({ url: '/pages/login/login' })
          }, 1200)
        } else {
          uni.showToast({ title: res.message || '重置失败', icon: 'none' })
        }
      } finally {
        this.submitting = false
      }
    }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding: 24rpx; box-sizing: border-box; }
.card { background: #fff; border-radius: 16rpx; padding: 36rpx 28rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.06); }
.title { font-size: 34rpx; font-weight: 700; color: #1f2937; }
.tip { font-size: 22rpx; color: #9ca3af; margin: 12rpx 0 24rpx; line-height: 1.6; }
.field { display: flex; align-items: center; border-bottom: 2rpx solid #eef2f6; padding: 22rpx 0; }
.label { width: 150rpx; font-size: 26rpx; color: #374151; flex-shrink: 0; }
.input { flex: 1; font-size: 26rpx; }
.eye { font-size: 24rpx; color: #1a6fb5; padding-left: 12rpx; }
.primary-btn { margin-top: 44rpx; width: 100%; height: 84rpx; line-height: 84rpx; background: #1a6fb5; color: #fff; border-radius: 12rpx; font-size: 28rpx; border: none; }
.primary-btn[disabled] { opacity: 0.6; }
.hint { font-size: 20rpx; color: #b0b8c4; text-align: center; margin-top: 24rpx; }
.back-link { text-align: center; font-size: 25rpx; color: #1a6fb5; margin-top: 26rpx; }
</style>
