// Only the login form marks requests for password storage. Upstream handles all authentication.
const {path, method, host} = ctx.request;
const header = 'X-LazyCat-Zhinian-Login';
const marker = ctx.headers.get(header);
if (marker) ctx.headers.del(header);
if (!ctx.safe_uid || method !== 'POST' || ctx.headers.get('Origin') !== 'https://' + host) return;
const site = ctx.headers.get('Sec-Fetch-Site');
if (site && site !== 'same-origin') return;
const key = 'zhinianboke.login.v1';
try {
  const saved = ctx.persist.get(key);
  const revision = saved?.revision || '';
  let candidate;
  if (path === '/api/v1/auth/login') {
    if (!marker) return;
    const [actor, formRevision] = marker.split(':');
    if (actor !== encodeURIComponent(ctx.safe_uid)) {
      ctx.response.send(409, '微服账号已切换，请刷新登录页面');
      return;
    }
    if (revision !== formRevision) return;
    const {username, email, password, verification_code} = ctx.body.getJSON();
    if (verification_code || typeof password !== 'string' || !password) return;
    if (typeof username === 'string' && username.trim()) candidate = {username, password};
    else if (typeof email === 'string' && email.trim()) candidate = {email, password};
    else return;
  } else if (path === '/api/v1/users/change-password') {
    if (!saved?.password || saved.uid !== ctx.safe_uid) return;
    const {current_password, new_password} = ctx.body.getJSON();
    if (saved.password !== current_password || typeof new_password !== 'string' || !new_password) return;
    const token = /^Bearer [\w-]+\.([\w-]+)\.[\w-]+$/i.exec(ctx.headers.get('Authorization') || '');
    if (!token) return;
    const payload = token[1].replace(/-/g, '+').replace(/_/g, '/');
    const claims = JSON.parse(ctx.base64.decode(payload.padEnd(Math.ceil(payload.length / 4) * 4, '=')));
    // The upstream change handler authenticates this bearer and validates the current password.
    if (claims.sub !== String(saved.id)) return;
    candidate = {password: new_password};
  } else return;
  ctx.flow.set(key, {uid: ctx.safe_uid, revision, candidate});
} catch {
  // Invalid or unavailable persistence never changes the native authentication result.
}
