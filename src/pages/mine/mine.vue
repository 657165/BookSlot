<template>
  <view class="page">
    <view class="hero">
      <view class="avatar">{{ avatarChar }}</view>
      <view class="user-info">
        <view class="nickname">{{ patientName }} <text class="verified">已实名</text></view>
        <view class="account">账号 {{ displayAccount }}</view>
      </view>
    </view>

    <view class="stats card">
      <view class="stat" @tap="go('/pages/appointments/appointments')">
        <view class="stat-num">{{ pendingCount }}</view>
        <view class="stat-label">待就诊</view>
      </view>
      <view class="stat" @tap="go('/pages/appointments/appointments')">
        <view class="stat-num">{{ totalCount }}</view>
        <view class="stat-label">全部预约</view>
      </view>
      <view class="stat" @tap="go('/pages/messages/messages')">
        <view class="stat-num">{{ unreadCount }}</view>
        <view class="stat-label">未读消息</view>
      </view>
    </view>

    <view class="menu card">
      <view class="menu-item" @tap="go('/pages/appointments/appointments')">
        <text class="menu-icon blue">▤</text><text class="menu-text">我的预约</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @tap="go('/pages/patients/patients')">
        <text class="menu-icon green">♙</text><text class="menu-text">就诊人管理</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @tap="go('/pages/messages/messages')">
        <text class="menu-icon orange">✉</text><text class="menu-text">消息通知</text><text class="badge" v-if="unreadCount">{{ unreadCount }}</text><text class="arrow">›</text>
      </view>
    </view>

    <view class="menu card">
      <view class="menu-item" @tap="go('/pages/notice/notice')">
        <text class="menu-icon gray">?</text><text class="menu-text">预约挂号须知</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @tap="changePwd">
        <text class="menu-icon gray">⚿</text><text class="menu-text">修改密码</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @tap="go('/pages/reset-password/reset-password')">
        <text class="menu-icon gray">⚿</text><text class="menu-text">忘记密码</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @tap="resetData">
        <text class="menu-icon gray">↺</text><text class="menu-text">重置演示数据</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @tap="doLogout">
        <text class="menu-icon gray">⇥</text><text class="menu-text">退出登录</text><text class="arrow">›</text>
      </view>
    </view>

    <view class="footer-text">浙大一院预约挂号系统 · 演示版<br/>本系统仅实现预约与取消，线下就诊环节不在范围内</view>

    <view class="bottom-bar">
      <button class="primary-btn" @tap="goHome">返回首页</button>
    </view>
  </view>
</template>

<script>
import { db, resetDB } from '../../utils/db'
import store from '../../store'

export default {
  computed: {
    accountNo() { return store.state.accountNo },
    displayAccount() { return store.state.displayAccount || store.state.accountNo },
    patientName() { return store.state.patientName || '就诊人' },
    avatarChar() { return (store.state.patientName || '就').charAt(0) },
    pendingCount() { return db().t_appointment.filter(a => a.appoint_status === '0').length },
    totalCount() { return db().t_appointment.length },
    unreadCount() { return db().t_notification.filter(m => m.read_flag === '0').length }
  },
  methods: {
    go(url) { uni.navigateTo({ url }) },
    goHome() { uni.reLaunch({ url: '/pages/index/index' }) },
    doLogout() {
      uni.showModal({
        title: '退出登录',
        content: '确认退出当前账号？',
        success: async (res) => { if (res.confirm) await store.logout() }
      })
    },
    changePwd() {
      uni.showModal({
        title: '修改密码',
        editable: true,
        placeholderText: '请输入原密码',
        confirmText: '下一步',
        success: (r1) => {
          if (!r1.confirm || !r1.content) return
          const oldPwd = r1.content.trim()
          uni.showModal({
            title: '设置新密码',
            editable: true,
            placeholderText: '新密码至少6位',
            confirmText: '确认修改',
            success: async (r2) => {
              if (!r2.confirm || !r2.content) return
              const result = await store.changePassword(oldPwd, r2.content.trim())
              if (result.ok) {
                uni.showToast({ title: '密码已修改', icon: 'success' })
              } else {
                uni.showToast({ title: result.message || '修改失败', icon: 'none' })
              }
            }
          })
        }
      })
    },
    resetData() {
      uni.showModal({
        title: '重置演示数据',
        content: '将清空所有预约、取消记录与消息，恢复到初始演示数据。确认重置？',
        confirmText: '确认重置',
        success: async (res) => {
          if (!res.confirm) return
          try {
            await resetDB()
            uni.showToast({ title: '已重置', icon: 'success' })
            setTimeout(() => uni.reLaunch({ url: '/pages/index/index' }), 900)
          } catch (e) {
            uni.showToast({ title: '重置失败，请检查后端服务', icon: 'none' })
          }
        }
      })
    }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 140rpx; }
.hero { background: linear-gradient(135deg, #1a6fb5, #4a97d0); padding: 64rpx 32rpx 88rpx; color: #fff; display: flex; align-items: center; }
.avatar { width: 112rpx; height: 112rpx; border-radius: 50%; background: rgba(255,255,255,0.25); border: 4rpx solid #fff; display: flex; align-items: center; justify-content: center; font-size: 48rpx; font-weight: 700; }
.user-info { margin-left: 24rpx; }
.nickname { font-size: 34rpx; font-weight: 700; }
.verified { font-size: 19rpx; background: rgba(255,255,255,0.25); padding: 4rpx 12rpx; border-radius: 6rpx; margin-left: 10rpx; }
.account { font-size: 22rpx; opacity: 0.85; margin-top: 10rpx; }
.card { background: #fff; border-radius: 16rpx; margin: 20rpx 24rpx; padding: 24rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.stats { display: flex; margin-top: -48rpx; position: relative; z-index: 2; }
.stat { flex: 1; text-align: center; }
.stat-num { font-size: 40rpx; font-weight: 700; color: #1a6fb5; }
.stat-label { font-size: 22rpx; color: #9ca3af; margin-top: 6rpx; }
.menu { padding: 0 24rpx; }
.menu-item { display: flex; align-items: center; padding: 26rpx 0; border-bottom: 2rpx solid #f5f7f9; }
.menu-item:last-child { border-bottom: none; }
.menu-icon { width: 52rpx; height: 52rpx; border-radius: 12rpx; display: flex; align-items: center; justify-content: center; font-size: 28rpx; margin-right: 18rpx; }
.menu-icon.blue { background: #eaf4fd; color: #1a6fb5; } .menu-icon.green { background: #e8f7f0; color: #17a673; } .menu-icon.orange { background: #fff4e2; color: #d48806; } .menu-icon.gray { background: #eef2f6; color: #6b7280; }
.menu-text { flex: 1; font-size: 26rpx; color: #1f2937; }
.arrow { font-size: 34rpx; color: #cbd5e1; }
.badge { background: #e15454; color: #fff; font-size: 18rpx; border-radius: 999rpx; padding: 2rpx 10rpx; margin-right: 10rpx; }
.footer-text { text-align: center; font-size: 20rpx; color: #b0b8c4; line-height: 1.8; margin: 32rpx 0; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 18rpx 24rpx calc(18rpx + env(safe-area-inset-bottom)); }
.primary-btn { background: #1a6fb5; color: #fff; border-radius: 12rpx; height: 80rpx; line-height: 80rpx; font-size: 28rpx; border: none; }
</style>
