/* auth.js — login/signup toggle + auth page transitions. Loaded after ui_helpers.js. */

        function toggleForm() {
            const card = document.getElementById('main-card');
            const signin = document.getElementById('signin-form');
            const signup = document.getElementById('signup-form');
            const title = document.getElementById('banner-title');
            const text = document.getElementById('banner-text');
            const btn = document.getElementById('toggle-btn');

            if (signin.classList.contains('hidden')) {
                signup.classList.add('fade-out-right');

                setTimeout(() => {
                    signup.classList.add('hidden');
                    signup.classList.remove('fade-out-right');

                    card.classList.remove('signup-mode');
                    signin.classList.add('fade-out');
                    signin.classList.remove('hidden');

                    title.innerText = 'Hello, Friend';
                    text.innerText = 'Enter your Personal Informations To Create A User';
                    btn.innerText = 'Sign Up';

                    setTimeout(() => {
                        signin.classList.remove('fade-out');
                    }, 50);
                }, 200);

            } else {
                signin.classList.add('fade-out');

                setTimeout(() => {
                    signin.classList.add('hidden');
                    signin.classList.remove('fade-out');

                    card.classList.add('signup-mode');
                    signup.classList.add('fade-out-right');
                    signup.classList.remove('hidden');

                    title.innerText = 'Hello, Friend';
                    text.innerText = 'Already has a user? please Log in using your created user.';
                    btn.innerText = 'Log In';

                    setTimeout(() => {
                        signup.classList.remove('fade-out-right');
                    }, 50);
                }, 200);
            }
        }
    
        // fx21 label sync (covers typed text AND late browser autofill,
        // which fires no input event — re-check after paint).
        function syncAuthFx21(){
            document.querySelectorAll('.form-container .effect-21').forEach(inp=>{
                inp.classList.toggle('has-content',(inp.value||'').trim()!=='');
            });
        }
        document.addEventListener('DOMContentLoaded', function(){
            syncAuthFx21();
            setTimeout(syncAuthFx21, 400);
            setTimeout(syncAuthFx21, 1200);
        });

        /* Live password checklist (sign-up and password reset).
           Each rule inside the form's [data-pw-rules] list gains .is-met the
           moment its criterion passes; submit is refused until ALL five are
           met. The server enforces the same policy (_password_problem). */
        var PW_RULES = [
            { key: 'len', test: function (pw) { return pw.length >= 12; } },
            { key: 'upper', test: function (pw) { return /[A-Z]/.test(pw); } },
            { key: 'lower', test: function (pw) { return /[a-z]/.test(pw); } },
            { key: 'number', test: function (pw) { return /\d/.test(pw); } },
            { key: 'special', test: function (pw) { return /[^A-Za-z0-9]/.test(pw); } }
        ];
        /* The five-level strength scale: how many criteria are met.
           0 paints nothing (label "—"), 5 is the only level that saves. */
        var PW_LEVELS = ['—', 'Poor', 'Not good enough', 'Fair', 'Good', 'Strong'];
        function paintPwMeter(form, metCount) {
            var box = form.querySelector('[data-pw-meter]');
            if (!box) return;
            box.setAttribute('data-level', String(metCount));
            var label = box.querySelector('[data-pw-strength]');
            if (label) label.textContent = PW_LEVELS[metCount] || PW_LEVELS[0];
        }
        function paintPwRules(form) {
            var pw = form.querySelector('input[name="password"], input[name="new_password"]');
            if (!pw) return true;
            var metCount = 0;
            PW_RULES.forEach(function (rule) {
                var met = rule.test(pw.value);
                if (met) metCount++;
                var row = form.querySelector('.pw-rule[data-rule="' + rule.key + '"]');
                if (row) row.classList.toggle('is-met', met);
            });
            paintPwMeter(form, pw.value ? metCount : 0);
            return metCount === PW_RULES.length;
        }
        document.addEventListener('DOMContentLoaded', function () {
            var lists = document.querySelectorAll('form [data-pw-rules]');
            Array.prototype.forEach.call(lists, function (list) {
                var form = list.closest('form');
                if (!form || form.getAttribute('data-pw-bound') === '1') return;
                form.setAttribute('data-pw-bound', '1');
                var pw = form.querySelector('input[name="password"], input[name="new_password"]');
                if (!pw) return;
                pw.addEventListener('input', function () { paintPwRules(form); });
                paintPwRules(form);
                form.addEventListener('submit', function (ev) {
                    if (!paintPwRules(form)) {
                        ev.preventDefault();
                        pw.focus();
                        return false;
                    }
                });
            });
        });

        /* Password-reset warning: the form still posts natively, but only
           after the person confirms they understand the account will be
           deactivated for Admin review. */
        document.addEventListener('DOMContentLoaded', function () {
            var modal = document.getElementById('reset-warning-modal');
            var form = document.getElementById('reset-form');
            if (!modal || !form) return;
            var okBtn = document.getElementById('reset-warning-ok');
            var cancelBtn = document.getElementById('reset-warning-cancel');
            var confirmed = false;
            function closeModal() { modal.classList.add('hidden'); }
            form.addEventListener('submit', function (ev) {
                if (confirmed) return;
                if (!paintPwRules(form)) return;
                ev.preventDefault();
                modal.classList.remove('hidden');
            });
            okBtn.addEventListener('click', function () {
                confirmed = true;
                closeModal();
                if (form.requestSubmit) { form.requestSubmit(); } else { form.submit(); }
            });
            cancelBtn.addEventListener('click', closeModal);
            document.addEventListener('keydown', function (ev) {
                if (ev.key === 'Escape' && !modal.classList.contains('hidden')) {
                    closeModal();
                }
            });
        });

        // Smooth transition for Forgot Password link

        document.addEventListener('DOMContentLoaded', function() {
            const forgotLink = document.querySelector('.forgot-pass');
            if (forgotLink) {
                forgotLink.addEventListener('click', function(e) {
                    e.preventDefault();
                    const href = this.getAttribute('href');
                    const card = document.getElementById('main-card');
                    card.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
                    card.style.opacity = '0';
                    card.style.transform = 'scale(0.97)';
                    document.body.style.transition = 'opacity 0.3s ease';
                    document.body.style.opacity = '0';
                    setTimeout(() => { window.location.href = href; }, 300);
                });
            }
        });
    
        // Smooth exit transition (guarded: login page has no back button)
        (function(){
            const backBtn = document.getElementById('back-to-login');
            if(!backBtn) return;

        document.getElementById('back-to-login').addEventListener('click', function(e) {
            e.preventDefault();
            const href = this.getAttribute('href');
            const card = document.getElementById('reset-card');
            card.classList.add('fade-out');
            document.body.style.transition = 'opacity 0.3s ease';
            document.body.style.opacity = '0';
            setTimeout(() => { window.location.href = href; }, 300);
        });
    
        })();
