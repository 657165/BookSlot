"""鉴权模块自检：密码哈希、JWT、app 导入。"""
import auth

h = auth.hash_password("123456")
print("HASH_OK", h.startswith("pbkdf2_sha256$"),
      auth.verify_password("123456", h), auth.verify_password("wrong", h))

t = auth.patient_token("18800006362", "P20260001")
p = auth.decode_token(t)
print("TOKEN_OK", p["role"], p["account_no"], p["patient_id"])
print("TAMPER", auth.decode_token(t + "x"))

at = auth.admin_token("admin")
print("ADMIN_TOKEN", auth.decode_token(at)["role"])

import app, admin_app  # noqa: E402
print("APP_IMPORT_OK", len(app.app.routes), len(admin_app.app.routes))
