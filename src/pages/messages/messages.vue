<template>
  <view class="page">
    <view class="topbar">
      <view class="title">消息通知</view>
      <view class="subtitle">预约结果、取消结果会在这里通知</view>
    </view>

    <view class="action-bar">
      <text class="unread">未读 {{ unreadCount }} 条</text>
      <text class="read-all" @tap="readAll">全部标记已读</text>
    </view>

    <view class="list">
      <view
        class="msg-card card"
        :class="{ unread: m.read_flag === '0' }"
        v-for="m in messages"
        :key="m.msg_id"
        @tap="read(m)">
        <view class="msg-head">
          <text class="msg-title">{{ m.title }}</text>
          <text class="msg-time">{{ fmt(m.send_time) }}</text>
        </view>
        <view class="msg-content">{{ m.content }}</view>
        <view class="msg-foot">
          <text class="msg-type">{{ typeLabel(m.msg_type) }}</text>
          <text class="read-state" v-if="m.read_flag === '0'">未读</text>
          <text class="read-state read" v-else>已读</text>
        </view>
      </view>

      <view class="empty card" v-if="!messages.length">
        <view class="empty-icon">✉</view>
        <view class="empty-text">暂无消息通知</view>
      </view>
    </view>

    <view class="bottom-bar">
      <button class="ghost-btn" @tap="goMine">返回我的</button>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store from '../../store'
import formatDateTime from '../../utils/format'

export default {
  computed: {
    messages() { return db().t_notification.slice() },
    unreadCount() { return this.messages.filter(m => m.read_flag === '0').length }
  },
  methods: {
    typeLabel(t) { return { '01': '预约通知', '02': '取消通知' }[t] || '系统通知' },
    fmt: formatDateTime,
    async read(m) {
      if (m.read_flag === '0') {
        try { await store.markMessageRead(m.msg_id) } catch (e) { /* 标记失败不影响跳转 */ }
      }
      if (m.appointment_id) {
        uni.navigateTo({ url: '/pages/appointment-detail/appointment-detail?id=' + m.appointment_id })
      }
    },
    async readAll() {
      try {
        await store.markAllRead()
        uni.showToast({ title: '已全部标记为已读', icon: 'success' })
      } catch (e) {
        uni.showToast({ title: '标记失败，请检查后端服务', icon: 'none' })
      }
    },
    goMine() { uni.reLaunch({ url: '/pages/mine/mine' }) }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 140rpx; }
.topbar { background: linear-gradient(135deg, #1a6fb5, #4a97d0); padding: 48rpx 32rpx 56rpx; color: #fff; }
.title { font-size: 38rpx; font-weight: 700; }
.subtitle { font-size: 23rpx; opacity: 0.85; margin-top: 10rpx; }
.action-bar { display: flex; justify-content: space-between; align-items: center; margin: 24rpx 28rpx 4rpx; }
.unread { font-size: 23rpx; color: #6b7280; }
.read-all { font-size: 23rpx; color: #1a6fb5; }
.card { background: #fff; border-radius: 16rpx; margin: 20rpx 24rpx; padding: 26rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.msg-card.unread { border-left: 6rpx solid #1a6fb5; }
.msg-head { display: flex; justify-content: space-between; align-items: center; }
.msg-title { font-size: 27rpx; font-weight: 700; color: #1f2937; }
.msg-time { font-size: 20rpx; color: #9ca3af; }
.msg-content { font-size: 23rpx; color: #6b7280; line-height: 1.6; margin-top: 14rpx; }
.msg-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 16rpx; }
.msg-type { font-size: 20rpx; color: #1a6fb5; background: #eaf4fd; padding: 4rpx 12rpx; border-radius: 6rpx; }
.read-state { font-size: 20rpx; color: #e15454; }
.read-state.read { color: #9ca3af; }
.empty { text-align: center; padding: 60rpx 28rpx; }
.empty-icon { font-size: 64rpx; color: #d7e2ec; }
.empty-text { font-size: 25rpx; color: #9ca3af; margin-top: 16rpx; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 18rpx 24rpx calc(18rpx + env(safe-area-inset-bottom)); }
.ghost-btn { background: #fff; color: #1a6fb5; border: 2rpx solid #1a6fb5; border-radius: 12rpx; height: 80rpx; line-height: 76rpx; font-size: 28rpx; }
</style>
