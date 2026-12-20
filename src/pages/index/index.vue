<template>
  <view class="page">
    <!-- 顶部品牌区 -->
    <view class="hero">
      <view class="hero-top">
        <view class="hospital-mark">浙一</view>
        <view class="hospital-name">
          <text class="name-main">浙江大学医学院附属第一医院</text>
          <text class="name-sub">预约挂号 · 官方服务平台</text>
        </view>
      </view>
      <view class="hero-slogan">专业守护，健康同行</view>
    </view>

    <!-- 预约入口卡片 -->
    <view class="booking-card card">
      <view class="card-title-row">
        <view>
          <text class="card-title">门诊预约挂号</text>
          <text class="card-desc">实名预约，按号源时段就诊</text>
        </view>
        <view class="booking-badge">可约</view>
      </view>
      <view class="steps-row">
        <view class="step" v-for="(s, i) in steps" :key="i">
          <view class="step-num">{{ i + 1 }}</view>
          <text class="step-label">{{ s }}</text>
        </view>
      </view>
      <button class="primary-btn big" @tap="startBooking">开始预约挂号</button>
    </view>

    <!-- 快捷入口 -->
    <view class="quick-grid">
      <view class="quick-item card" @tap="go('/pages/appointments/appointments')">
        <view class="quick-icon icon-blue">预</view>
        <text class="quick-label">我的预约</text>
        <text class="quick-desc" v-if="activeCount">{{ activeCount }} 条待就诊</text>
        <text class="quick-desc" v-else>查询预约记录</text>
      </view>
      <view class="quick-item card" @tap="go('/pages/patients/patients')">
        <view class="quick-icon icon-green">人</view>
        <text class="quick-label">就诊人管理</text>
        <text class="quick-desc">本人 / 家属</text>
      </view>
      <view class="quick-item card" @tap="go('/pages/messages/messages')">
        <view class="quick-icon icon-orange">讯</view>
        <text class="quick-label">消息通知</text>
        <text class="quick-desc" v-if="unreadCount">{{ unreadCount }} 条未读</text>
        <text class="quick-desc" v-else>暂无新消息</text>
      </view>
      <view class="quick-item card" @tap="go('/pages/notice/notice')">
        <view class="quick-icon icon-purple">规</view>
        <text class="quick-label">预约须知</text>
        <text class="quick-desc">放号 / 退号规则</text>
      </view>
    </view>

    <!-- 温馨提示 -->
    <view class="tips card">
      <view class="tips-title">温馨提示</view>
      <view class="tips-line"><text class="dot">·</text> 预约须提供真实姓名、身份证号与手机号，实行实名制。</view>
      <view class="tips-line"><text class="dot">·</text> 提前 14 天 15:00 开放号源，法定节假日除外。</view>
      <view class="tips-line"><text class="dot">·</text> 如不能按时就诊，请于就诊日前一天 24:00 前取消。</view>
    </view>

    <AppTabbar current="home" />
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store, { resetFlow } from '../../store'
import AppTabbar from '../../components/AppTabbar.vue'

export default {
  components: { AppTabbar },
  data() {
    return {
      steps: ['选院区', '选科室', '选医生', '选时段', '确认']
    }
  },
  computed: {
    activeCount() {
      return db().t_appointment.filter(a => a.appoint_status === '0').length
    },
    unreadCount() {
      return db().t_notification.filter(m => m.read_flag === '0').length
    }
  },
  methods: {
    go(url) { uni.navigateTo({ url }) },
    startBooking() {
      resetFlow()
      uni.navigateTo({ url: '/pages/notice/notice' })
    }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: calc(140rpx + env(safe-area-inset-bottom)); }
.hero { background: linear-gradient(135deg, #1a6fb5, #2d92d8); padding: 40rpx 32rpx 56rpx; color: #fff; }
.hero-top { display: flex; align-items: center; }
.hospital-mark { width: 88rpx; height: 88rpx; border-radius: 20rpx; background: rgba(255,255,255,0.22); border: 2rpx solid rgba(255,255,255,0.55); display: flex; align-items: center; justify-content: center; font-size: 34rpx; font-weight: 700; letter-spacing: 2rpx; }
.hospital-name { margin-left: 22rpx; display: flex; flex-direction: column; }
.name-main { font-size: 32rpx; font-weight: 700; }
.name-sub { font-size: 22rpx; opacity: 0.85; margin-top: 8rpx; }
.hero-slogan { margin-top: 32rpx; font-size: 24rpx; opacity: 0.9; letter-spacing: 4rpx; }
.card { background: #fff; border-radius: 16rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.06); }
.booking-card { margin: -28rpx 24rpx 24rpx; padding: 32rpx 28rpx; position: relative; z-index: 2; }
.card-title-row { display: flex; justify-content: space-between; align-items: flex-start; }
.card-title { font-size: 34rpx; font-weight: 700; color: #1f2937; display: block; }
.card-desc { font-size: 22rpx; color: #6b7280; display: block; margin-top: 8rpx; }
.booking-badge { background: #e8f7f0; color: #17a673; font-size: 22rpx; padding: 8rpx 18rpx; border-radius: 999rpx; font-weight: 600; }
.steps-row { display: flex; justify-content: space-between; margin: 36rpx 0 32rpx; }
.step { display: flex; flex-direction: column; align-items: center; flex: 1; position: relative; }
.step:not(:last-child)::after { content: ''; position: absolute; top: 22rpx; right: -10rpx; width: 20rpx; height: 2rpx; background: #d7e3ee; }
.step-num { width: 44rpx; height: 44rpx; border-radius: 50%; background: #e8f2fb; color: #1a6fb5; display: flex; align-items: center; justify-content: center; font-size: 24rpx; font-weight: 700; }
.step-label { font-size: 20rpx; color: #6b7280; margin-top: 10rpx; }
.primary-btn { background: #1a6fb5; color: #fff; border-radius: 12rpx; font-size: 30rpx; font-weight: 600; border: none; }
.primary-btn.big { height: 88rpx; line-height: 88rpx; width: 100%; }
.quick-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20rpx; margin: 0 24rpx 24rpx; }
.quick-item { padding: 28rpx; display: flex; flex-direction: column; }
.quick-icon { width: 64rpx; height: 64rpx; border-radius: 16rpx; display: flex; align-items: center; justify-content: center; font-size: 30rpx; font-weight: 700; color: #fff; }
.icon-blue { background: #1a6fb5; } .icon-green { background: #17a673; } .icon-orange { background: #f5a623; } .icon-purple { background: #8b6fd6; }
.quick-label { font-size: 28rpx; font-weight: 700; color: #1f2937; margin-top: 18rpx; }
.quick-desc { font-size: 22rpx; color: #9ca3af; margin-top: 6rpx; }
.tips { margin: 0 24rpx; padding: 28rpx; }
.tips-title { font-size: 28rpx; font-weight: 700; color: #1f2937; margin-bottom: 16rpx; }
.tips-line { font-size: 23rpx; color: #6b7280; line-height: 1.9; }
.dot { color: #1a6fb5; font-weight: 700; margin-right: 8rpx; }
</style>
