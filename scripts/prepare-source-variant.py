#!/usr/bin/env python3
"""Apply the manually reviewed variant to an archive of the pinned upstream revision."""

import ast
import re
import shutil
import sys
from pathlib import Path
from textwrap import indent

ROOT = Path(sys.argv[1])
PATCHES = Path(__file__).resolve().parent.parent / "patches"
MESSAGE = "请在闲鱼官方客户端手动完成验证，然后更新登录状态并在账号管理中重新启用账号。"
STOP = f'raise RuntimeError({MESSAGE!r})'
FAIL = f'return {{"success": False, "message": {MESSAGE!r}}}'


def replace_text(path, before, after):
    file = ROOT / path
    content = file.read_text()
    if content.count(before) != 1:
        raise ValueError(f"Missing or ambiguous source text in {path}")
    file.write_text(content.replace(before, after))


def sections(path, *edits):
    """Line spans refer exclusively to the upstream commit verified by prepare-source.sh."""
    file = ROOT / path
    lines = file.read_text().splitlines(keepends=True)
    for first, last, replacement in sorted(edits, reverse=True):
        lines[first - 1:last] = [replacement + "\n"] if replacement else []
    file.write_text("".join(lines))


def functions(path, **bodies):
    """Remove reviewed functions or replace their bodies while retaining signatures."""
    file = ROOT / path
    tree = ast.parse(file.read_text())
    edits = []
    for name, body in bodies.items():
        nodes = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
        if len(nodes) != 1:
            raise ValueError(f"Expected one {name} in {file}")
        node = nodes[0]
        if body is None:
            first = min([node.lineno] + [dec.lineno for dec in node.decorator_list])
            edits.append((first, node.end_lineno, ""))
        else:
            edits.append((node.body[0].lineno, node.end_lineno, indent(body, " " * (node.col_offset + 4))))
    sections(path, *edits)


def remove_imports(path, modules):
    tree = ast.parse((ROOT / path).read_text())
    entries = [(n.lineno, n.end_lineno, "") for n in ast.walk(tree)
               if isinstance(n, ast.ImportFrom) and n.module in modules]
    if {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} & modules != modules:
        raise ValueError(f"Missing expected imports in {path}")
    sections(path, *entries)


def keep(directory, names):
    for item in (ROOT / directory).iterdir():
        if item.name not in names:
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()


def prepare_backend():
    keep("common/services/captcha", {"__init__.py", "concurrency.py", "token_response.py"})
    keep("websocket/app/services/captcha", {"__init__.py", "concurrency.py", "password_login_state.py"})
    for directory in ["common/services/captcha", "websocket/app/services/captcha"]:
        (ROOT / directory / "__init__.py").write_text('"""Account state and challenge detection."""\n')
    shutil.rmtree(ROOT / "backend-web/app/services/captcha")
    shutil.copyfile(PATCHES / "manual_verification.py", ROOT / "common/services/manual_verification.py")

    # Keep the application's own image, email, and Geetest CAPTCHA routes intact.
    path = "backend-web/app/api/routes/captcha.py"
    remove_imports(path, {"app.api.routes.captcha_remote"})
    replace_text(path, "router.include_router(remote_router)\n", "")
    (ROOT / "backend-web/app/api/routes/captcha_remote.py").unlink()

    # WebSocket exposes other internal management routes. Reject direct challenge requests.
    path = "websocket/app/api/routes/internal.py"
    functions(path, solve_captcha=FAIL, _standalone_password_login=FAIL, password_login_refresh=FAIL)
    remove_imports(path, {"common.services.captcha.slider_mode", "common.services.captcha.weighted_runner",
                          "common.services.captcha.token_account_context"})
    path = "websocket/_bootstrap.py"
    remove_imports(path, {"common.services.captcha.slider_mode"})
    replace_text(path, "    await refresh_slider_mode_from_database()\n", "")
    path = "websocket/app/api/routes/password_login.py"
    functions(path, _run_password_login_sync=None, _start_password_login_thread=None,
              password_login=f'return PasswordLoginResponse(success=False, message={MESSAGE!r})')

    # Interactive account login uses the normal protocol once. A challenge ends the attempt.
    functions("backend-web/app/api/routes/password_login.py", _decide_mode="return True")
    path = "backend-web/app/services/password_login/flow.py"
    sections(path, (226, 267, '                if result.branch == LoginBranch.SLIDER:\n'
                    f'                    _fail_protocol_login(session, {MESSAGE!r}, account_id=account_id)\n'
                    '                    return'), (197, 197, ""))
    functions(path, _read_remote_config=None, _solve_slider=None)
    remove_imports(path, {"common.services.remote_password_login_api"})
    path = "common/services/remote_password_login_api.py"
    functions(path, solve_remote_x5sec_login=None, test_remote_password_login_interface=
              f'return RemotePasswordLoginTestResult(False, {MESSAGE!r}, 409, 0.0)')

    # Third-party token/risk relays must never receive account cookies or challenges.
    path = "common/services/remote_token_api.py"
    refused = f'return RemoteTokenResult(False, {MESSAGE!r}, {{}}, 409, 0.0)'
    functions(path, _build_remote_token_payload=None, _log_remote_token_failure=None,
              request_remote_xianyu_token=refused, request_remote_xianyu_token_sync=refused,
              request_remote_xianyu_token_from_settings=refused, request_remote_xianyu_token_from_settings_sync=refused)
    path = "common/services/token_api_mode.py"
    functions(path, normalize_token_api_mode="return TOKEN_API_MODE_WEB", load_token_api_mode="return TOKEN_API_MODE_WEB",
              load_token_api_mode_sync="return TOKEN_API_MODE_WEB")
    path = "common/services/im_token_api.py"
    functions(path, _request_remote_token_from_settings=None, request_im_token_with_fallback=
              'from common.services.captcha.token_response import is_token_captcha_required\n'
              'from common.services.manual_verification import MESSAGE, ManualVerificationRequired, pause_account\n'
              'result = await request_im_token(cookies_str, device_id, api_mode=TOKEN_API_MODE_WEB, timeout_seconds=timeout_seconds)\n'
              'if is_token_captcha_required(result.response_json):\n'
              '    await pause_account(log_tag)\n'
              '    raise ManualVerificationRequired(MESSAGE)\n'
              'return result')
    path = "backend-web/app/services/chat_new/im_token.py"
    sections(path, (253, 281, f'            if self._is_captcha_required(ret_str, result):\n                logger.warning({MESSAGE!r})\n                return ""'))
    functions(path, _solve_captcha_via_websocket=None)
    path = "backend-web/app/services/websocket_client.py"
    functions(path, solve_captcha=FAIL)
    remove_imports(path, {"common.services.captcha.remote_timeout"})
    path = "websocket/app/services/xianyu/cookie_token_manager.py"
    sections(path, (1342, 1425, '            if self.need_captcha_verification(res_json):\n'
              '                self.current_token = None\n                self.last_token_refresh_status = "failed_captcha"\n'
              f'                await self.send_token_refresh_notification({MESSAGE!r}, "manual_verification")\n                return None'))
    functions(path, _load_remote_captcha_config=None, _request_captcha_url_sync=None, handle_captcha_verification=
              f'await self.send_token_refresh_notification({MESSAGE!r}, "manual_verification")\nreturn None',
              try_password_login_refresh=
              'from common.services.manual_verification import MESSAGE, pause_account\n'
              'await pause_account(self.cookie_id, getattr(self.parent, "user_id", None))\n'
              'await self.send_token_refresh_notification(MESSAGE, "manual_verification")\nreturn False')
    remove_imports(path, {"common.services.captcha.slider_mode","common.services.captcha.token_refetch","common.services.captcha.weighted_runner"})
    path = "scheduler/app/services/scheduler/token_renewal_task.py"
    sections(path, (383, 415, '                if self._is_captcha_required_response(result.response_json):\n'
                    f'                    return self._failed_result(candidate, {MESSAGE!r})'))
    remove_imports(path, {"app.services.scheduler.token_captcha_renewal"})
    (ROOT / "scheduler/app/services/scheduler/token_captcha_renewal.py").unlink()

    # Stop the current operation before either refreshing a token or rotating accounts.
    path = "common/services/xianyu_mtop.py"
    sections(path, (278,283,""), (257,256,
             '        from common.services.captcha.token_response import is_token_captcha_required\n'
             '        if any(marker in ret_msg for marker in VALIDATE_MARKERS) or is_token_captcha_required(res_json):\n'
             '            from common.services.manual_verification import MESSAGE, ManualVerificationRequired, pause_account\n'
             '            await pause_account(account_id, owner_id)\n            raise ManualVerificationRequired(MESSAGE)'))
    path = "scheduler/app/services/scheduler/listing_monitor_task.py"
    sections(path, (381,387,""), (394,398,""), (413,416,""), (464,491,""),
             (501,511, '                    if account_cooldown_manager.is_risk_control_error(error_msg):\n'
                       f'                        raise RuntimeError({MESSAGE!r})\n                    logger.warning(error_msg)'),
             (545,549,""))
    functions(path, _load_remote_risk_config=None, _pass_remote_risk=None)
    remove_imports(path, {"common.services.monitor_remote_risk_client", "common.services.monitor_remote_risk_config"})
    (ROOT / "common/services/monitor_remote_risk_client.py").unlink()
    functions("common/services/monitor_remote_risk_config.py", is_remote_risk_enabled="return False",
              save_remote_risk_config=STOP)
    # Browser authentication and repeated-cookie-reload flows previously depended on stealth code.
    # Users renew marketplace sessions from an official client.
    path = "common/services/cookie_renew_api_service.py"
    functions(path, renew=f'return CookieRenewApiResult(False, cookies_str, api_message={MESSAGE!r})',
              _renew_browser_first=None, _renew_api_first=None, _do_api_renew_with_retry=None)
    path = "common/services/cookie_renew_browser_service.py"
    functions(path, _sync_browser_renew=f'return CookieRenewBrowserResult(False, message={MESSAGE!r})')
    path = "websocket/app/services/xianyu/cookies_refresh_service.py"
    functions(path, _sync_refresh_account_cookies=f'return CookiesRefreshBrowserResult(False, {MESSAGE!r}, [])')
    for path in ("common/services/cookie_renew_browser_service.py","websocket/app/services/xianyu/cookies_refresh_service.py"):
        file = ROOT / path
        file.write_text(re.sub(r'^.*--(?:disable-blink-features=AutomationControlled|disable-web-security).*$\n', '', file.read_text(), flags=re.M))

    path = "websocket/app/services/browser_search/slider_handler.py"
    file = ROOT / path
    file.write_text('from common.services.manual_verification import MESSAGE, ManualVerificationRequired\n\n\n'
                    'class SliderHandler:\n    async def handle_verification(self, page, max_retries=0):\n'
                    '        for frame in page.frames:\n'
                    '            if any(flag in frame.url.lower() for flag in ("punish", "captcha", "validate")):\n'
                    '                raise ManualVerificationRequired(MESSAGE)\n'
                    '            if await frame.locator(".nc-container:visible, #nocaptcha:visible, [class*=captcha]:visible").count():\n'
                    '                raise ManualVerificationRequired(MESSAGE)\n        return True\n')
    path = "websocket/app/services/browser_search/compass.py"
    replace_text(path, "                        except Exception as exc:", "                        except ManualVerificationRequired:\n                            raise\n                        except Exception as exc:")
    replace_text(path,"from app.services.browser_search.slider_handler import SliderHandler","from app.services.browser_search.slider_handler import SliderHandler\nfrom common.services.manual_verification import ManualVerificationRequired")
    # Minimize in-flight work after a challenge. A raised exception stops the detail loop.
    replace_text(path,"pairs = await asyncio.gather(*(guarded(it) for it in detail_targets))",
                 "pairs = [await guarded(item) for item in detail_targets]")
    path = "backend-web/app/services/xianyu_publisher.py"
    sections(path, (8,8,""), (97,97,""), (101,102,""), (112,112,""), (121,124,""), (133,140,""),
             (325,325,f'                raise RuntimeError({MESSAGE!r})'))
    replace_text(path, "（已启用反检测）","")
    path = "common/db/init_database.py"
    replace_text(path,"import logging\n","import logging\nimport os\n")
    replace_text(path,'get_password_hash("admin123")', 'get_password_hash(os.environ["INITIAL_ADMIN_PASSWORD"])')
    replace_text(path,'                logger.info("  密码: admin123")\n',"")
    for service in ("backend-web", "websocket", "scheduler"):
        (ROOT / service / "logs").mkdir(exist_ok=True)
        for pattern in ("*.bat", ".env.example", "Dockerfile", "pyproject.toml"):
            for path in (ROOT/service).glob(pattern):
                path.unlink()


def apply_display_name():
    # Preserve the operator's editable branding; these are the shipped defaults.
    for path, previous in [
        ("frontend/index.html", "闲鱼自动回复管理系统"),
        ("frontend/src/pages/about/About.tsx", "闲鱼自动回复管理系统"),
        ("frontend/src/pages/settings/ContactSettingsTab.tsx", "闲鱼自动回复系统"),
        ("frontend/src/components/layout/Sidebar.tsx", "闲鱼管理系统"),
        ("frontend/src/components/layout/TopNavbar.tsx", "闲鱼管理系统"),
        ("frontend/src/api/settings.ts", "闲鱼管理系统"),
        ("backend-web/app/services/system_setting_service.py", "闲鱼管理系统"),
    ]:
        replace_text(path, previous, "闲鱼自动回复")


def prepare_frontend():
    base = "frontend/src/pages"
    # The gateway already authenticates the microserver user. Seed the native
    # admin-login preference; upstream preserves an administrator's explicit setting.
    replace_text("backend-web/app/services/system_setting_service.py",
                 "    **AUTH_SECURITY_DEFAULTS,\n    **AD_PRICE_DEFAULTS,",
                 '    **AUTH_SECURITY_DEFAULTS,\n    "login_captcha_enabled": ("false", "后台登录滑块"),\n    **AD_PRICE_DEFAULTS,')
    app = "frontend/src/App.tsx"
    replace_text(app, "const Home = React.lazy(() => import('@/pages/home/Home').then(m => ({ default: m.Home })))\n", "")
    replace_text(app, '<Route path="/" element={<Home />} />',
                 '<Route path="/" element={<Navigate to="/dashboard" replace />} />')
    replace_text("frontend/src/components/layout/TopNavbar.tsx", "clearAuth()\n    navigate('/login')",
                 "clearAuth()\n    navigate('/login?manual=1')")
    # An installation generates its own initial administrator password.
    path = base + "/auth/Login.tsx"
    sections(path, (233,237,""), (470,487,""))
    replace_text(path, "{ showDefaultLogin, loginCaptchaEnabled,", "{ loginCaptchaEnabled,")
    replace_text(path, "<form onSubmit={handleSubmit}",
                 '<form data-lazycat-auto-login={loginType === "username" && loginCaptchaEnabled === false && !loading ? "ready" : undefined} onSubmit={handleSubmit}')
    settings = ROOT / base / "settings"
    for component, message in [("SliderModeSetting", MESSAGE),("TokenApiModeSetting","Token 通过闲鱼网页接口获取。"),
                               ("PasswordLoginModeSetting","账号登录使用闲鱼验证流程。")]:
        file = settings / (component + ".tsx")
        file.write_text(f'export function {component}(_props: {{ value: unknown; remoteUrl?: unknown; remoteSecretKey?: unknown; onSaved: (...args: never[]) => void }}) {{\n'
                        f'  return <p>{message}</p>\n}}\n')
    (ROOT/base/"personalSettings/TokenRemoteSettingsCard.tsx").write_text(
        'export function TokenRemoteSettingsCard() { return <p>Token 通过闲鱼网页接口获取。</p> }\n')
    path = base + "/admin/RiskLogs.tsx"
    sections(path,(26,33,""),(73,89,""),(147,296,""),(313,313,""),(316,319,""),
             (384,601, f'      <p>{MESSAGE}</p>'))
    path = base + "/product-monitor/MonitorLogs.tsx"
    sections(path,(16,17,""),(25,25,""),(55,102,""),(153,153,""),(301,376,""))
    # Keep only symbols used by the remaining views.
    for path in [base + "/admin/RiskLogs.tsx", base + "/product-monitor/MonitorLogs.tsx"]:
        file = ROOT / path
        content = file.read_text()
        def prune(match):
            names = [n.strip() for n in match[1].split(",")]
            kept = [n for n in names if len(re.findall(r"\b" + re.escape(n.removeprefix("type ")) + r"\b",content)) > 1]
            return "import { " + ", ".join(kept) + " } from " + match[2] if kept else ""
        file.write_text(re.sub(r"^import \{ ([^\n}]+) \} from ('.*')$",prune,content,flags=re.M))
    file = ROOT / "frontend/package-lock.json"
    file.write_text(file.read_text().replace("https://registry.npmmirror.com/", "https://registry.npmjs.org/"))


if __name__ == "__main__":
    apply_display_name()
    prepare_backend()
    prepare_frontend()
