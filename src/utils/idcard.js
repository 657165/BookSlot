// 身份证 / 手机号校验：与后端 backend/validators.py 保持同一套规则
// （15 位或 18 位，18 位校验 GB 11643 加权校验位与出生日期）

const WEIGHTS = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
const CHECKS = '10X98765432'

export function parseIdCard(value) {
  const s = String(value || '').trim().toUpperCase()
  if (!/^(\d{15}|\d{17}[\dX])$/.test(s)) {
    return { ok: false, message: '身份证号格式不正确' }
  }
  let birth
  let gender
  if (s.length === 15) {
    birth = '19' + s.slice(6, 12)
    gender = Number(s[14]) % 2 ? '1' : '2'
  } else {
    let sum = 0
    for (let i = 0; i < 17; i++) sum += Number(s[i]) * WEIGHTS[i]
    if (CHECKS[sum % 11] !== s[17]) {
      return { ok: false, message: '身份证号校验位不正确' }
    }
    birth = s.slice(6, 14)
    gender = Number(s[16]) % 2 ? '1' : '2'
  }
  birth = `${birth.slice(0, 4)}-${birth.slice(4, 6)}-${birth.slice(6, 8)}`
  const [y, m, d] = birth.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d) {
    return { ok: false, message: '身份证号中的出生日期无效' }
  }
  return { ok: true, birth, gender, message: '' }
}

export function isValidPhone(value) {
  return /^1[3-9]\d{9}$/.test(String(value || '').trim())
}
