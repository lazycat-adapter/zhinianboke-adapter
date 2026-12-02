if (!ctx.safe_uid || ctx.request.method !== 'POST' || ctx.status !== 200) return;
const key = 'zhinianboke.login.v1';
try {
  const pending = ctx.flow.get(key);
  if (!pending || pending.uid !== ctx.safe_uid) return;
  const current = ctx.persist.get(key);
  if ((current?.revision || '') !== pending.revision) return;
  const result = ctx.body.getJSON();
  if (result?.success !== true || result.code !== 200) return;
  const {candidate} = pending;
  let account;
  if (ctx.request.path === '/api/v1/auth/login') {
    if (!Number.isSafeInteger(result.user_id) || result.user_id <= 0 ||
        typeof result.username !== 'string' || !result.username.trim() ||
        typeof result.token !== 'string' || !result.token ||
        typeof result.refresh_token !== 'string' || !result.refresh_token) return;
    if (candidate.username && candidate.username.toLowerCase() !== result.username.toLowerCase()) return;
    account = {id: result.user_id, username: result.username};
    if (candidate.email) account.email = candidate.email;
  } else if (ctx.request.path === '/api/v1/users/change-password' && current?.uid === ctx.safe_uid) {
    account = current;
  } else return;
  ctx.persist.set(key, {
    ...account, uid: ctx.safe_uid, password: candidate.password,
    revision: Date.now().toString(36) + Math.random().toString(36).slice(2),
  });
} catch {
  // A storage error after a valid login must leave the application response intact.
}
