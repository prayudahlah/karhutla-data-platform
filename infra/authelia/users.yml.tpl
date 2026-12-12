# Templat akun Authelia. JANGAN menaruh hash asli di file ini.
#
# Render dengan `task sso-config` (python scripts/render_authelia.py).
# Variabel yang dibutuhkan ada di .env:
#   AUTHELIA_VIEWER_PASSWORD_HASH
#   AUTHELIA_ADMIN_PASSWORD_HASH
#
# Buat hash dengan:
#   python -c "from argon2 import PasswordHasher; print(PasswordHasher().hash('sandi-baru'))"
# Kalau hash ditempel ke .env, ganti setiap "$" menjadi "$$".
users:
  viewer:
    displayname: 'Viewer'
    password: '__VIEWER_PASSWORD_HASH__'
    email: 'viewer@karhutla.test'
    groups:
      - 'viewer'

  admin:
    displayname: 'Admin'
    password: '__ADMIN_PASSWORD_HASH__'
    email: 'admin@karhutla.test'
    groups:
      - 'admin'
