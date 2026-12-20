<template>
  <view class="page">
    <view class="topbar">
      <view class="title">{{ id ? '编辑就诊人' : '新增就诊人' }}</view>
      <view class="subtitle">请填写与证件一致的真实信息</view>
    </view>

    <view class="form card">
      <view class="form-item">
        <text class="form-label">姓名 <text class="required">*</text></text>
        <input class="form-input" v-model="form.patient_name" placeholder="请输入真实姓名" />
      </view>
      <view class="form-item">
        <text class="form-label">证件类型</text>
        <view class="picker-value">居民身份证</view>
      </view>
      <view class="form-item">
        <text class="form-label">身份证号 <text class="required">*</text></text>
        <input class="form-input" v-model="form.id_card_no" :disabled="!!id"
          placeholder="请输入18位身份证号" maxlength="18" />
      </view>
      <view class="form-item" v-if="id">
        <text class="form-label"></text>
        <text class="form-hint">证件号不可修改</text>
      </view>
      <view class="form-item">
        <text class="form-label">手机号 <text class="required">*</text></text>
        <input class="form-input" v-model="form.phone" type="tel" placeholder="请输入11位手机号" maxlength="11" />
      </view>
      <view class="form-item">
        <text class="form-label">性别</text>
        <view class="picker-value">{{ idInfo.ok ? (idInfo.gender === '1' ? '男' : '女') : '由身份证自动识别' }}</view>
      </view>
      <view class="form-item">
        <text class="form-label">出生日期</text>
        <view class="picker-value">{{ idInfo.ok ? idInfo.birth : '由身份证自动识别' }}</view>
      </view>
      <view class="form-item">
        <text class="form-label">与本人关系</text>
        <radio-group class="radio-group" @change="form.relation = $event.detail.value">
          <label class="radio-label"><radio value="1" :checked="form.relation === '1'" />本人</label>
          <label class="radio-label"><radio value="2" :checked="form.relation === '2'" />家属</label>
          <label class="radio-label"><radio value="3" :checked="form.relation === '3'" />朋友</label>
        </radio-group>
      </view>
    </view>

    <view class="agreement card">
      <label @tap="agreed = !agreed">
        <view class="checkbox" :class="{ checked: agreed }">{{ agreed ? '✓' : '' }}</view>
        <text>我已阅读并同意《实名制就诊协议》，保证所填信息真实有效</text>
      </label>
    </view>

    <view class="bottom-bar">
      <button class="primary-btn" @tap="save">{{ id ? '保存修改' : '确认新增' }}</button>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store, { canSetSelf } from '../../store'
import { isValidPhone, parseIdCard } from '../../utils/idcard'

export default {
  data() {
    return {
      id: '',
      agreed: false,
      form: {
        patient_name: '', id_card_no: '', phone: '', relation: '2'
      }
    }
  },
  computed: {
    idInfo() {
      return parseIdCard(this.form.id_card_no)
    }
  },
  onLoad(options) {
    this.id = options.id || ''
    uni.setNavigationBarTitle({ title: this.id ? '编辑就诊人' : '新增就诊人' })
    if (this.id) {
      const p = db().t_patient.find(x => x.patient_id === this.id)
      if (p) {
        this.form.patient_name = p.patient_name
        this.form.id_card_no = p.id_card_no
        this.form.phone = p.phone
        this.form.relation = p.relation || '2'
      }
    }
  },
  methods: {
    async save() {
      const f = this.form
      const name = f.patient_name.trim()
      if (!name) { uni.showToast({ title: '请输入姓名', icon: 'none' }); return }
      const idCheck = parseIdCard(f.id_card_no)
      if (!idCheck.ok) { uni.showToast({ title: idCheck.message, icon: 'none' }); return }
      if (!isValidPhone(f.phone)) { uni.showToast({ title: '请输入正确的 11 位手机号', icon: 'none' }); return }
      if (!this.agreed) { uni.showToast({ title: '请勾选实名制协议', icon: 'none' }); return }
      if (f.relation === '1' && !canSetSelf(this.id)) {
        uni.showToast({ title: '已存在本人，不能重复添加', icon: 'none' }); return
      }
      // 性别 / 出生日期由后端按身份证号统一推导（与注册一致）
      const payload = {
        patient_name: name,
        phone: f.phone.trim(),
        relation: f.relation
      }
      try {
        if (this.id) {
          await store.updatePatient(this.id, payload)
          uni.showToast({ title: '修改成功', icon: 'success' })
        } else {
          await store.addPatient({ ...payload, id_card_no: f.id_card_no.trim().toUpperCase() })
          uni.showToast({ title: '新增成功', icon: 'success' })
        }
        setTimeout(() => uni.navigateBack(), 1000)
      } catch (e) {
        const msg = e.code === 'DUPLICATE_ID' ? '该身份证号已存在' : (e.message || '保存失败，请检查后端服务')
        uni.showModal({ title: '保存失败', content: msg, showCancel: false })
      }
    }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 140rpx; }
.topbar { background: linear-gradient(135deg, #1a6fb5, #4a97d0); padding: 48rpx 32rpx 64rpx; color: #fff; }
.title { font-size: 38rpx; font-weight: 700; }
.subtitle { font-size: 23rpx; opacity: 0.85; margin-top: 10rpx; }
.card { background: #fff; border-radius: 16rpx; margin: 24rpx; padding: 12rpx 28rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.form { margin-top: -24rpx; position: relative; z-index: 2; }
.form-item { display: flex; align-items: center; justify-content: space-between; padding: 24rpx 0; border-bottom: 2rpx solid #f5f7f9; }
.form-item:last-child { border-bottom: none; }
.form-label { font-size: 25rpx; color: #4b5563; flex-shrink: 0; }
.required { color: #e15454; }
.form-input { flex: 1; text-align: right; font-size: 25rpx; color: #1f2937; margin-left: 24rpx; }
.form-input[disabled] { color: #9ca3af; }
.form-hint { flex: 1; text-align: right; font-size: 21rpx; color: #9ca3af; }
.picker-value { font-size: 25rpx; color: #1f2937; }
.radio-group { display: flex; gap: 24rpx; }
.radio-label { font-size: 24rpx; color: #4b5563; display: flex; align-items: center; }
.agreement { padding: 24rpx 28rpx; display: flex; align-items: flex-start; font-size: 23rpx; color: #4b5563; }
.agreement label { display: flex; align-items: flex-start; }
.checkbox { width: 34rpx; height: 34rpx; border: 2rpx solid #cbd5e1; border-radius: 8rpx; flex-shrink: 0; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 22rpx; margin-right: 14rpx; }
.checkbox.checked { background: #1a6fb5; border-color: #1a6fb5; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom)); }
.primary-btn { background: #1a6fb5; color: #fff; border-radius: 12rpx; height: 88rpx; line-height: 88rpx; font-size: 30rpx; font-weight: 600; border: none; }
</style>
