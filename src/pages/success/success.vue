<template>
  <view class="page">
    <view class="success-hero">
      <view class="success-icon">✓</view>
      <view class="success-title">预约成功</view>
      <view class="success-sub">请按预约时间前往就诊，无需取号（线下就诊环节不在本次范围）</view>
    </view>

    <view class="receipt card" v-if="appointment">
      <view class="receipt-head">
        <text class="receipt-title">预约凭单</text>
        <text class="status-badge">待就诊</text>
      </view>
      <view class="info-row"><text class="label">预约编号</text><text class="value code">{{ appointment.appointment_id }}</text></view>
      <view class="info-row"><text class="label">就诊人</text><text class="value">{{ patient.patient_name }}</text></view>
      <view class="info-row"><text class="label">就诊院区</text><text class="value">{{ campus.campus_name }}</text></view>
      <view class="info-row"><text class="label">门诊科室</text><text class="value">{{ dept.dept_name }}</text></view>
      <view class="info-row"><text class="label">接诊医生</text><text class="value">{{ doctor.doctor_name }} · {{ doctor.title }}</text></view>
      <view class="info-row"><text class="label">就诊时间</text><text class="value">{{ appointment.visit_date }} {{ periodName }} {{ appointment.slot_time }}</text></view>
      <view class="info-row"><text class="label">挂号费</text><text class="value fee">¥{{ appointment.reg_fee ? appointment.reg_fee.toFixed(2) : '0.00' }}</text></view>
      <view class="notice-box">温馨提示：请于就诊日前一天24:00前如需取消可在线办理；逾期不可线上取消。</view>
    </view>

    <view class="btn-group">
      <button class="ghost-btn" @tap="go('/pages/appointments/appointments')">查看我的预约</button>
      <button class="primary-btn" @tap="goHome">返回首页</button>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'

export default {
  data() { return { id: '' } },
  computed: {
    appointment() { return db().t_appointment.find(a => a.appointment_id === this.id) },
    patient() { return db().t_patient.find(p => p.patient_id === this.appointment.patient_id) || {} },
    campus() { return db().t_campus.find(c => c.campus_id === this.appointment.campus_id) || {} },
    dept() { return db().t_department.find(d => d.dept_id === this.appointment.dept_id) || {} },
    doctor() { return db().t_doctor.find(d => d.doctor_id === this.appointment.doctor_id) || {} },
    periodName() { return this.appointment.visit_period === 'A' ? '上午' : this.appointment.visit_period === 'P' ? '下午' : '夜间' }
  },
  onLoad(options) { this.id = options.id || '' },
  methods: {
    go(url) { uni.navigateTo({ url }) },
    goHome() { uni.reLaunch({ url: '/pages/index/index' }) }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 60rpx; }
.success-hero { background: linear-gradient(135deg, #17a673, #38c48f); padding: 56rpx 32rpx 72rpx; text-align: center; color: #fff; }
.success-icon { width: 96rpx; height: 96rpx; border-radius: 50%; background: rgba(255,255,255,0.25); border: 4rpx solid #fff; display: flex; align-items: center; justify-content: center; font-size: 52rpx; margin: 0 auto 20rpx; }
.success-title { font-size: 36rpx; font-weight: 700; }
.success-sub { font-size: 22rpx; opacity: 0.9; margin-top: 14rpx; line-height: 1.6; }
.receipt { background: #fff; border-radius: 16rpx; margin: -32rpx 24rpx 24rpx; padding: 32rpx 28rpx; position: relative; z-index: 2; box-shadow: 0 8rpx 30rpx rgba(0,0,0,0.06); }
.receipt-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12rpx; }
.receipt-title { font-size: 30rpx; font-weight: 700; color: #1f2937; }
.status-badge { font-size: 22rpx; color: #17a673; background: #e8f7f0; padding: 8rpx 18rpx; border-radius: 999rpx; font-weight: 600; }
.info-row { display: flex; justify-content: space-between; padding: 14rpx 0; border-bottom: 2rpx solid #f5f7f9; }
.info-row:last-of-type { border-bottom: none; }
.label { font-size: 23rpx; color: #9ca3af; }
.value { font-size: 24rpx; color: #1f2937; font-weight: 600; text-align: right; }
.value.code { font-size: 22rpx; color: #1a6fb5; }
.value.fee { color: #e15454; }
.notice-box { background: #fff8e8; color: #b7791f; font-size: 22rpx; line-height: 1.6; padding: 20rpx; border-radius: 10rpx; margin-top: 20rpx; }
.btn-group { display: flex; gap: 20rpx; margin: 0 24rpx; }
.ghost-btn { flex: 1; background: #fff; color: #1a6fb5; border: 2rpx solid #1a6fb5; border-radius: 12rpx; height: 84rpx; line-height: 80rpx; font-size: 27rpx; }
.primary-btn { flex: 1; background: #1a6fb5; color: #fff; border-radius: 12rpx; height: 84rpx; line-height: 84rpx; font-size: 27rpx; border: none; }
</style>
