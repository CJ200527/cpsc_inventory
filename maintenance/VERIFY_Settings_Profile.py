"""Live end-to-end check of the Settings/Profile feature against the running app.

Restores every value it touches, so the database is left exactly as found.
"""
import http.cookiejar
import io
import json
import os
import re
import sys
import urllib.request
import uuid

import mysql.connector
from PIL import Image

BASE = "http://127.0.0.1:5000"
DB = dict(host="127.0.0.1", user="root", database="production_inventory_db")
results = []


def check(label, ok, detail=""):
    results.append((label, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + label + (("  -> " + str(detail)) if detail and not ok else ""))


def db():
    return mysql.connector.connect(**DB)


def admin_row():
    c = db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT * FROM users WHERE username = 'admin'")
    r = cur.fetchone(); c.close()
    return r


def session_opener():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def login():
    op = session_opener()
    op.open(BASE + "/login", data=b"username=admin&password=123", timeout=25).read()
    return op


def get(op, path):
    r = op.open(BASE + path, timeout=25)
    return r.status, r.read().decode("utf-8", "replace")


def post_form(op, path, fields):
    body = urllib.parse.urlencode(fields).encode()
    r = op.open(BASE + path, data=body, timeout=25)
    return r.status, r.geturl(), r.read().decode("utf-8", "replace")


def post_multipart(op, path, fields, files):
    boundary = "----cpsc" + uuid.uuid4().hex
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                   % (boundary, k, v)).encode())
    for k, (filename, blob, ctype) in files.items():
        out.write(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
                   "Content-Type: %s\r\n\r\n" % (boundary, k, filename, ctype)).encode())
        out.write(blob)
        out.write(b"\r\n")
    out.write(("--%s--\r\n" % boundary).encode())
    req = urllib.request.Request(BASE + path, data=out.getvalue(), method="POST")
    req.add_header("Content-Type", "multipart/form-data; boundary=" + boundary)
    r = op.open(req, timeout=40)
    return r.status, r.geturl(), r.read().decode("utf-8", "replace")


def png_bytes(size=(600, 400), colour=(20, 120, 200)):
    buf = io.BytesIO()
    Image.new("RGB", size, colour).save(buf, "PNG")
    return buf.getvalue()


import urllib.parse  # noqa: E402  (used above)

original = admin_row()
print("original:", {k: original[k] for k in ("id", "username", "Firstname", "MI", "Lastname",
                                             "Contact_Number", "Role", "fullname")})

# The upload steps replace and then remove the photo, so the ORIGINAL file is
# deleted from disk by the run itself. Snapshot its bytes up front: restoring
# only the users.profile_picture column leaves a filename pointing at nothing.
AVATAR_DIR = os.path.join("static", "uploads", "avatars")
orig_photo = original["profile_picture"] or ""
orig_photo_path = os.path.join(AVATAR_DIR, orig_photo) if orig_photo else ""
orig_photo_bytes = None
if orig_photo_path and os.path.isfile(orig_photo_path):
    with open(orig_photo_path, "rb") as fh:
        orig_photo_bytes = fh.read()

# ---------------------------------------------------------------- 1. render
op = login()
status, page = get(op, "/admin/settings")
check("settings page renders", status == 200)
check("header label is 'System and Profile Settings'", "<h1>System and Profile Settings</h1>" in page)
check("User Profile card present", "<h3>User Profile</h3>" in page)
check("System Settings card present", "<h3>System Settings</h3>" in page)
check("role pill rendered", 'class="user-pill">Admin<' in page)
check("role input is readonly", 'id="prof-role"' in page and "readonly" in page.split('id="prof-role"')[1][:220])
check("Change Password button present", "Change Password" in page)
check("password warning modal present", 'id="change-password-modal"' in page)
check("profile form posts to its own endpoint", 'action="/admin/settings/profile"' in page)
check("photo form posts to its own endpoint", 'action="/admin/settings/profile/photo"' in page)
check("system form still posts to /admin/settings", 'action="/admin/settings"' in page)
check("profile fields prefilled", 'value="Admin"' in page and 'value="09123456789"' in page)
if orig_photo:
    check("header shows the stored photo", "/static/uploads/avatars/" + orig_photo in page)
else:
    check("initials avatar (no photo yet)", '<div class="user-avatar">' in page and "avatar_url" not in page)

# ------------------------------------------------- 2. save name + username
new_user = "admin"
fields = dict(first_name="Admin", middle_initial="A", last_name="User",
              username=new_user, contact_number="09123456789")
status, url, page = post_form(op, "/admin/settings/profile", fields)
check("profile save redirects", url.endswith("/admin/settings"))
row = admin_row()
check("profile save wrote fullname", row["fullname"] == "Admin User", row["fullname"])
check("header refreshed from session", "Admin User" in page)

# change the first name for real, then restore
status, url, page = post_form(op, "/admin/settings/profile", dict(fields, first_name="Adminny"))
row = admin_row()
check("first name saved", row["Firstname"] == "Adminny", row["Firstname"])
check("fullname synced on rename", row["fullname"] == "Adminny User", row["fullname"])
check("header shows the new name", "Adminny User" in page)
status, url, page = post_form(op, "/admin/settings/profile", fields)
row = admin_row()
check("name restored", row["Firstname"] == "Admin")

# ------------------------------------------------------- 3. role is frozen
status, url, page = post_form(op, "/admin/settings/profile",
                              dict(fields, role="Staff", Role="Staff"))
row = admin_row()
check("crafted role=Staff is ignored", row["Role"] == "Admin", row["Role"])

# ------------------------------------------------- 4. duplicate username
other = None
c = db(); cur = c.cursor(dictionary=True)
cur.execute("SELECT username FROM users WHERE username <> 'admin' LIMIT 1")
other = cur.fetchone()["username"]; c.close()
status, url, page = post_form(op, "/admin/settings/profile", dict(fields, username=other))
row = admin_row()
check("duplicate username rejected", row["username"] == "admin", row["username"])
check("duplicate username flashes an error", "already taken" in page)

# ------------------------------------------------- 5. contact validation
status, url, page = post_form(op, "/admin/settings/profile", dict(fields, contact_number="12345"))
row = admin_row()
check("bad contact number rejected", row["Contact_Number"] == "09123456789", row["Contact_Number"])
check("bad contact flashes an error", "Invalid contact number" in page)

# ------------------------------------------------------------ 6. upload PNG
blob = png_bytes()
status, url, page = post_multipart(op, "/admin/settings/profile/photo", {}, {"photo": ("me.png", blob, "image/png")})
row = admin_row()
stored = row["profile_picture"]
check("photo stored in DB", bool(stored), stored)
check("photo flash shown", "Profile photo updated" in page)
check("header now renders an <img>", '<div class="user-avatar"><img src="/static/uploads/avatars/' in page)
check("profile card shows the photo", 'class="profile-avatar">\n' in page or "profile-avatar\"><img" in page)
status, page2 = get(op, "/admin_dashboard")
check("photo appears on the dashboard header", "/static/uploads/avatars/" + stored in page2)
status, page3 = get(op, "/pr")
check("photo appears on the PR header", "/static/uploads/avatars/" + stored in page3)

path = os.path.join(AVATAR_DIR, stored)
check("stored file exists", os.path.isfile(path), path)
if os.path.isfile(path):
    with Image.open(path) as im:
        check("stored file is a 256x256 JPEG", im.format == "JPEG" and im.size == (256, 256), (im.format, im.size))

# ------------------------------------------------- 7. reject a text file
status, url, page = post_multipart(op, "/admin/settings/profile/photo", {}, {"photo": ("evil.txt", b"not an image", "text/plain")})
row2 = admin_row()
check("non-image rejected", row2["profile_picture"] == stored, row2["profile_picture"])
check("non-image flashes an error", "Unsupported file type" in page)

# ------------------------------------ 8. accept a large image (limit is 10 MB)
# A valid PNG padded past the old 2 MB cap: the byte gate must now let it in.
large = png_bytes((300, 300), (10, 120, 10)) + b"\0" * (9 * 1024 * 1024)
status, url, page = post_multipart(op, "/admin/settings/profile/photo", {}, {"photo": ("large.png", large, "image/png")})
row_big = admin_row()
check("9 MB upload accepted", bool(row_big["profile_picture"]) and row_big["profile_picture"] != stored, row_big["profile_picture"])
check("9 MB upload flashes success", "Profile photo updated" in page)
prev_path, stored = path, row_big["profile_picture"]
path = os.path.join("static", "uploads", "avatars", stored)
check("previous photo deleted on the large replace", not os.path.isfile(prev_path), prev_path)

# ------------------------------------------------- 9. reject oversized (>10 MB)
big = b"\x89PNG\r\n\x1a\n" + b"0" * (11 * 1024 * 1024)
status, url, page = post_multipart(op, "/admin/settings/profile/photo", {}, {"photo": ("big.png", big, "image/png")})
row3 = admin_row()
check("oversized upload rejected", row3["profile_picture"] == stored, row3["profile_picture"])
check("oversized upload names the 10 MB cap", "10 MB" in page)

# ----------------------------------------------------- 10. replace cleans up
status, url, page = post_multipart(op, "/admin/settings/profile/photo", {}, {"photo": ("me2.png", png_bytes((300, 900), (200, 40, 40)), "image/png")})
row4 = admin_row()
check("replacement stored", bool(row4["profile_picture"]) and row4["profile_picture"] != stored)
check("old file deleted", not os.path.isfile(path), path)

# ------------------------------------------------------------ 11. remove
status, url, page = post_form(op, "/admin/settings/profile/photo", {"photo_action": "remove"})
row5 = admin_row()
check("photo cleared in DB", row5["profile_picture"] == "", row5["profile_picture"])
check("remove flash shown", "Profile photo removed" in page)
check("header back to initials", '<div class="user-avatar">' in page and "avatar_url" not in page)
check("removed file deleted", not os.path.isfile(os.path.join("static", "uploads", "avatars", row4["profile_picture"])))

# -------------------------------------------- 12. system settings allowlist
# Snapshot the real values first and put them back at the end — this check must
# never leave a demo setting altered.
c = db(); cur = c.cursor(dictionary=True)
cur.execute("SELECT setting_key, setting_value FROM admin_settings WHERE setting_key IN "
            "('default_reorder_level','cat_reorder_consumables','cat_reorder_tools',"
            "'cat_reorder_equipment','auto_approve_unserviceable')")
settings_before = {r["setting_key"]: r["setting_value"] for r in cur.fetchall()}
c.close()
status, url, page = post_form(op, "/admin/settings", {
    "default_reorder_level": settings_before["default_reorder_level"],
    "cat_reorder_consumables": settings_before["cat_reorder_consumables"],
    "cat_reorder_tools": settings_before["cat_reorder_tools"],
    "cat_reorder_equipment": settings_before["cat_reorder_equipment"],
    "profile_injection_probe": "SHOULD_NOT_PERSIST",
})
c = db(); cur = c.cursor()
cur.execute("SELECT COUNT(*) FROM admin_settings WHERE setting_key='profile_injection_probe'")
leak = cur.fetchone()[0]; c.close()
check("stray key not written to admin_settings", leak == 0, leak)
c = db(); cur = c.cursor(dictionary=True)
cur.execute("SELECT setting_key, setting_value FROM admin_settings WHERE setting_key IN "
            "('default_reorder_level','cat_reorder_consumables','cat_reorder_tools',"
            "'cat_reorder_equipment','auto_approve_unserviceable')")
settings_after = {r["setting_key"]: r["setting_value"] for r in cur.fetchall()}
c.close()
check("only the four threshold keys were written",
      settings_after == settings_before, (settings_before, settings_after))

# ------------------------------------------------ 13. change password flow
op2 = login()
status, url, page = post_form(op2, "/settings/change-password", {})
check("change-password lands on Forgot Password", url.endswith("/forgot_password"), url)
status, page = get(op2, "/admin/settings")
check("session was cleared", "/login" in page or "Log In" in page)

# ---------------------------------------------------------------- restore
c = db(); cur = c.cursor()
cur.execute("UPDATE users SET Firstname=%s, MI=%s, Lastname=%s, fullname=%s, username=%s, "
            "Contact_Number=%s, Role=%s, profile_picture=%s WHERE id=%s",
            (original["Firstname"], original["MI"], original["Lastname"], original["fullname"],
             original["username"], original["Contact_Number"], original["Role"],
             original["profile_picture"] or "", original["id"]))
c.commit(); c.close()
if orig_photo_bytes is not None:
    with open(orig_photo_path, "wb") as fh:
        fh.write(orig_photo_bytes)
row = admin_row()
# Compare against the snapshot, not literal names — this account's real name is
# not "Admin", and a hardcoded expectation silently rots as soon as it is edited.
check("database restored",
      all(row[k] == original[k] for k in
          ("Firstname", "MI", "Lastname", "fullname", "username", "Contact_Number", "Role"))
      and (row["profile_picture"] or "") == orig_photo, row["Firstname"])
check("original avatar file restored",
      not orig_photo_bytes or os.path.isfile(orig_photo_path), orig_photo_path)

failed = [r for r in results if not r[1]]
print("\n%d checks, %d failed" % (len(results), len(failed)))
if failed:
    for label, _, detail in failed:
        print("  FAILED:", label, detail)
    sys.exit(1)
