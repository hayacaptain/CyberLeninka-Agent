(() => {
    let saved;
    try { saved = localStorage.getItem('cyberleninka-theme'); } catch {}
    const preferred = window.matchMedia('(prefers-color-scheme: dark)');
    const setTheme = (theme) => {
        document.documentElement.dataset.theme = theme;
        const button = document.getElementById('theme-switch');
        if (button) {
            button.textContent = theme === 'dark' ? 'Светлая тема' : 'Тёмная тема';
            button.setAttribute('aria-label', 'Включить ' + (theme === 'dark' ? 'светлую' : 'тёмную') + ' тему');
        }
    };
    setTheme(saved === 'light' || saved === 'dark' ? saved : preferred.matches ? 'dark' : 'light');
    try {
        if (location.pathname === '/' && !sessionStorage.getItem('intro27') &&
            !matchMedia('(prefers-reduced-motion: reduce)').matches) {
            document.documentElement.classList.add('starting');
            setTimeout(() => document.documentElement.classList.remove('starting'), 6000);
        }
    } catch {}
    document.addEventListener('DOMContentLoaded', () => {
        setTheme(document.documentElement.dataset.theme);
        document.getElementById('theme-switch').addEventListener('click', () => {
            const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
            saved = theme;
            setTheme(theme);
            try { localStorage.setItem('cyberleninka-theme', theme); } catch {}
        });
    });
    preferred.addEventListener('change', (event) => {
        if (!saved) setTheme(event.matches ? 'dark' : 'light');
    });
})();

document.addEventListener('DOMContentLoaded', () => {
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    const frames = new WeakMap();
    function animateHint(field, label) {
        cancelAnimationFrame(frames.get(field));
        if (motion.matches || field.value) {
            field.placeholder = label;
            return;
        }
        const start = performance.now();
        function frame(now) {
            const count = field.value ? label.length : 1 + Math.floor(Math.max(0, now - start) / 42);
            field.placeholder = label.slice(0, count);
            if (count < label.length) frames.set(field, requestAnimationFrame(frame));
        }
        frame(start);
    }
    for (const field of document.querySelectorAll('[placeholder="Введите ваш запрос"], #topic')) {
        animateHint(field, field.placeholder);
    }
    const form = document.getElementById('filters');
    if (!form) return;
    const toggle = document.getElementById('toggle-filter');
    const query = form.elements.q;
    function updateHint() {
        const mode = form.elements.field.value;
        query.setAttribute('list', mode);
        animateHint(query, mode === 'authors' ? 'Введите автора' : 'Введите тему');
    }
    if (!form.hidden) updateHint();
    toggle.addEventListener('click', () => {
        form.hidden = !form.hidden;
        toggle.setAttribute('aria-expanded', String(!form.hidden));
        if (!form.hidden) {
            updateHint();
            query.focus();
        }
    });
    for (const radio of form.elements.field) {
        radio.addEventListener('change', () => {
            query.value = '';
            updateHint();
            query.focus();
        });
    }
});

document.addEventListener('DOMContentLoaded', () => {
    const form = document.querySelector('form[action="/ask"]');
    if (!form || !window.TextDecoderStream) return;
    const box = document.createElement('section');
    box.hidden = true;
    form.after(box);
    form.addEventListener('submit', async event => {
        event.preventDefault();
        const button = form.querySelector('button');
        if (button.disabled) return;
        button.disabled = true;
        box.hidden = false;
        const status = document.createElement('p');
        status.setAttribute('role','status');
        status.textContent = 'Проверяю вопрос…';
        box.replaceChildren(status);
        try {
            const response = await fetch('/ask', {method:'POST', headers:{Accept:'application/x-ndjson'},
                body:new URLSearchParams(new FormData(form))});
            if (!response.ok) throw Error();
            let pending = '';
            const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
            while (true) {
                const {value,done} = await reader.read();
                if (done) throw Error();
                const lines = (pending+value).split('\n');
                pending = lines.pop();
                for (const line of lines) {
                    const [type,data] = JSON.parse(line);
                    if (type === 'stage') status.textContent = data;
                    if (type === 'links') box.insertAdjacentHTML('beforeend', data);
                    if (type === 'block') {
                        const p = document.createElement('p');
                        p.textContent = data;
                        box.append(p);
                    }
                    if (type === 'error') { status.textContent = data; return; }
                    if (type === 'html') {
                        // Only the server-rendered, HTML-escaped final template.
                        box.innerHTML = data;
                        return;
                    }
                }
            }
        } catch { status.textContent = 'Ответ прерван. Обнови страницу и повтори вопрос.'; }
        finally { button.disabled = false; }
    });
});
