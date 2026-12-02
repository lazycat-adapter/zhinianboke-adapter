// Submit through React only after the native login settings have loaded.
if (!ctx.safe_uid || !window.isSecureContext || window !== window.top || location.host !== ctx.request.host) return;
const key = 'zhinianboke.login.v1';
const ownerKey = 'zhinianboke.lazycat-session-owner';
if (localStorage.getItem(ownerKey) !== ctx.safe_uid) {
  localStorage.setItem(ownerKey, ctx.safe_uid);
  const sessionKeys = ['auth_token', 'refresh_token', 'user_info', 'auth-storage'];
  if (sessionKeys.some(name => localStorage.getItem(name))) {
    sessionKeys.forEach(name => localStorage.removeItem(name));
    location.reload();
    return;
  }
}
if (window.__zhinianbokeLoginInstalled) return;
window.__zhinianbokeLoginInstalled = true;
window.addEventListener('storage', event => {
  if (event.key === ownerKey && event.newValue !== ctx.safe_uid) location.reload();
});

let active;
function loginFields() {
  if (location.pathname !== '/login' || localStorage.getItem(ownerKey) !== ctx.safe_uid) return;
  const form = document.querySelector('#root form');
  const password = form?.querySelector('input[placeholder="请输入密码"]');
  if (!password || !form.querySelector('button[type="submit"]')) return;
  const username = form.querySelector('input[placeholder="请输入用户名"]');
  const identity = username || form.querySelector('input[type="email"][placeholder="name@example.com"]');
  if (identity) return {form, identity, password, kind: username ? 'username' : 'email'};
}

function fill(input, value) {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, value);
  input.dispatchEvent(new Event('input', {bubbles: true}));
}

// Axios uses XMLHttpRequest for this app. Mark only the native login POST the user opted to remember.
const nativeOpen = XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.open = function(method, resource) {
  const result = nativeOpen.apply(this, arguments);
  if (method.toUpperCase() !== 'POST' || !active?.remember.checked || active.remember.disabled) return result;
  const url = new URL(resource, location.href);
  if (url.origin === location.origin && url.pathname === '/api/v1/auth/login' &&
      active.form.isConnected && loginFields()?.identity === active.identity) {
    this.setRequestHeader('X-LazyCat-Zhinian-Login', encodeURIComponent(ctx.safe_uid) + ':' + active.revision);
  }
  return result;
};

function submitSaved(state) {
  const {form, remember, identity, password, binding} = state;
  if (!binding || !remember.checked || state.kind !== 'username' ||
      form.dataset.lazycatAutoLogin !== 'ready' || new URL(location.href).searchParams.has('manual')) return;
  if (state.scheduled) return;
  state.scheduled = true;
  requestAnimationFrame(() => {
    if (active !== state || !form.isConnected || !remember.checked ||
        form.dataset.lazycatAutoLogin !== 'ready' || loginFields()?.identity !== identity ||
        identity.value !== binding.username || password.value !== binding.password) return;
    // Record the attempted revision, never the password. A rejected password must
    // leave the native form editable without retrying on every render or reload.
    const marker = 'zhinianboke.auto-login.' + ctx.safe_uid;
    if (sessionStorage.getItem(marker) === binding.revision) return;
    sessionStorage.setItem(marker, binding.revision);
    form.requestSubmit();
  });
}

async function mount() {
  const fields = loginFields();
  if (active && fields?.identity === active.identity && fields.kind === active.kind &&
      fields.password === active.password && active.label.isConnected) {
    submitSaved(active);
    return;
  }
  active?.label.remove();
  active = undefined;
  if (!fields) return;
  const {form, identity, password, kind} = fields;
  const label = document.createElement('label');
  label.className = 'mt-3 flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300';
  const remember = document.createElement('input');
  remember.type = 'checkbox';
  remember.checked = false;
  remember.disabled = true;
  label.append(remember, '为当前微服用户记住此应用账号和密码');
  form.after(label);
  const state = {...fields, label, remember, revision: ''};
  active = state;
  let saved;
  try {
    saved = await ctx.persist.get(key);
  } catch {
    if (active === state) label.hidden = true;
    return;
  }
  if (active !== state || !form.isConnected || loginFields()?.identity !== identity) return;
  state.revision = saved?.revision || '';
  remember.disabled = false;
  const bound = saved?.uid === ctx.safe_uid && saved.password && saved.username;
  remember.checked = !saved || !!bound;
  if (bound && saved[kind] && !identity.value && !password.value) {
    fill(identity, saved[kind]);
    fill(password, saved.password);
    state.binding = saved;
    submitSaved(state);
  }
  remember.addEventListener('change', async () => {
    if (remember.checked || active !== state || loginFields()?.identity !== identity) return;
    remember.disabled = true;
    try {
      // The revision prevents an older in-flight login from recreating a forgotten password.
      state.revision = crypto.randomUUID();
      await ctx.persist.set(key, {revision: state.revision});
      if (active === state && saved?.password && password.value === saved.password) fill(password, '');
      state.binding = undefined;
      saved = undefined;
    } catch {
      remember.checked = !!saved?.password;
      state.revision = saved?.revision || '';
      window.alert('未能清除已记住的登录信息，请重试。');
    } finally {
      remember.disabled = false;
    }
  });
}

const refresh = () => { void mount().catch(() => {}); };
new MutationObserver(refresh).observe(document.documentElement, {childList: true, subtree: true, attributes: true, attributeFilter: ['data-lazycat-auto-login']});
refresh();
