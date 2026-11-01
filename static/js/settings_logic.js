/* settings_logic.js — System and Profile Settings behaviours.
   1. Hide-until-dirty save bars. EACH card owns its own <form> and its own
      bar, so the binder works per (form, bar, cancel) triple instead of the
      single hard-coded #settings-form it used to know about. A field is dirty
      when its value differs from the server-rendered defaultValue; Cancel
      discards in place (form.reset) and re-hides the bar. Native submit is
      preserved everywhere — never fetch-POST a flash + redirect form.
   2. Global cascade: typing in Global Default mirrors the value live into the
      three category boxes, so what you see is what the system will enforce
      (category values always win over Global at read time, so the mirror
      makes Global visibly authoritative). Editing a single category box
      afterwards diverges only that category.
   3. Photo picker: the hidden <input type="file"> is mirrored by its <label>,
      so the native picker still opens. A chosen file submits its own form
      immediately — the photo endpoint is separate from the text endpoint, so
      a text save can never re-upload a file the user did not touch.
   4. Change Password is a WARNING, not a form: the modal explains that the
      session ends and the user lands on Forgot Password. The actual action is
      a native POST from a hidden form, so no JS is load-bearing for it.
*/
(function () {
    var GLOBAL_ID = 'set-default_reorder_level';
    var CATEGORY_IDS = [
        'set-cat_reorder_consumables',
        'set-cat_reorder_tools',
        'set-cat_reorder_equipment'
    ];

    /* One card = one form + one save bar + one cancel control. */
    function bindDirtyForm(formId, barId, cancelId) {
        var form = document.getElementById(formId);
        var bar = document.getElementById(barId);
        if (!form || !bar) return null;
        var cancel = cancelId ? document.getElementById(cancelId) : null;
        var fields = Array.prototype.slice.call(form.querySelectorAll('input.effect-21'));

        function isDirty() {
            return fields.some(function (el) { return el.value !== el.defaultValue; });
        }
        function refresh() {
            bar.classList.toggle('show', isDirty());
        }

        fields.forEach(function (el) {
            el.addEventListener('input', refresh);
            el.addEventListener('change', refresh);
        });
        if (cancel) {
            cancel.addEventListener('click', function () {
                // Cancel discards in place. It never navigates: a settings page
                // that silently leaves when you click Cancel is a surprise.
                if (!isDirty()) return;
                form.reset();
                refresh();
            });
        }
        form.addEventListener('reset', function () {
            setTimeout(refresh, 0);
        });
        refresh();
        return { form: form, refresh: refresh, isDirty: isDirty };
    }

    function init() {
        /* ---- Card 1: User Profile ---- */
        bindDirtyForm('profile-form', 'profile-save-bar', 'profile-cancel');

        /* ---- Card 2: System Settings ---- */
        var settings = bindDirtyForm('settings-form', 'settings-save-bar', 'settings-cancel');
        var globalInput = document.getElementById(GLOBAL_ID);
        var categoryInputs = CATEGORY_IDS.map(function (id) {
            return document.getElementById(id);
        }).filter(function (el) { return !!el; });

        // Programmatic .value sets below never fire 'input', so no mirror loop.
        if (settings && globalInput && categoryInputs.length) {
            globalInput.addEventListener('input', function () {
                categoryInputs.forEach(function (el) { el.value = globalInput.value; });
                settings.refresh();
            });
        }

        /* ---- Photo picker: choose → preview → native submit ---- */
        var photoForm = document.getElementById('profile-photo-form');
        var photoInput = document.getElementById('profile-photo-input');
        if (photoForm && photoInput) {
            photoInput.addEventListener('change', function () {
                var file = photoInput.files && photoInput.files[0];
                if (!file) return;
                // Instant local preview so the choice is visible before the
                // round trip. Never a fetch POST — that would eat the flash.
                if (window.FileReader && /^image\//.test(file.type)) {
                    var reader = new FileReader();
                    reader.onload = function (ev) {
                        var box = document.querySelector('.profile-avatar');
                        if (!box) return;
                        box.innerHTML = '';
                        var img = document.createElement('img');
                        img.src = ev.target.result;
                        img.alt = 'Selected photo';
                        box.appendChild(img);
                    };
                    reader.readAsDataURL(file);
                }
                photoForm.submit();
            });
        }
    }

    /* ---- Change Password warning modal ---- */
    window.openChangePasswordModal = function () {
        var modal = document.getElementById('change-password-modal');
        if (modal) modal.classList.remove('hidden');
    };
    window.closeChangePasswordModal = function () {
        var modal = document.getElementById('change-password-modal');
        if (modal) modal.classList.add('hidden');
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
