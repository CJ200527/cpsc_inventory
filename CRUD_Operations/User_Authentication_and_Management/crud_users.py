"""crud_users.py — User accounts, login and self-service profile data layer.

WHAT THIS FILE DOES
    Every database read/write about a USER: signing up, logging in, resetting a
    password, the Admin Users page, the profile card on both Settings pages and
    the avatar filename stored on the row.

WHO CALLS IT
    App.py: /login, /logout, /register, /forgot_password, /admin/users/*,
    /admin/settings/profile, /admin/settings/profile/photo,
    /settings/change-password, and the header/bell context processor.

FUNCTION MAP (read in this order)
    Passwords:  _is_password_hash, _hash_password, _password_matches
    Accounts:   register_user, login_user, reset_password_verified
    Admin list: get_all_users_filtered
    Decisions:  approve_user, reject_user, deactivate_user, get_user_status,
                delete_user
    Editing:    update_user_info, verify_user_password
    Startup:    ensure_user_profile_columns, ensure_user_email_column,
                ensure_password_column_capacity,
                migrate_plaintext_passwords
    Profile:    get_user_profile, update_own_profile, set_profile_picture

THE Approved_By CODE (the single most important field here)
    1  = Active       -> the ONLY value that can log in
    0  = Pending      (also NULL) -> registered but not approved yet
    2  = Rejected     -> a sign-up an Admin refused; re-approving restores access
    3  = Deactivated  -> was active, an Admin revoked access; re-approving
                         (set back to 1) restores it
    A new registration always starts at 0, so self-registered Admins/Staff
    still wait for an existing Admin to approve them. Rejecting and
    deactivating both block login; they differ in intent — Rejected is "this
    sign-up is refused", Deactivated is "this account is switched off".
    The column is tinyint(1), which stores 3 fine: no migration is needed.

USERNAME AND PASSWORD RULES
    * Username lookup uses BINARY, i.e. it is CASE-SENSITIVE: "Admin" and
      "admin" are two different accounts. A UNIQUE index (uq_users_username)
      backs this up in the database.
    * Passwords are stored as Werkzeug hashes (scrypt). A row written before
      hashing existed still holds plaintext: _password_matches() accepts it
      once and login_user() immediately rewrites it as a hash.
    * Never write plaintext for a new password - always go through
      _hash_password().

CHANGE HERE
    * Default role on sign-up .......... register_user(role="Staff").
    * Contact-number uniqueness ........ the Contact_Number check in
                                          register_user (households can share a
                                          number, so this is a policy choice).
    * Username case sensitivity ........ every "BINARY username" occurrence.
    * Login gate ....................... `int(user.get('Approved_By', 0)) != 1`
                                          in login_user.
    * Profile column names ............. ensure_user_profile_columns().

WATCH OUT
    * A role is NEVER accepted from a profile form. update_own_profile() has no
      Role column in its UPDATE, so a crafted role field is a no-op.
    * delete_user() blocks deleting yourself and blocks accounts that own
      transaction history (the FK would break). Deactivate, do not delete.
    * Passwords are compared in constant time (hmac.compare_digest) for the
      legacy path - do not replace that with ==.
"""

import hmac

from werkzeug.security import check_password_hash, generate_password_hash

from core.db import get_db_connection


# --- Password helpers (hashing + legacy plaintext compatibility) ---
_HASH_PREFIXES = ("scrypt:", "pbkdf2:", "argon2")


def _is_password_hash(value):
    """True when `value` is already a Werkzeug password hash."""
    return isinstance(value, str) and value.startswith(_HASH_PREFIXES)


def _hash_password(password):
    return generate_password_hash(password)


def _password_matches(stored, password):
    """Constant-time check that also accepts one legacy plaintext row."""
    if not stored or not password:
        return False
    if _is_password_hash(stored):
        try:
            return check_password_hash(stored, password)
        except (ValueError, TypeError):
            return False
    return hmac.compare_digest(str(stored), str(password))

# --- 1. CREATE: Register New User ---
# CHANGE HERE: role="Staff" is what a self-registered account gets. Change it
# only if a new sign-up should default to something else; an Admin still has
# to approve the account before it can log in.
def register_user(first_name, middle_initial, last_name, username, password, role="Staff", contact_number="", email=""):
    """Inserts a new user record (Approved_By = 0 by default). Case-sensitive username & unique contact check."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Case-Sensitive Username Check
        cursor.execute("SELECT id FROM users WHERE BINARY username = %s", (username,))
        if cursor.fetchone():
            print(f"Username already exists (case-sensitive): {username}")
            return False
        # Unique Contact Number Validation
        cursor.execute("SELECT id FROM users WHERE Contact_Number = %s", (contact_number,))
        if cursor.fetchone():
            print(f"Contact number already exists: {contact_number}")
            return False

        query = """
        INSERT INTO users (Firstname, MI, Lastname, fullname, username, password, Role, Contact_Number, Email, Approved_By)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 0);
        """
        fullname = f"{first_name} {last_name}"
        cursor.execute(query, (first_name, middle_initial, last_name, fullname, username, _hash_password(password), role, contact_number, email))
        conn.commit()
        return True
    except Exception as err:
        print(f"Error registering user: {err}")
        try:
            conn.rollback()
        except Exception:
            pass
        return False
    finally:
        cursor.close()
        conn.close()

# --- 2. READ: Authenticate Login ---
def login_user(username, password):
    """Verifies credentials case-sensitive and checks if approved by Admin.

    Accepts a Werkzeug hash and, for rows written before hashing existed, the
    old plaintext value. A successful plaintext login immediately rewrites that
    row as a hash, so the plaintext secret stops existing after first use.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    query = "SELECT * FROM users WHERE BINARY username = %s;"
    cursor.execute(query, (username,))
    user = cursor.fetchone()

    if user and _password_matches(user.get("password"), password):
        if not _is_password_hash(user.get("password") or ""):
            try:
                cursor.execute(
                    "UPDATE users SET password = %s WHERE id = %s;",
                    (_hash_password(password), user["id"]),
                )
                conn.commit()
            except Exception as err:
                print(f"[login_user] password upgrade skipped: {err}")
                try:
                    conn.rollback()
                except Exception:
                    pass
    else:
        user = None

    cursor.close()
    conn.close()

    # CHANGE HERE: the login gate. Only Approved_By == 1 gets a session.
    # Anything missing/blank counts as 0 (Pending) and is refused.
    if not user or int(user.get('Approved_By', 0) or 0) != 1:
        return None

    return user

# --- UPDATE: Reset Password using Username + Contact + Email Verification ---
def reset_password_verified(username, contact_number, email, new_password, reason=""):
    """
    Verifies username + contact number + registered email, then sets the new
    password AND deactivates the account (Approved_By = 3) so an Admin must
    review it. The reason the user typed is stored for that review.

    Returns (ok, message). ok=False carries a plain sentence for the person
    resetting; a missing registered email is reported separately so they know
    an Admin has to do it instead of guessing at their details.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    query_check = ("SELECT id, Email FROM users "
                   "WHERE BINARY username = %s AND Contact_Number = %s;")
    cursor.execute(query_check, (username, contact_number))
    user = cursor.fetchone()

    if not user:
        cursor.close()
        conn.close()
        return False, ("Verification failed! Username, Contact Number and "
                       "Email do not match our records.")

    stored_email = (user.get("Email") or "").strip()
    if not stored_email:
        cursor.close()
        conn.close()
        return False, ("This account has no registered email on file. "
                       "Ask an Admin to reset the password instead.")
    if stored_email.lower() != (email or "").strip().lower():
        cursor.close()
        conn.close()
        return False, ("Verification failed! Username, Contact Number and "
                       "Email do not match our records.")

    query_update = ("UPDATE users SET password = %s, Approved_By = 3, "
                    "Reset_Reason = %s, Reset_At = NOW() WHERE id = %s;")
    cursor.execute(query_update, (_hash_password(new_password),
                                  (reason or "").strip()[:255], user["id"]))
    conn.commit()

    cursor.close()
    conn.close()
    return True, ""

# --- 3. READ: Advanced Search & Date Filter for User Management ---
def get_all_users_filtered(search_query="", date_filter="All", custom_date="", date_from="", date_to="",
                           approval_filter="All", role_filter="All"):
    """
    Fetches users matching a multi-field search and date range filters.
    Excludes password from results for security.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Base query selecting all non-sensitive user fields
    sql = """
        SELECT id AS user_id, Firstname AS first_name, MI AS middle_initial,
            Lastname AS last_name, username, Role AS role,
            Contact_Number AS contact_number, COALESCE(Email, '') AS email,
            Approved_By AS is_approved,
            created_at
        FROM users
    WHERE 1=1
    """
    params = []

    # A. Search Filter (Matches ID, names, username, role, or contact number)
    if search_query:
        search_pattern = f"%{search_query}%"
        sql += """ AND (
            id LIKE %s OR
            Firstname LIKE %s OR
            MI LIKE %s OR
            Lastname LIKE %s OR
            username LIKE %s OR 
            Role LIKE %s OR
            Contact_Number LIKE %s
        )"""
        params.extend([search_pattern] * 7)

    # B. Date Filters (explicit range wins over presets)
    if date_from and date_to:
        sql += " AND DATE(created_at) BETWEEN %s AND %s"
        params.extend([date_from, date_to])
    elif date_filter == "Today":
        sql += " AND DATE(created_at) = CURDATE()"
    elif date_filter == "Last Month":
        sql += " AND created_at >= DATE_SUB(CURDATE(), INTERVAL 1 MONTH)"
    elif date_filter == "Last Year":
        sql += " AND created_at >= DATE_SUB(CURDATE(), INTERVAL 1 YEAR)"
    elif date_filter == "Custom" and custom_date:
        sql += " AND DATE(created_at) = %s"
        params.append(custom_date)

    # C. Approval + Role Filters (1 active, 0/NULL pending, 2 rejected,
    # 3 deactivated)
    # CHANGE HERE: the four decision buckets used by the Users page KPI cards
    # and its Approval filter.
    if approval_filter == "Approved":
        sql += " AND Approved_By = 1"
    elif approval_filter == "Pending":
        sql += " AND (Approved_By = 0 OR Approved_By IS NULL)"
    elif approval_filter == "Rejected":
        sql += " AND Approved_By = 2"
    elif approval_filter == "Deactivated":
        sql += " AND Approved_By = 3"
    if role_filter in ("Admin", "Staff"):
        sql += " AND Role = %s"
        params.append(role_filter)

    sql += " ORDER BY id DESC;"

    cursor.execute(sql, tuple(params))
    users = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return users

# --- 4. UPDATE: Approval state ------------------------------------------------
# Every transition is guarded in the data layer, the same shape as
# set_pr_status(): the target state is validated by the caller, the CURRENT
# state sits in the WHERE, and rowcount == 0 is a refusal (nothing written),
# so a replayed or hand-crafted POST cannot move an account out of a state the
# page would never offer. One writer per direction:
#   approve_user     -> 1  from Pending / Rejected / Deactivated
#   reject_user      -> 2  from Pending only
#   deactivate_user  -> 3  from Active only
STATUS_PENDING = 0
STATUS_ACTIVE = 1
STATUS_REJECTED = 2
STATUS_DEACTIVATED = 3


def _set_approval_status(user_id, new_status, allowed_from, allow_null=False):
    """Move one account to `new_status` only from an allowed current state."""
    clause = "Approved_By IN (%s)" % ", ".join(["%s"] * len(allowed_from))
    if allow_null:
        clause = "(Approved_By IS NULL OR %s)" % clause
    sql = "UPDATE users SET Approved_By = %%s WHERE id = %%s AND %s" % clause
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, (new_status, user_id) + tuple(allowed_from))
        changed = cursor.rowcount
        conn.commit()
        cursor.close()
    finally:
        conn.close()
    return changed == 1


def get_user_status(user_id):
    """Current Approved_By code for one account, or None when it vanished.

    NULL is normalised to 0 (Pending) so callers never compare against None.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT Approved_By FROM users WHERE id = %s", (user_id,))
        row = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()
    if not row:
        return None
    return int(row[0] or 0)


def approve_user(user_id):
    """Give the account access: Pending, Rejected or Deactivated -> Active.

    Returns True only when the row actually moved.
    """
    return _set_approval_status(
        user_id, STATUS_ACTIVE,
        (STATUS_PENDING, STATUS_REJECTED, STATUS_DEACTIVATED), allow_null=True)


def reject_user(user_id):
    """Refuse a Pending sign-up: Pending -> Rejected (login stays blocked).

    Deliberately NOT offered for an active account — that direction is
    deactivate_user, so the two intents never blur together.
    """
    return _set_approval_status(user_id, STATUS_REJECTED, (STATUS_PENDING,),
                                allow_null=True)


def deactivate_user(user_id, requester_id=None):
    """Revoke access for an Active account: Active -> Deactivated.

    Deactivating yourself is refused in the data layer as well as the route,
    so the last Admin cannot lock the system out. Returns True only when the
    row actually changed.
    """
    if requester_id is not None and int(requester_id) == int(user_id):
        return False
    return _set_approval_status(user_id, STATUS_DEACTIVATED, (STATUS_ACTIVE,))


# --- 5. DELETE: Remove User Account ---
def delete_user(user_id, requester_id=None):
    """Permanently deletes a user account unless protected.

    Guards (no writes on abort):
    1. Cannot delete your own logged-in account (requester_id match).
    2. Account owning transaction history (PRs, PR lines, IARs, IAR lines,
       ledger rows, withdrawals, returns, stock movements) is blocked —
       a naked DELETE would FK-crash mid-demo otherwise.
    Returns (ok, code, info) mirroring delete_product().
    """
    conn = None
    cursor = None
    try:
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            return False, "error", "Invalid user reference."
        if requester_id is not None:
            try:
                if int(requester_id) == uid:
                    return False, "self_delete", "Action Denied: you cannot delete your own account."
            except (TypeError, ValueError):
                pass
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT username FROM users WHERE id = %s;", (uid,))
        row = cursor.fetchone()
        if not row:
            return False, "not_found", "User not found — nothing was deleted."
        label = "USR-%03d (%s)" % (uid, row[0])
        history_checks = [
            ("purchase_requests", "user_id", "Purchase Requests"),
            ("pr_items", "user_id", "PR lines"),
            ("iar", "user_id", "IARs"),
            ("iar_items", "user_id", "IAR lines"),
            ("items", "user_id", "Inventory ledger"),
            ("withdraw", "user_id", "Withdrawals"),
            ("`return`", "user_id", "Returns"),
            ("stock_movements", "user_id", "Stock movements"),
        ]
        for table, column, scope in history_checks:
            cursor.execute(f"SELECT 1 FROM {table} WHERE {column} = %s LIMIT 1", (uid,))
            if cursor.fetchone():
                return False, "has_history", {"label": label, "scope": scope}
        cursor.execute("DELETE FROM users WHERE id = %s;", (uid,))
        conn.commit()
        if cursor.rowcount > 0:
            return True, "deleted", f"User account {label} removed permanently."
        return False, "not_found", "User not found — nothing was deleted."
    except Exception as err:
        print(f"[delete_user] DB error: {err}")
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return False, "error", str(err)
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    
# --- UPDATE: Edit User Information ---
def update_user_info(user_id, first_name, middle_initial, last_name, username, role, contact_number, email=""):
    """
    Updates a user's details in MySQL without touching password.
    Backend Uniqueness Guard: username (BINARY case-sensitive) and contact_number must be unique across other accounts.
    Returns (True, None) on success or (False, error_message) on duplicate.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # --- Duplicate Guard: Username (case-sensitive) ---
        cursor.execute("SELECT id FROM users WHERE BINARY username = %s AND id != %s", (username, user_id))
        if cursor.fetchone():
            return False, f"Username '{username}' is already taken by another account."

        # --- Duplicate Guard: Contact Number ---
        cursor.execute("SELECT id FROM users WHERE Contact_Number = %s AND id != %s", (contact_number, user_id))
        if cursor.fetchone():
            return False, f"Contact number '{contact_number}' is already registered to another account."

        query = """
        UPDATE users
        SET Firstname = %s, MI = %s, Lastname = %s, fullname = %s, username = %s, Role = %s, Contact_Number = %s, Email = %s
        WHERE id = %s;
        """
        fullname = f"{first_name} {last_name}".strip()
        cursor.execute(query, (first_name, middle_initial, last_name, fullname, username, role, contact_number, email, user_id))
        conn.commit()
        if cursor.rowcount == 0:
            # No rows updated — user not found
            return False, "User not found or no changes made."
        return True, None
    except Exception as err:
        print(f"Error updating user: {err}")
        try:
            conn.rollback()
        except Exception:
            pass
        return False, str(err)
    finally:
        try:
            cursor.close()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass


def verify_user_password(user_id, password):
    """Re-verifies an Admin's own password for destructive confirms (delete).
    Works against hashed rows and (for un-migrated rows) legacy plaintext.
    Returns True/False only — never the row, never the secret."""
    conn = None
    cursor = None
    try:
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            return False
        if not password:
            return False
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT password FROM users WHERE id = %s LIMIT 1", (uid,))
        row = cursor.fetchone()
        return bool(row) and _password_matches(row[0], password)
    except Exception as err:
        print(f"[verify_user_password] DB error: {err}")
        return False
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# SELF-SERVICE PROFILE (Settings page, both roles)
# ---------------------------------------------------------------------------
def ensure_user_profile_columns():
    """Additive, idempotent schema guard for the self-service profile.

    `profile_picture` holds the stored avatar FILE NAME (never a path, never a
    blob) relative to static/uploads/avatars/. Empty string means "no photo —
    render the initials circle". Existing databases get the column via ALTER;
    a fresh build already has it from maintenance/Database_Tables.py. Never
    destructive, never re-runs the ALTER once the column exists.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' "
            "AND COLUMN_NAME='profile_picture'"
        )
        if cursor.fetchone()[0]:
            return True
        cursor.execute(
            "ALTER TABLE users ADD COLUMN profile_picture VARCHAR(255) NOT NULL DEFAULT ''"
        )
        conn.commit()
        print("[ensure_user_profile_columns] added users.profile_picture")
        return True
    except Exception as err:
        print(f"[ensure_user_profile_columns] {err}")
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def ensure_user_email_column():
    """Additive, idempotent schema guard for the sign-up Email field.

    Existing rows keep an empty string; the sign-up form now requires a valid
    email before an account can be created. Never destructive, never re-runs
    the ALTER once the column exists.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' "
            "AND COLUMN_NAME='Email'"
        )
        if cursor.fetchone()[0]:
            return True
        cursor.execute(
            "ALTER TABLE users ADD COLUMN Email VARCHAR(120) NOT NULL DEFAULT ''"
        )
        conn.commit()
        print("[ensure_user_email_column] added users.Email")
        return True
    except Exception as err:
        print(f"[ensure_user_email_column] {err}")
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def ensure_user_reset_columns():
    """Additive, idempotent guard for the self-service reset trail.

    Reset_Reason / Reset_At record WHY an account was reset and WHEN, so the
    Admin who re-approves it can see the reason in the user's profile pop-up.
    Existing rows stay blank/NULL; nothing is backfilled (never invent data).
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' "
            "AND COLUMN_NAME IN ('Reset_Reason', 'Reset_At')"
        )
        existing = {row[0].lower() for row in (cursor.fetchall() or [])}
        added = []
        if "reset_reason" not in existing:
            cursor.execute(
                "ALTER TABLE users ADD COLUMN Reset_Reason "
                "VARCHAR(255) NOT NULL DEFAULT ''"
            )
            added.append("Reset_Reason")
        if "reset_at" not in existing:
            cursor.execute(
                "ALTER TABLE users ADD COLUMN Reset_At DATETIME NULL"
            )
            added.append("Reset_At")
        if added:
            conn.commit()
            print(f"[ensure_user_reset_columns] added users.{', users.'.join(added)}")
        return True
    except Exception as err:
        print(f"[ensure_user_reset_columns] {err}")
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# PASSWORD HASH MIGRATION (runs once at startup, idempotent)
# ---------------------------------------------------------------------------
def ensure_password_column_capacity(min_length=255):
    """Widen users.password so a Werkzeug hash fits.

    The original column was VARCHAR(50); a scrypt hash is ~162 chars and MySQL
    in non-strict mode TRUNCATES silently — which would lock every account out.
    Returns True only when the column is genuinely wide enough, so the caller
    can refuse to migrate plaintext rows into a column that would corrupt them.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT CHARACTER_MAXIMUM_LENGTH FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' "
            "AND COLUMN_NAME='password'"
        )
        row = cursor.fetchone()
        if not row:
            return False
        current = int(row[0] or 0)
        if current >= min_length:
            return True
        cursor.execute(
            f"ALTER TABLE users MODIFY COLUMN password VARCHAR({int(min_length)}) NOT NULL"
        )
        conn.commit()
        print(f"[ensure_password_column_capacity] widened users.password {current} -> {min_length}")
        return True
    except Exception as err:
        print(f"[ensure_password_column_capacity] {err}")
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def migrate_plaintext_passwords():
    """Replace legacy plaintext passwords with Werkzeug hashes, once.

    Idempotent: rows that are already hashed are skipped, so a restart costs one
    SELECT and no writes. Safe to run only after
    ensure_password_column_capacity() returned True — see its docstring.
    Returns the number of rows upgraded (0 on failure).
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, password FROM users;")
        legacy = [(row[0], row[1]) for row in cursor.fetchall() if not _is_password_hash(row[1])]
        for user_id, plain in legacy:
            cursor.execute(
                "UPDATE users SET password = %s WHERE id = %s;",
                (_hash_password(plain or ""), user_id),
            )
        if legacy:
            conn.commit()
            print(f"[migrate_plaintext_passwords] hashed {len(legacy)} legacy row(s)")
        return len(legacy)
    except Exception as err:
        print(f"[migrate_plaintext_passwords] {err}")
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return 0
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_user_profile(user_id):
    """One user's self-service profile row (never includes the password).

    Returns a dict on success, None when the id does not exist. Callers must
    treat a missing row as "not logged in any more" rather than crashing.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, username, Firstname AS first_name, MI AS middle_initial,
                   Lastname AS last_name, fullname, Role AS role,
                   Contact_Number AS contact_number,
                   COALESCE(profile_picture, '') AS profile_picture,
                   Approved_By AS is_approved, created_at
            FROM users
            WHERE id = %s
            """,
            (user_id,),
        )
        return cursor.fetchone()
    except Exception as err:
        print(f"[get_user_profile] DB error: {err}")
        return None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_admin_user_profile(user_id):
    """Admin-side profile read for the Users page pop-up (never the password).

    Carries the email and the stored reset trail (reason + time), which the
    self-service reader deliberately does not expose.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id AS user_id, username, Firstname AS first_name,
                   MI AS middle_initial, Lastname AS last_name,
                   COALESCE(fullname, '') AS fullname, Role AS role,
                   Contact_Number AS contact_number,
                   COALESCE(Email, '') AS email,
                   COALESCE(profile_picture, '') AS profile_picture,
                   Approved_By AS is_approved, created_at,
                   COALESCE(Reset_Reason, '') AS reset_reason,
                   Reset_At AS reset_at
            FROM users
            WHERE id = %s
            """,
            (user_id,),
        )
        return cursor.fetchone()
    except Exception as err:
        print(f"[get_admin_user_profile] DB error: {err}")
        return None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def update_own_profile(user_id, first_name, middle_initial, last_name, username, contact_number):
    """Self-service edit: name parts + username + contact.

    ROLE IS DELIBERATELY ABSENT FROM THE UPDATE. The profile route never reads
    `role` from the request, and this statement has no column for it, so a
    crafted POST cannot escalate an account — the freeze is structural, not a
    UI hint. Same BINARY case-sensitive username guard and unique contact
    guard as update_user_info(); `fullname` is kept in sync so the denormalised
    column can never drift from the name parts.

    Returns (True, None) on success or (False, message) on a guard failure.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT id FROM users WHERE BINARY username = %s AND id != %s",
            (username, user_id),
        )
        if cursor.fetchone():
            return False, f"Username '{username}' is already taken by another account."

        cursor.execute(
            "SELECT id FROM users WHERE Contact_Number = %s AND id != %s",
            (contact_number, user_id),
        )
        if cursor.fetchone():
            return False, f"Contact number '{contact_number}' is already registered to another account."

        fullname = f"{first_name} {last_name}".strip()
        cursor.execute(
            """
            UPDATE users
            SET Firstname = %s, MI = %s, Lastname = %s, fullname = %s,
                username = %s, Contact_Number = %s
            WHERE id = %s
            """,
            (first_name, middle_initial, last_name, fullname, username, contact_number, user_id),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return False, "No changes were saved — your account may no longer exist."
        return True, None
    except Exception as err:
        print(f"[update_own_profile] DB error: {err}")
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return False, "Could not save your profile. Please try again."
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def set_profile_picture(user_id, filename):
    """Point the account at a stored avatar file ('' clears it).

    Returns the PREVIOUS file name so the caller can delete the orphan, or
    None when the row could not be updated. Storing the name only keeps the
    row small and lets the template build the URL itself.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COALESCE(profile_picture, '') FROM users WHERE id = %s", (user_id,)
        )
        row = cursor.fetchone()
        if not row:
            return None
        previous = row[0] or ""
        cursor.execute(
            "UPDATE users SET profile_picture = %s WHERE id = %s", (filename, user_id)
        )
        conn.commit()
        return previous
    except Exception as err:
        print(f"[set_profile_picture] DB error: {err}")
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
