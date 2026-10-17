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

        /* Signup password strength meter + 6-char floor guard.
           Levels: <6 Too short (red, blocks submit) · 6-7 letters-only Fair
           (amber) · 8+ or mixed classes Good (sky) · 10+ with 3+ classes
           Strong (green). Server re-checks length regardless. */
        var PW_LEVELS = [
            { label: 'Too short (min 6)', color: '#ef5350', width: '25%' },
            { label: 'Fair', color: '#ff9800', width: '50%' },
            { label: 'Good', color: '#53c5f1', width: '75%' },
            { label: 'Strong', color: '#4caf50', width: '100%' }
        ];
        function pwScore(pw) {
            if (!pw) return -1;
            var classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/]
                .filter(function (rx) { return rx.test(pw); }).length;
            if (pw.length < 6) return 0;
            if (pw.length >= 10 && classes >= 3) return 3;
            if (pw.length >= 8 || classes >= 2) return 2;
            return 1;
        }
        function paintPwMeter(level) {
            var wrap = document.getElementById('pw-strength');
            var fill = document.getElementById('pw-meter-fill');
            var text = document.getElementById('pw-strength-label');
            if (!wrap || !fill || !text) return;
            if (level < 0) { wrap.classList.add('hidden'); return; }
            wrap.classList.remove('hidden');
            fill.style.width = PW_LEVELS[level].width;
            fill.style.background = PW_LEVELS[level].color;
            text.textContent = PW_LEVELS[level].label;
            text.style.color = PW_LEVELS[level].color;
        }
        document.addEventListener('DOMContentLoaded', function(){
            var form = document.querySelector('form[action="/register"]');
            if (!form) return;
            var pw = form.querySelector('input[name="password"]');
            if (!pw) return;
            pw.addEventListener('input', function(){ paintPwMeter(pwScore(pw.value)); });
            form.addEventListener('submit', function(ev){
                if (pw.value.length < 6) {
                    ev.preventDefault();
                    paintPwMeter(0);
                    pw.focus();
                    return false;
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
