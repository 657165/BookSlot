<template>
  <view class="page">
    <view class="stepbar">
      <view class="step active"><text class="num">✓</text>院区</view>
      <view class="line"></view>
      <view class="step active"><text class="num">✓</text>科室</view>
      <view class="line"></view>
      <view class="step active"><text class="num">✓</text>医生</view>
      <view class="line"></view>
      <view class="step active"><text class="num">✓</text>时段</view>
      <view class="line"></view>
      <view class="step active"><text class="num">5</text>确认</view>
    </view>

    <view class="section card">
      <view class="section-title">就诊信息</view>
      <view class="info-row"><text class="label">就诊院区</text><text class="value">{{ campus.campus_name }}</text></view>
      <view class="info-row"><text class="label">就诊地址</text><text class="value sub">{{ campus.campus_addr }}</text></view>
      <view class="info-row"><text class="label">门诊科室</text><text class="value">{{ dept.dept_name }}</text></view>
      <view class="info-row"><text class="label">接诊医生</text><text class="value">{{ doctor.doctor_name }} · {{ doctor.title }}</text></view>
      <view class="info-row"><text class="label">就诊日期</text><text class="value">{{ visitDate }}</text></view>
      <view class="info-row"><text class="label">就诊时段</text><text class="value">{{ periodName }} {{ slot.slot_time }}（第{{ slot.slot_no }}号）</text></view>
      <view class="info-row"><text class="label">诊室</text><text class="value">{{ schedule.room_no }}</text></view>
      <view class="info-row"><text class="label">挂号费</text><text class="value fee">¥{{ schedule.reg_fee ? schedule.reg_fee.toFixed(2) : '0.00' }}</text></view>
    </view>

    <view class="section card">
      <view class="section-title">选择就诊人</view>
      <view class="patient-list">
        <view
          class="patient-item"
          :class="{ selected: flow.patientId === p.patient_id }"
          v-for="p in patients"
          :key="p.patient_id"
          @tap="selectPatient(p)">
          <view class="patient-info">
            <view class="patient-head">
              <text class="patient-name">{{ p.patient_name }}</text>
              <text class="relation">{{ relationLabel(p.relation) }}</text>
              <text class="verified">已实名</text>
            </view>
            <view class="patient-id">身份证 {{ maskId(p.id_card_no) }}</view>
          </view>
          <view class="radio" :class="{ checked: flow.patientId === p.patient_id }">{{ flow.patientId === p.patient_id ? '✓' : '' }}</view>
        </view>
      </view>
      <view class="manage-link" @tap="go('/pages/patients/patients')">管理就诊人 ›</view>
    </view>

    <view class="rules-card card">
      <label class="agree-row" @tap="flow.agreed = !flow.agreed">
        <view class="checkbox" :class="{ checked: flow.agreed }">{{ flow.agreed ? '✓' : '' }}</view>
        <text class="agree-text">我已核对以上信息，并同意《预约挂号须知》，知晓实名预约与取消时限规则</text>
      </label>
      <view class="rules-link" @tap="go('/pages/notice/notice')">查看预约须知 ›</view>
    </view>

    <view class="bottom-bar">
      <button class="primary-btn" :class="{ disabled: !flow.patientId || !flow.agreed || submitting }" @tap="submit">
        {{ submitting ? '提交中...' : '确认预约' }}
      </button>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store, { resetFlow } from '../../store'

export default {
  data() { return { flow: store.state.flow, submitting: false } },
  computed: {
    campus() { return db().t_campus.find(x => x.campus_id === this.flow.campusId) || {} },
    dept() { return db().t_department.find(x => x.dept_id === this.flow.deptId) || {} },
    doctor() { return db().t_doctor.find(x => x.doctor_id === this.flow.doctorId) || {} },
    schedule() { return db().t_schedule.find(x => x.schedule_id === this.flow.scheduleId) || {} },
    slot() { return db().t_slot.find(x => x.slot_id === this.flow.slotId) || {} },
    patients() {
      return db().t_patient.filter(p => p.patient_status === '1')
    },
    visitDate() { return this.schedule.visit_date || '' },
    periodName() { return this.schedule.visit_period === 'A' ? '上午' : this.schedule.visit_period === 'P' ? '下午' : '夜间' }
  },
  methods: {
    go(url) { uni.navigateTo({ url }) },
    relationLabel(r) { return { '1': '本人', '2': '家属', '3': '朋友' }[r] || '' },
    maskId(id) {
      if (!id) return ''
      return id.slice(0, 6) + '********' + id.slice(-4)
    },
    selectPatient(p) { this.flow.patientId = p.patient_id },
    async submit() {
      if (!this.flow.patientId) { uni.showToast({ title: '请选择就诊人', icon: 'none' }); return }
      if (!this.flow.agreed) { uni.showToast({ title: '请勾选同意预约须知', icon: 'none' }); return }
      this.submitting = true
      try {
        const result = await store.bookAppointment()
        if (!result.ok) {
          uni.showModal({ title: '预约失败', content: result.message, showCancel: false })
          return
        }
        const id = result.appointment.appointment_id
        // 预约只锁号，需跳转支付页完成缴费；未支付 15 分钟后自动释放号源
        uni.redirectTo({ url: '/pages/payment/payment?id=' + id })
      } finally {
        this.submitting = false
      }
    }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 140rpx; }
.stepbar { display: flex; align-items: center; justify-content: center; background: #fff; padding: 24rpx 0; }
.step { display: flex; align-items: center; font-size: 20rpx; color: #9ca3af; }
.step.active { color: #1a6fb5; font-weight: 600; }
.step .num { width: 32rpx; height: 32rpx; border-radius: 50%; background: #eef2f6; color: #9ca3af; display: inline-flex; align-items: center; justify-content: center; margin-right: 6rpx; font-size: 18rpx; }
.step.active .num { background: #1a6fb5; color: #fff; }
.line { width: 24rpx; height: 2rpx; background: #e5e7eb; margin: 0 8rpx; }
.card { background: #fff; border-radius: 16rpx; margin: 20rpx 24rpx; padding: 28rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.section-title { font-size: 28rpx; font-weight: 700; color: #1f2937; margin-bottom: 16rpx; }
.info-row { display: flex; justify-content: space-between; align-items: flex-start; padding: 14rpx 0; border-bottom: 2rpx solid #f5f7f9; }
.info-row:last-child { border-bottom: none; }
.label { font-size: 23rpx; color: #9ca3af; flex-shrink: 0; }
.value { font-size: 24rpx; color: #1f2937; font-weight: 600; text-align: right; }
.value.sub { font-weight: 400; color: #6b7280; }
.value.fee { color: #e15454; font-size: 26rpx; }
.patient-item { display: flex; justify-content: space-between; align-items: center; border: 2rpx solid #e8edf2; border-radius: 12rpx; padding: 22rpx; margin-bottom: 16rpx; }
.patient-item.selected { border-color: #1a6fb5; background: #f2f8fd; }
.patient-name { font-size: 27rpx; font-weight: 700; color: #1f2937; }
.relation { font-size: 20rpx; color: #6b7280; background: #eef2f6; padding: 4rpx 10rpx; border-radius: 6rpx; margin-left: 12rpx; }
.verified { font-size: 20rpx; color: #17a673; background: #e8f7f0; padding: 4rpx 10rpx; border-radius: 6rpx; margin-left: 10rpx; }
.patient-id { font-size: 22rpx; color: #9ca3af; margin-top: 8rpx; }
.radio { width: 36rpx; height: 36rpx; border: 2rpx solid #cbd5e1; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 22rpx; }
.radio.checked { background: #1a6fb5; border-color: #1a6fb5; }
.manage-link, .rules-link { font-size: 23rpx; color: #1a6fb5; text-align: center; margin-top: 12rpx; }
.agree-row { display: flex; align-items: flex-start; }
.checkbox { width: 36rpx; height: 36rpx; border: 2rpx solid #cbd5e1; border-radius: 8rpx; flex-shrink: 0; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 24rpx; margin-right: 14rpx; }
.checkbox.checked { background: #1a6fb5; border-color: #1a6fb5; }
.agree-text { font-size: 23rpx; color: #4b5563; line-height: 1.6; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom)); }
.primary-btn { background: #1a6fb5; color: #fff; border-radius: 12rpx; height: 88rpx; line-height: 88rpx; font-size: 30rpx; font-weight: 600; border: none; }
.primary-btn.disabled { background: #b9cfe3; }
</style>
