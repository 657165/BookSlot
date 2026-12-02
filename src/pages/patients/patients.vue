<template>
  <view class="page">
    <view class="topbar">
      <view class="title">就诊人管理</view>
      <view class="subtitle">实名就诊人信息，预约时可直接选择</view>
    </view>

    <view class="list">
      <view class="patient-card card" v-for="p in patients" :key="p.patient_id" @tap="edit(p)">
        <view class="left">
          <view class="avatar">{{ p.patient_name.slice(0, 1) }}</view>
        </view>
        <view class="main">
          <view class="head">
            <text class="name">{{ p.patient_name }}</text>
            <text class="relation">{{ relationLabel(p.relation) }}</text>
            <text class="default-tag" v-if="p.is_default === '1'">默认</text>
            <text class="verified">已实名</text>
            <text class="frozen" v-if="p.patient_status !== '1'">已冻结</text>
          </view>
          <view class="meta">身份证 {{ maskId(p.id_card_no) }}</view>
          <view class="meta">手机号 {{ maskPhone(p.phone) }}</view>
          <view class="meta card-no" v-if="p.card">就诊卡 {{ p.card.card_no }}</view>
        </view>
        <view class="edit-icon">›</view>
      </view>

      <view class="add-card card" @tap="add">
        <text class="plus">＋</text>
        <text>新增就诊人</text>
      </view>
    </view>

    <view class="tip">就诊人信息需与证件一致，实名制挂号，请勿填写虚假信息。</view>

    <view class="bottom-bar">
      <button class="ghost-btn" @tap="goMine">返回我的</button>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store from '../../store'

export default {
  computed: {
    // 后端 /bootstrap 已按账号绑定关系返回 t_patient（含 relation / is_default / card）
    patients() {
      return db().t_patient.slice()
    }
  },
  methods: {
    relationLabel(r) { return { '1': '本人', '2': '家属', '3': '朋友' }[r] || '其他' },
    maskId(id) { return id && id.length > 10 ? id.slice(0, 6) + '********' + id.slice(-4) : id || '-' },
    maskPhone(p) { return p && p.length === 11 ? p.slice(0, 3) + '****' + p.slice(-4) : p || '-' },
    edit(p) { uni.navigateTo({ url: '/pages/patient-edit/patient-edit?id=' + p.patient_id }) },
    add() { uni.navigateTo({ url: '/pages/patient-edit/patient-edit' }) },
    goMine() { uni.reLaunch({ url: '/pages/mine/mine' }) }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 160rpx; }
.topbar { background: linear-gradient(135deg, #1a6fb5, #4a97d0); padding: 48rpx 32rpx 64rpx; color: #fff; }
.title { font-size: 38rpx; font-weight: 700; }
.subtitle { font-size: 23rpx; opacity: 0.85; margin-top: 10rpx; }
.list { padding: 0 24rpx; margin-top: -24rpx; position: relative; z-index: 2; }
.card { background: #fff; border-radius: 16rpx; margin-bottom: 20rpx; padding: 26rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.patient-card { display: flex; align-items: center; }
.avatar { width: 88rpx; height: 88rpx; border-radius: 16rpx; background: linear-gradient(135deg, #1a6fb5, #54a5dd); color: #fff; font-size: 36rpx; font-weight: 700; display: flex; align-items: center; justify-content: center; }
.main { flex: 1; margin-left: 20rpx; }
.head { display: flex; align-items: center; flex-wrap: wrap; gap: 10rpx; }
.name { font-size: 28rpx; font-weight: 700; color: #1f2937; }
.relation { font-size: 19rpx; color: #6b7280; background: #eef2f6; padding: 4rpx 10rpx; border-radius: 6rpx; }
.default-tag { font-size: 19rpx; color: #1a6fb5; background: #eaf4fd; padding: 4rpx 10rpx; border-radius: 6rpx; }
.card-no { color: #1a6fb5; font-family: monospace; }
.verified { font-size: 19rpx; color: #17a673; background: #e8f7f0; padding: 4rpx 10rpx; border-radius: 6rpx; }
.frozen { font-size: 19rpx; color: #e15454; background: #fdeaea; padding: 4rpx 10rpx; border-radius: 6rpx; }
.meta { font-size: 22rpx; color: #9ca3af; margin-top: 8rpx; }
.edit-icon { font-size: 40rpx; color: #cbd5e1; }
.add-card { display: flex; align-items: center; justify-content: center; color: #1a6fb5; font-size: 27rpx; border: 2rpx dashed #a9cbe7; }
.plus { font-size: 36rpx; margin-right: 12rpx; }
.tip { text-align: center; font-size: 21rpx; color: #9ca3af; padding: 10rpx 48rpx; line-height: 1.6; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 18rpx 24rpx calc(18rpx + env(safe-area-inset-bottom)); }
.ghost-btn { background: #fff; color: #1a6fb5; border: 2rpx solid #1a6fb5; border-radius: 12rpx; height: 80rpx; line-height: 76rpx; font-size: 28rpx; }
</style>
