import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const script = name => new Function('ctx', readFileSync(new URL('../content/inject/' + name, import.meta.url), 'utf8'));
const request = script('auth-request.js'), response = script('auth-response.js');
const key = 'zhinianboke.login.v1', login = '/api/v1/auth/login', change = '/api/v1/users/change-password';
const host = 'zhinianboke.box.test';
const success = {success: true, code: 200, user_id: 11, username: 'test-user', token: 'access', refresh_token: 'refresh'};
const loginBody = {username: 'test-user', password: 'sample-password', geetest_challenge: 'user-completed'};

function exchange({uid = 'member-a', owner = uid, marker = true, revision = '', path = login,
  persist = new Map(), body = loginBody, sub = '11', origin = 'https://' + host} = {}) {
  const headers = new Headers({Origin: origin, 'Sec-Fetch-Site': 'same-origin',
    Authorization: 'Bearer h.' + Buffer.from(JSON.stringify({sub})).toString('base64url') + '.s'});
  if (marker) headers.set('X-LazyCat-Zhinian-Login', encodeURIComponent(owner) + ':' + revision);
  const ctx = { safe_uid: uid, request: {method: 'POST', host, path},
    headers: {get: k => headers.get(k), del: k => headers.delete(k)},
    body: {getJSON: () => body}, base64: {decode: value => Buffer.from(value, 'base64').toString()},
    flow: new Map(), persist, response: {send: status => { ctx.rejected = status; }} };
  request(ctx);
  return {ctx, persist, headers, finish(data = success, status = 200) {
    response({...ctx, status, body: {getJSON: () => data}});
    return persist.get(key);
  }};
}

test('password learning waits for the upstream login with both tokens and keeps only the bound app credentials', () => {
  const x = exchange();
  assert.equal(x.persist.size, 0);
  const saved = x.finish();
  assert.deepEqual([saved?.id, saved?.username, saved?.password, saved?.uid], [11,'test-user','sample-password','member-a']);
  assert.ok(saved.revision);
  assert.equal(JSON.stringify(saved).includes('user-completed'), false);
  assert.equal(JSON.stringify(saved).includes('refresh'), false);
  assert.equal(x.headers.has('X-LazyCat-Zhinian-Login'), false);
});

test('manual email-password login stores the canonical username from the successful response', () => {
  const x = exchange({body: {email: 'member@example.com', password: 'pass'}});
  assert.equal(x.finish()?.username, 'test-user');
  assert.equal(x.persist.get(key)?.email, 'member@example.com');
});

test('unmarked forms, other origins/users, OTP, failed CAPTCHA and incomplete responses do not learn a password', () => {
  for (const args of [{marker: false}, {origin: 'https://other.test'}, {owner: 'member-b'}, {uid: ''},
    {path: '/api/v1/accounts/login'}, {body: {email: 'a@b.co', verification_code: '123456'}}]) {
    assert.equal(exchange(args).finish(), undefined);
  }
  for (const data of [{...success, success: false, code: 40001, message: '请完成滑动验证'}, {...success, refresh_token: null},
    {...success, token: null}, {...success, username: 'different'}, {...success, user_id: null}]) {
    assert.equal(exchange().finish(data), undefined);
  }
  assert.equal(exchange().finish(success, 502), undefined);
});

test('password change requires the stored account, its old password and upstream success', () => {
  const {persist} = exchange();
  exchange({persist}).finish();
  const original = persist.get(key);
  assert.ok(original);
  const args = {path: change, persist, marker: false, body: {current_password: 'sample-password', new_password: 'new-sample'}};
  for (const variation of [{sub: '22'}, {body: {...args.body, current_password: 'different'}}]) {
    assert.deepEqual(exchange({...args, ...variation}).finish({success: true, code: 200}), original);
  }
  assert.deepEqual(exchange(args).finish({success: false, code: 40001}), original);
  assert.equal(exchange(args).finish({success: true, code: 200})?.password, 'new-sample');
});

test('an in-flight response and a stale form cannot restore forgotten credentials', () => {
  const x = exchange();
  x.persist.set(key, {revision: 'forgotten'});
  assert.deepEqual(x.finish(), {revision: 'forgotten'});
  assert.deepEqual(exchange({persist: x.persist}).finish(), {revision: 'forgotten'});
});
