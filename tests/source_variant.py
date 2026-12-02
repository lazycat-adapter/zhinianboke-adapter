"""Check the platform challenge boundary without accounts, external requests or browser interaction."""

import ast
import re
from pathlib import Path
import sys


def validate(root):
    for service in ("backend-web", "websocket", "scheduler"):
        assert (root/service/"main.py").is_file()
        assert (root/service/"logs").is_dir()
    for path in ("backend-web/app/api/routes/captcha_image.py", "backend-web/app/api/routes/captcha_email.py",
                 "common/services/geetest/geetest_lib.py", "frontend-dist/index.html", "python/asyncmy"):
        assert (root/path).exists(), path
    for path in ("backend-web/app/api/routes/captcha_remote.py", "common/services/monitor_remote_risk_client.py",
                 "python/patchright", "python/DrissionPage", "common/services/captcha/human_trails"):
        assert not (root/path).exists(), path
    assert {p.name for p in (root/"common/services/captcha").iterdir() if p.is_file()} == {
        "__init__.py", "token_response.py", "concurrency.py"}
    blocked = {"solve_remote_x5sec_login", "run_slider_verification_with_fallback", "XianyuSliderStealth",
               "_perform_slide", "solve_captcha_via_websocket", "solve_remote_risk", "TrajectoryGenerator"}
    for part in ("common", "backend-web", "websocket", "scheduler"):
        for file in (root / part).rglob("*.py"):
            code = file.read_bytes()
            # Fail closed if future upstream code reintroduces browser masking or
            # scripted gestures outside the removed solver packages.
            assert not re.search(rb"AutomationControlled|dispatch(?:Mouse|Touch)Event|"
                                 rb"\.mouse\.(?:up|down|move)\s*\(|navigator.{0,30}webdriver", code), file
            compile(code, str(file), "exec")
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    assert node.id not in blocked, (file, node.id)
                if isinstance(node, ast.Attribute):
                    assert node.attr not in blocked, (file, node.attr)
                if isinstance(node, ast.alias):
                    assert node.name not in blocked, (file, node.name)
                    assert node.name.split(".")[0] not in {"patchright", "DrissionPage", "pyautogui"}, file
                if isinstance(node, ast.ImportFrom):
                    assert (node.module or "").split(".")[0] not in {"patchright", "DrissionPage", "pyautogui"}, file
    # The handler for an external challenge can only inspect the page and terminate.
    path = root/"websocket/app/services/browser_search/slider_handler.py"
    tree = ast.parse(path.read_text())
    attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    assert attributes <= {"frames", "url", "lower", "locator", "count"}
    assert any(isinstance(node, ast.Raise) for node in ast.walk(tree))
    print("Source variant verified")


if __name__ == "__main__":
    validate(Path(sys.argv[1]))
