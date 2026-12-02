<template>
  <view class="page">
    <view class="stepbar">
      <view class="step active"><text class="num">1</text>院区</view>
      <view class="line"></view>
      <view class="step active"><text class="num">2</text>科室</view>
      <view class="line"></view>
      <view class="step active"><text class="num">3</text>医生</view>
      <view class="line"></view>
      <view class="step"><text class="num">4</text>时段</view>
    </view>

    <view class="context card">
      <view class="ctx-row"><text class="ctx-label">当前院区</text><text class="ctx-value">{{ campusName }}</text></view>
      <view class="ctx-row"><text class="ctx-label">当前科室</text><text class="ctx-value">{{ deptName }}</text></view>
    </view>

    <view class="doctor-list">
      <view class="doctor-card card" v-for="doc in doctors" :key="doc.doctor_id" @tap="selectDoctor(doc)">
        <view class="doc-left">
          <view class="avatar">{{ doc.doctor_name.slice(0, 1) }}</view>
        </view>
        <view class="doc-main">
          <view class="doc-head">
            <text class="doc-name">{{ doc.doctor_name }}</text>
            <text class="doc-title">{{ doc.title }}</text>
            <text class="level" :class="'level-' + doc.doctor_level">{{ levelLabel(doc.doctor_level) }}</text>
          </view>
          <view class="doc-skill">擅长：{{ doc.skill }}</view>
          <view class="doc-foot">
            <text class="fee">挂号费 ¥{{ doc.fee.toFixed(2) }}</text>
            <text class="next">查看排班 ›</text>
          </view>
        </view>
      </view>
      <view class="empty card" v-if="!doctors.length">
        <text>该科室暂无可预约医生</text>
      </view>
    </view>

    <view class="bottom-bar">
      <button class="ghost-btn" @tap="back">上一步</button>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store from '../../store'

export default {
  data() { return { flow: store.state.flow } },
  computed: {
    campusName() {
      const c = db().t_campus.find(x => x.campus_id === this.flow.campusId)
      return c ? c.campus_name : ''
    },
    deptName() {
      const d = db().t_department.find(x => x.dept_id === this.flow.deptId)
      return d ? d.dept_name : ''
    },
    doctors() {
      return db().t_doctor.filter(d => d.dept_id === this.flow.deptId && d.status === '1')
    }
  },
  methods: {
    levelLabel(l) { return { '1': '普通号', '2': '专家号', '3': '特需号' }[l] || '号' },
    selectDoctor(doc) {
      this.flow.doctorId = doc.doctor_id
      this.flow.scheduleId = ''
      this.flow.slotId = ''
      uni.navigateTo({ url: '/pages/schedule/schedule' })
    },
    back() { uni.navigateBack() }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 140rpx; }
.stepbar { display: flex; align-items: center; justify-content: center; background: #fff; padding: 24rpx 0; }
.step { display: flex; align-items: center; font-size: 22rpx; color: #9ca3af; }
.step.active { color: #1a6fb5; font-weight: 600; }
.step .num { width: 34rpx; height: 34rpx; border-radius: 50%; background: #eef2f6; color: #9ca3af; display: inline-flex; align-items: center; justify-content: center; margin-right: 8rpx; font-size: 20rpx; }
.step.active .num { background: #1a6fb5; color: #fff; }
.line { width: 36rpx; height: 2rpx; background: #e5e7eb; margin: 0 12rpx; }
.card { background: #fff; border-radius: 16rpx; margin: 20rpx 24rpx; padding: 28rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.context { padding: 22rpx 28rpx; }
.ctx-row { display: flex; justify-content: space-between; padding: 6rpx 0; }
.ctx-label { font-size: 23rpx; color: #9ca3af; }
.ctx-value { font-size: 24rpx; color: #1f2937; font-weight: 600; }
.doctor-list { margin-top: 4rpx; }
.doctor-card { display: flex; padding: 28rpx; }
.avatar { width: 96rpx; height: 96rpx; border-radius: 16rpx; background: linear-gradient(135deg, #1a6fb5, #54a5dd); color: #fff; font-size: 40rpx; font-weight: 700; display: flex; align-items: center; justify-content: center; }
.doc-main { flex: 1; margin-left: 22rpx; }
.doc-head { display: flex; align-items: center; flex-wrap: wrap; gap: 12rpx; }
.doc-name { font-size: 30rpx; font-weight: 700; color: #1f2937; }
.doc-title { font-size: 22rpx; color: #6b7280; }
.level { font-size: 20rpx; padding: 4rpx 12rpx; border-radius: 6rpx; }
.level-1 { background: #eef2f6; color: #6b7280; } .level-2 { background: #fff4e2; color: #d48806; } .level-3 { background: #fdeaea; color: #e15454; }
.doc-skill { font-size: 23rpx; color: #6b7280; margin-top: 12rpx; line-height: 1.5; }
.doc-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 16rpx; }
.fee { font-size: 23rpx; color: #1a6fb5; font-weight: 600; }
.next { font-size: 23rpx; color: #1a6fb5; }
.empty { text-align: center; padding: 48rpx; color: #9ca3af; font-size: 24rpx; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom)); }
.ghost-btn { background: #fff; color: #1a6fb5; border: 2rpx solid #1a6fb5; border-radius: 12rpx; height: 80rpx; line-height: 76rpx; font-size: 28rpx; }
</style>
