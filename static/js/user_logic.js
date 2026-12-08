/* user_logic.js — user edit modal + page transitions. Loaded after ui_helpers.js. */

        // Modal Handlers
        function openEditModal(button) {
            const id = button.dataset.userId;
            const firstName = button.dataset.firstName || '';
            const mi = button.dataset.middleInitial || '';
            const lastName = button.dataset.lastName || '';
            const username = button.dataset.username || '';
            const role = button.dataset.role || 'Staff';
            const contact = button.dataset.contact || '';
            const email = button.dataset.email || '';

            const _modal = document.getElementById('edit-modal');
            const _qSearch = _modal ? (_modal.dataset.search || '') : '';
            const _qDate = _modal ? (_modal.dataset.dateFilter || '') : '';
            document.getElementById('edit-form').action = "/admin/users/update/" + id + "?search=" + encodeURIComponent(_qSearch) + "&date_filter=" + encodeURIComponent(_qDate);

            document.getElementById('edit-user-id').value = "USR-" + String(id).padStart(3, '0');
            document.getElementById('edit-first-name').value = firstName;
            document.getElementById('edit-mi').value = mi;
            document.getElementById('edit-last-name').value = lastName;
            document.getElementById('edit-username').value = username;
            document.getElementById('edit-role').value = role;
            document.getElementById('edit-contact').value = contact;
            document.getElementById('edit-email').value = email;
            // fx21: float the label of every pre-filled field.
            document.querySelectorAll('#edit-form .effect-21').forEach(inp=>{
                inp.classList.toggle('has-content',(inp.value||'').trim()!=='');
            });

            document.getElementById('edit-modal').classList.remove('hidden');
        }

        function closeEditModal() {
            document.getElementById('edit-modal').classList.add('hidden');
        }

        /* Delete-user confirmation modal: populated from the row button. */
        function openDeleteUserModal(btn) {
            const id = btn.dataset.userId;
            const name = btn.dataset.username || '';
            document.getElementById('delete-user-id-text').innerText =
                'USR-' + String(id).padStart(3, '0');
            document.getElementById('delete-user-name-text').innerText = name;
            document.getElementById('delete-user-form').action =
                '/admin/users/delete/' + id + window.location.search;
            document.getElementById('delete-user-modal').classList.remove('hidden');
        }
        function closeDeleteUserModal() {
            document.getElementById('delete-user-modal').classList.add('hidden');
        }
        /* Delete-user password gate (step 2): native POST carries the password. */
        function confirmDeleteUser() {
            document.getElementById('delete-user-password-name-text').innerText =
                document.getElementById('delete-user-name-text').innerText || 'this account';
            document.getElementById('delete-user-password').value = '';
            document.getElementById('delete-user-modal').classList.add('hidden');
            document.getElementById('delete-user-password-modal').classList.remove('hidden');
            setTimeout(function () { document.getElementById('delete-user-password').focus(); }, 60);
        }
        function backToDeleteUserModal() {
            document.getElementById('delete-user-password-modal').classList.add('hidden');
            document.getElementById('delete-user-modal').classList.remove('hidden');
        }

        /* User status change (approve / activate / reject / deactivate).
           Step 1 is always the confirmation dialog; the row button supplies the
           URL and the sentence. Approve/Activate then ask for the admin password
           in step 2 — reject/deactivate post straight from step 1. */
        var pendingUserStatus = null;

        function openUserStatusModal(btn) {
            /* The current query string carries the filter the Admin acted from,
               so the action returns to that queue (same pattern as delete). */
            pendingUserStatus = {
                url: (btn.getAttribute('data-url') || '') + window.location.search,
                action: btn.getAttribute('data-action') || 'Approve',
                needsPassword: btn.getAttribute('data-needs-password') === '1'
            };
            document.getElementById('user-status-title').textContent =
                pendingUserStatus.action + ' this user?';
            document.getElementById('user-status-message').textContent =
                btn.getAttribute('data-message') || '';
            document.getElementById('user-status-id-text').textContent =
                btn.getAttribute('data-user-id') || 'USR-000';
            document.getElementById('user-status-name-text').textContent =
                btn.getAttribute('data-username') || '—';
            document.getElementById('user-status-confirm').textContent =
                'Yes, ' + pendingUserStatus.action;
            document.getElementById('user-status-form').action = pendingUserStatus.url;
            document.getElementById('user-status-modal').classList.remove('hidden');
        }

        function closeUserStatusModal() {
            document.getElementById('user-status-modal').classList.add('hidden');
            pendingUserStatus = null;
        }

        /* Returning true lets the native POST run (reject / deactivate);
           returning false holds the page while the password dialog opens. */
        function handleUserStatusSubmit(event) {
            if (!pendingUserStatus) { event.preventDefault(); return false; }
            if (!pendingUserStatus.needsPassword) { return true; }

            event.preventDefault();
            document.getElementById('user-status-password-action-text').textContent =
                pendingUserStatus.action.toLowerCase();
            document.getElementById('user-status-password-name-text').textContent =
                document.getElementById('user-status-name-text').textContent || 'this account';
            document.getElementById('user-status-password').value = '';
            document.getElementById('user-status-password-form').action = pendingUserStatus.url;
            document.getElementById('user-status-modal').classList.add('hidden');
            document.getElementById('user-status-password-modal').classList.remove('hidden');
            setTimeout(function () { document.getElementById('user-status-password').focus(); }, 60);
            return false;
        }

        function backToUserStatusModal() {
            document.getElementById('user-status-password-modal').classList.add('hidden');
            document.getElementById('user-status-modal').classList.remove('hidden');
        }
    
        document.addEventListener('DOMContentLoaded', function() {
            const isFromLogin = document.referrer.includes('/login');
            const skeleton = document.getElementById('skeleton-overlay');
            // Only show skeleton when coming from /login, otherwise bypass and do cascade
            if (!isFromLogin) {
                document.getElementById('skeleton-overlay')?.remove();
                const main = document.getElementById('main-dashboard-content');
                if (main) { main.style.opacity = '1'; main.classList.add('loaded'); }
                const fallbackMain = document.querySelector('.main-wrapper') || document.body;
                if (fallbackMain && !main) {
                    fallbackMain.style.opacity = '1';
                }
            }
            // Progressive cascade unveil - top to bottom, sidebar stays static
            const header = document.querySelector('.top-header');
            const cards = document.querySelector('.cards-grid');
            const tables = document.querySelectorAll('.action-bar-card, .table-card, .chart-card, .dashboard-container, .control-card, .content-card, .workspace-grid');
            if (!isFromLogin || !skeleton) {
                if (header) { header.classList.add('cascade-unveil'); header.style.animationDelay = '0s'; }
                if (cards) { cards.classList.add('cascade-unveil'); cards.style.animationDelay = '0.25s'; }
                tables.forEach(el => { 
                    if (el.classList.contains('dashboard-container') && el.querySelector('.cards-grid')) return;
                    el.classList.add('cascade-unveil'); el.style.animationDelay = '0.5s'; 
                });
                const lockTarget = document.getElementById('main-dashboard-content') || document.querySelector('.main-wrapper') || document.querySelector('.dashboard-container') || document.body;
                if (lockTarget) {
                    lockTarget.classList.add('cascade-lock');
                    lockTarget.style.pointerEvents = 'none';
                    lockTarget.style.userSelect = 'none';
                    const lastEl = tables.length ? tables[tables.length - 1] : (cards || header);
                    if (lastEl) {
                        lastEl.addEventListener('animationend', () => {
                            lockTarget.classList.remove('cascade-lock');
                            lockTarget.style.pointerEvents = 'auto';
                            lockTarget.style.userSelect = 'auto';
                        }, { once: true });
                    }
                    setTimeout(() => {
                        lockTarget.classList.remove('cascade-lock');
                        lockTarget.style.pointerEvents = 'auto';
                        lockTarget.style.userSelect = 'auto';
                    }, 1800);
                }
            }

            // Navigation-Only Unveil Trigger: suppress cascade for search/filter/refresh
            const isNavigation = document.referrer && !document.referrer.includes('/admin/users');
            const hasSearchOrFilter = window.location.search.length > 0;
            if (!isNavigation || hasSearchOrFilter) {
                document.querySelectorAll('.top-header, .cards-grid, .action-bar-card, .table-card, .dashboard-container, .control-card')
                    .forEach(el => {
                        el.classList.remove('cascade-unveil');
                        el.style.opacity = '1';
                        el.style.transform = 'none';
                        el.style.clipPath = 'none';
                        el.style.animation = 'none';
                    });
                const lockTarget2 = document.getElementById('main-dashboard-content') || document.querySelector('.main-wrapper') || document.querySelector('.dashboard-container') || document.body;
                if (lockTarget2) {
                    lockTarget2.classList.remove('cascade-lock');
                    lockTarget2.style.pointerEvents = 'auto';
                    lockTarget2.style.userSelect = 'auto';
                }
            }
        });

        /* ---------------------------------------------------------------
           USER PROFILE POP-UP (the clickable USR-### cell).
           Server text is written with textContent only — nothing returned by
           the route is ever parsed as markup. ES5 only.
           --------------------------------------------------------------- */
        var upState = { profileUrl: '', history: [], profile: null, loaded: false };

        function openUserProfile(btn) {
            var modal = document.getElementById('user-profile-modal');
            if (!modal) { return; }
            upState.profileUrl = btn.getAttribute('data-profile-url') || '';
            upState.history = [];
            upState.profile = null;
            upState.loaded = false;

            document.getElementById('up-history').textContent = '';

            document.getElementById('up-loading').textContent = 'Loading the account…';
            document.getElementById('up-loading').classList.remove('hidden');
            document.getElementById('up-body').classList.add('hidden');
            modal.classList.remove('hidden');

            fetch(upState.profileUrl, { headers: { 'Accept': 'application/json' } })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (!data || !data.ok) {
                        throw new Error((data && data.error) || 'The profile could not be loaded.');
                    }
                    renderUserProfile(data);
                })
                .catch(function (err) {
                    document.getElementById('up-loading').textContent =
                        err && err.message ? err.message : 'The profile could not be loaded.';
                });
        }

        function renderUserProfile(data) {
            var p = data.profile || {};
            upState.profile = p;
            upState.history = data.history || [];
            upState.loaded = true;

            /* Avatar: an uploaded photo fills the circle, else the initials. */
            var img = document.getElementById('up-avatar-img');
            var initials = document.getElementById('up-avatar-initials');
            if (p.avatar_url) {
                img.src = p.avatar_url;
                img.classList.remove('hidden');
                initials.classList.add('hidden');
            } else {
                img.removeAttribute('src');
                img.classList.add('hidden');
                initials.classList.remove('hidden');
                initials.textContent = p.initials || '—';
            }

            document.getElementById('up-name').textContent = p.full_name || '—';
            document.getElementById('up-code').textContent = p.code || '';
            document.getElementById('up-role').textContent = p.role || '—';

            var st = document.getElementById('up-status');
            st.textContent = p.status || 'Pending';
            var toneMap = { approved: 'badge-approved', pending: 'badge-pending',
                            rejected: 'badge-rejected', deactivated: 'badge-deactivated' };
            st.className = 'badge ' + (toneMap[p.status_tone] || 'badge-pending');

            document.getElementById('up-username').textContent = p.username || '—';
            document.getElementById('up-contact').textContent = p.contact || '—';
            document.getElementById('up-email').textContent = p.email || '—';
            document.getElementById('up-created').textContent = p.created || '—';

            var resetBox = document.getElementById('up-reset-box');
            if (p.reset_at) {
                document.getElementById('up-reset-reason').textContent = p.reset_reason || '(no reason typed)';
                document.getElementById('up-reset-when').textContent = 'Requested ' + p.reset_at;
                resetBox.classList.remove('hidden');
            } else {
                resetBox.classList.add('hidden');
            }

            var list = document.getElementById('up-history');
            list.textContent = '';
            if (!upState.history.length) {
                var empty = document.createElement('div');
                empty.className = 'up-history-empty';
                empty.textContent = 'No recorded activity for this account yet.';
                list.appendChild(empty);
            } else {
                for (var i = 0; i < upState.history.length; i++) {
                    list.appendChild(buildHistoryRow(upState.history[i], i));
                }
            }
            var total = data.history_total || upState.history.length;
            document.getElementById('up-history-count').textContent =
                total + (total === 1 ? ' record' : ' records');

            document.getElementById('up-loading').classList.add('hidden');
            document.getElementById('up-body').classList.remove('hidden');
        }

        function buildHistoryRow(item, index) {
            var row = document.createElement('button');
            row.type = 'button';
            row.className = 'history-row';
            row.setAttribute('data-index', String(index));
            row.onclick = function () { openHistoryDetail(index); };

            var what = document.createElement('span');
            what.className = 'history-what';
            what.textContent = item.what || 'Activity';
            row.appendChild(what);

            var when = document.createElement('span');
            when.className = 'history-when';
            when.textContent = item.when || '';
            row.appendChild(when);

            var sub = document.createElement('span');
            sub.className = 'history-sub';
            var chip = document.createElement('span');
            chip.className = 'badge ' + (item.tone === 'approved' ? 'badge-approved'
                : item.tone === 'rejected' ? 'badge-rejected'
                : item.tone === 'deactivated' ? 'badge-deactivated'
                : 'badge-pending');
            chip.textContent = item.result || '—';
            sub.appendChild(chip);
            if (item.record) {
                var rec = document.createElement('span');
                rec.textContent = item.record;
                sub.appendChild(rec);
            }
            row.appendChild(sub);
            return row;
        }

        function openHistoryDetail(index) {
            var item = upState.history[index];
            if (!item) { return; }
            document.getElementById('hd-what').textContent = item.what || 'Activity';
            document.getElementById('hd-when').textContent = item.when || '—';
            document.getElementById('hd-record').textContent = item.record || '—';
            document.getElementById('hd-result').textContent = item.result || '—';
            document.getElementById('hd-detail').textContent = item.detail || '—';

            var resetBox = document.getElementById('hd-reset-box');
            if (item.is_reset) {
                document.getElementById('hd-reset-reason').textContent =
                    item.detail || '(no reason typed)';
                resetBox.classList.remove('hidden');
            } else {
                resetBox.classList.add('hidden');
            }

            document.getElementById('hd-tech').open = false;
            document.getElementById('hd-tech-action').textContent = item.raw_action || '—';
            document.getElementById('hd-tech-method').textContent = item.method || '—';
            document.getElementById('hd-tech-path').textContent = item.path || '—';
            document.getElementById('hd-tech-ip').textContent = item.ip || '—';
            document.getElementById('hd-tech-status').textContent = item.status ? String(item.status) : '—';

            document.getElementById('history-detail-modal').classList.remove('hidden');
        }

        function closeHistoryDetail() {
            document.getElementById('history-detail-modal').classList.add('hidden');
        }

        function closeUserProfile() {
            document.getElementById('user-profile-modal').classList.add('hidden');
            document.getElementById('history-detail-modal').classList.add('hidden');
        }

        /* Escape closes the top-most profile layer; a backdrop click closes it too. */
        document.addEventListener('keydown', function (e) {
            if (e.key !== 'Escape') { return; }
            var detail = document.getElementById('history-detail-modal');
            if (detail && !detail.classList.contains('hidden')) {
                closeHistoryDetail();
                return;
            }
            var modal = document.getElementById('user-profile-modal');
            if (modal && !modal.classList.contains('hidden')) { closeUserProfile(); }
        });

        document.addEventListener('click', function (e) {
            var detail = document.getElementById('history-detail-modal');
            if (detail && e.target === detail) { closeHistoryDetail(); return; }
            var modal = document.getElementById('user-profile-modal');
            if (modal && e.target === modal) { closeUserProfile(); }
        });
    