import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';

const source = readFileSync(new URL('../content/inject/auth-browser.js', import.meta.url), 'utf8');
const tick = () => new Promise(resolve => setImmediate(resolve));
const key = 'zhinianboke.login.v1', ownerKey = 'zhinianboke.lazycat-session-owner';
const entry = {uid:'owner', id:11, username:'demo', email:'demo@example.com', password:'fixture-pass', revision:'r1'};

function page({saved, uid = 'owner', previousOwner = uid, path = '/login', mode = 'username', ready = true} = {}) {
  const persist = new Map(saved ? [[key, saved]] : []);
  const inputs = [], controls = [], route = new URL('https://zhinianboke.box.test' + path);
  let notify, reloads = 0, submissions = 0;
  route.reload = () => { reloads++; };
  class Element extends EventTarget {
    isConnected = true; hidden = false; disabled = false; children = [];
    append(...children) { this.children.push(...children); }
    remove() { this.isConnected = false; }
  }
  // React tracks assignments through its own value setter. Synthetic input is recognized
  // when the DOM prototype setter advances the field without advancing that tracker.
  class Input extends Element {
    get value() { return this.domValue || ''; }
    set value(v) { this.domValue = v; }
  }
  function field(type, placeholder) {
    const e = Object.assign(new Input(), {type, placeholder, form, model: '', tracked: ''});
    Object.defineProperty(e, 'value', {get() { return this.domValue || ''; }, set(v) { this.tracked = this.domValue = v; }});
    e.addEventListener('input', () => { if (e.tracked !== e.value) e.model = e.tracked = e.value; });
    inputs.push(e);
    return e;
  }
  const form = Object.assign(new Element(), {
    dataset: {lazycatAutoLogin: ready ? "ready" : ""},
    requestSubmit() { submissions++; },
    querySelector(selector) {
      if (selector.includes('submit')) return submit;
      return inputs.find(e => selector.includes(e.placeholder)) || null;
    },
    after(node) { controls.push(node); }
  });
  const submit = new Element();
  const identity = field(mode === 'username' ? 'text' : 'email', mode === 'username' ? '请输入用户名' : 'name@example.com');
  const other = mode === 'email-code' ? field('text','6位数字验证码') : field('password','请输入密码');
  const document = Object.assign(new Element(), {
    documentElement: new Element(),
    createElement(tag) { const e = tag === 'input' ? new Input() : new Element(); e.tag = tag; return e; },
    querySelector(selector) { return selector === '#root' ? this.documentElement : selector.includes('form') ? form : null; },
  });
  const window = Object.assign(new EventTarget(), {isSecureContext: true});
  window.top = window;
  const store = new Map([[ownerKey, previousOwner], ['auth_token','access'], ['refresh_token','refresh'],
    ['user_info','user'], ['auth-storage','zustand']]);
  const localStorage = {getItem: k => store.get(k), setItem: (k,v) => store.set(k,v), removeItem: k => store.delete(k)};
  class XHR {
    headers = new Map();
    open(method,url) { this.method = method; this.url = url; }
    setRequestHeader(name,value) { this.headers.set(name,value); }
  }
  class MapStorage extends Map { getItem(k) { return this.get(k); } setItem(k,v) { this.set(k,v); } }
  const env = {ctx: {safe_uid: uid, request:{host:route.host}, persist}, window, document, location:route,
    sessionStorage: new MapStorage(), requestAnimationFrame: fn => setImmediate(fn), localStorage, HTMLInputElement:Input, XMLHttpRequest:XHR, Event, URL, crypto,
    MutationObserver:class { constructor(fn) { notify = fn; } observe() {} }};
  runInNewContext('(function(){' + source + '\n})()', env);
  return {identity, other, persist, store, route, form, get submissions() {return submissions;}, notify: () => notify?.(), get reloads() {return reloads;},
    checkbox: () => controls.filter(c => c.isConnected).flatMap(c => c.children).find(e => e?.type === 'checkbox'),
    request(path = '/api/v1/auth/login') { const xhr = new XHR(); xhr.open('POST',path,true); return xhr.headers.get('X-LazyCat-Zhinian-Login'); }};
}

test('a verified binding populates React state, submits once when ready and can be forgotten immediately', async () => {
  const p = page({saved:entry});
  await tick();
  assert.deepEqual([p.identity.model,p.other.model], ['demo','fixture-pass']);
  assert.equal(p.checkbox().checked,true);
  assert.equal(p.request(),'owner:r1');
  p.checkbox().checked = false;
  p.checkbox().dispatchEvent(new Event('change'));
  await tick();
  assert.equal(p.other.model,'');
  assert.equal(p.persist.get(key)?.password, undefined);
  assert.notEqual(p.persist.get(key)?.revision, 'r1');
  assert.equal(p.request(),undefined);
});

test('first login can opt out and a persisted opt-out remains effective', async () => {
  const p = page();
  await tick();
  assert.equal(p.checkbox()?.checked,true);
  const forgotten = page({saved:{revision:"forgot"}}); await tick();
  assert.equal(forgotten.checkbox().checked,false);
  p.checkbox().checked = false;
  assert.equal(p.request(),undefined);
  p.checkbox().checked = true;
  p.checkbox().dispatchEvent(new Event('change'));
  assert.equal(p.request(),'owner:');
  assert.equal(p.request('https://third.test/api/v1/auth/login'),undefined);
  assert.equal(p.request('/api/v1/accounts/login'),undefined);
});

test('email-password mode fills email and password; email-code and other routes receive neither', async () => {
  const email = page({saved:entry,mode:'email-password'});
  const otp = page({saved:entry,mode:'email-code'});
  const other = page({saved:entry,path:'/register'});
  await tick();
  assert.deepEqual([email.identity.model,email.other.model],['demo@example.com','fixture-pass']);
  for (const p of [otp,other]) {
    assert.deepEqual([p.identity.model,p.other.model],['','']);
    assert.equal(p.request(),undefined);
  }
});

test('a LazyCat user switch drops all four native session values before reloading', () => {
  const p = page({previousOwner:'someone-else',path:'/dashboard'});
  for (const k of ['auth_token','refresh_token','auth-storage','user_info']) assert.equal(p.store.has(k),false);
  assert.equal(p.reloads,1);
});

test('only submits once after native settings are ready, and keeps manual logout usable', async () => {
  const p = page({saved:entry,ready:false});
  await tick(); await tick(); assert.equal(p.submissions,0);
  p.form.dataset.lazycatAutoLogin = 'ready'; p.notify();
  await tick(); await tick(); assert.equal(p.submissions,1);
  p.notify(); await tick(); assert.equal(p.submissions,1);
  for (const options of [{saved:entry,path:'/login?manual=1'}, {}, {saved:{...entry,uid:'another'}}]) {
    const q=page(options); await tick(); await tick(); assert.equal(q.submissions,0);
  }
});
