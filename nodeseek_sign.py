# -*- coding: utf-8 -*-

import os
import time
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from curl_cffi import requests
from yescaptcha import YesCaptchaSolver, YesCaptchaSolverError
from turnstile_solver import TurnstileSolver, TurnstileSolverError
# ---------------- 通知模块动态加载 ----------------
hadsend = False
send = None
try:
    from notify import send
    hadsend = True
except ImportError:
    print("未加载通知模块，跳过通知功能")

# ---------------- 环境检测函数 ----------------
def detect_environment():
    """检测当前运行环境"""
    # 检测是否在青龙环境中
    ql_path_markers = ['/ql/data/', '/ql/config/', '/ql/', '/.ql/']
    in_ql_env = False
    
    for path in ql_path_markers:
        if os.path.exists(path):
            in_ql_env = True
            break
    
    # 检测是否在GitHub Actions环境中
    in_github_env = os.environ.get("GITHUB_ACTIONS") == "true" or (os.environ.get("GH_PAT") and os.environ.get("GITHUB_REPOSITORY"))
    
    if in_ql_env:
        return "qinglong"
    elif in_github_env:
        return "github"
    else:
        return "unknown"

# ---------------- GitHub 变量写入函数 ----------------
def save_cookie_to_github_var(var_name: str, cookie: str):
    import requests as py_requests
    token = os.environ.get("GH_PAT")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        print("GH_PAT 或 GITHUB_REPOSITORY 未设置，跳过GitHub变量更新")
        return False

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }

    url_check = f"https://api.github.com/repos/{repo}/actions/variables/{var_name}"
    url_create = f"https://api.github.com/repos/{repo}/actions/variables"

    data = {"name": var_name, "value": cookie}

    response = py_requests.patch(url_check, headers=headers, json=data)
    if response.status_code == 204:
        print(f"GitHub: {var_name} 更新成功")
        return True
    elif response.status_code == 404:
        print(f"GitHub: {var_name} 不存在，尝试创建...")
        response = py_requests.post(url_create, headers=headers, json=data)
        if response.status_code == 201:
            print(f"GitHub: {var_name} 创建成功")
            return True
        else:
            print(f"GitHub创建失败: {response.status_code}, {response.text}")
            return False
    else:
        print(f"GitHub设置失败: {response.status_code}, {response.text}")
        return False

# ---------------- 青龙面板变量删除函数 ----------------
def delete_ql_env(var_name: str):
    """删除青龙面板中的指定环境变量"""
    try:
        print(f"查询要删除的环境变量: {var_name}")
        env_result = QLAPI.getEnvs({"searchValue": var_name})
        
        env_ids = []
        if env_result.get("code") == 200 and env_result.get("data"):
            for env in env_result.get("data"):
                if env.get("name") == var_name:
                    env_ids.append(env.get("id"))
        
        if env_ids:
            print(f"找到 {len(env_ids)} 个环境变量需要删除: {env_ids}")
            delete_result = QLAPI.deleteEnvs({"ids": env_ids})
            if delete_result.get("code") == 200:
                print(f"成功删除环境变量: {var_name}")
                return True
            else:
                print(f"删除环境变量失败: {delete_result}")
                return False
        else:
            print(f"未找到环境变量: {var_name}")
            return True
    except (TurnstileSolverError, YesCaptchaSolverError) as e:
        print(f"验证码解析错误: {e}")
        return None
    except Exception as e:
        print(f"删除环境变量异常: {str(e)}")
        return False

# ---------------- 青龙面板变量更新函数 ----------------
def save_cookie_to_ql(var_name: str, cookie: str):
    """保存Cookie到青龙面板环境变量"""
    
    try:
        delete_result = delete_ql_env(var_name)
        if not delete_result:
            print("删除已有变量失败，但仍将尝试创建新变量")
        
        create_data = {
            "envs": [
                {
                    "name": var_name,
                    "value": cookie,
                    "remarks": "NodeSeek签到自动创建",
                    "status": 2  # 启用状态
                }
            ]
        }
        
        create_result = QLAPI.createEnv(create_data)
        if create_result.get("code") == 200:
            print(f"青龙面板环境变量 {var_name} 创建成功")
            return True
        else:
            print(f"青龙面板环境变量创建失败: {create_result}")
            return False
    except Exception as e:
        print(f"青龙面板环境变量操作异常: {str(e)}")
        return False

# ---------------- 统一变量保存函数 ----------------
def save_cookie(var_name: str, cookie: str):
    """根据当前环境保存Cookie到相应位置"""
    env_type = detect_environment()
    
    if env_type == "qinglong":
        print("检测到青龙环境，保存变量到青龙面板...")
        return save_cookie_to_ql(var_name, cookie)
    elif env_type == "github":
        print("检测到GitHub环境，保存变量到GitHub Actions...")
        return save_cookie_to_github_var(var_name, cookie)
    else:
        print("未检测到支持的环境，跳过变量保存")
        return False

# ---------------- 登录逻辑 ----------------
def session_login(user, password, solver_type, api_base_url, client_key):
    try:
        if solver_type.lower() == "yescaptcha":
            print("正在使用 YesCaptcha 解决验证码...")
            solver = YesCaptchaSolver(
                api_base_url=api_base_url or "https://api.yescaptcha.com",
                client_key=client_key
            )
        else:  # 默认使用 turnstile_solver
            print("正在使用 TurnstileSolver 解决验证码...")
            solver = TurnstileSolver(
                api_base_url=api_base_url,
                client_key=client_key
            )

        token = solver.solve(
            url="https://www.nodeseek.com/signIn.html",
            sitekey="0x4AAAAAAAaNy7leGjewpVyR",
            verbose=True
        )
        if not token:
            print("验证码解析失败")
            return None
    except Exception as e:
        print(f"验证码错误: {e}")
        return None

    session = requests.Session(impersonate="chrome110")
    session.get("https://www.nodeseek.com/signIn.html")

    data = {
        "username": user,
        "password": password,
        "token": token,
        "source": "turnstile"
    }
    headers = {
        'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
        'sec-ch-ua': "\"Not A(Brand\";v=\"99\", \"Microsoft Edge\";v=\"121\", \"Chromium\";v=\"121\"",
        'sec-ch-ua-mobile': "?0",
        'sec-ch-ua-platform': "\"Windows\"",
        'origin': "https://www.nodeseek.com",
        'sec-fetch-site': "same-origin",
        'sec-fetch-mode': "cors",
        'sec-fetch-dest': "empty",
        'referer': "https://www.nodeseek.com/signIn.html",
        'accept-language': "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
        'Content-Type': "application/json"
    }
    try:
        response = session.post("https://www.nodeseek.com/api/account/signIn", json=data, headers=headers)
        resp_json = response.json()
        if resp_json.get("success"):
            cookies = session.cookies.get_dict()
            cookie_string = '; '.join([f"{k}={v}" for k, v in cookies.items()])
            return cookie_string
        else:
            print("登录失败:", resp_json.get("message"))
            return None
    except Exception as e:
        print("登录异常:", e)
        return None

# ---------------- 签到逻辑 ----------------
def uc_sign(ns_cookie, ns_random):
    """用 undetected-chromedriver 过 CF 后在页面内 fetch POST 签到，返回响应文本或 None。"""
    try:
        import os, subprocess, time
        import undetected_chromedriver as uc
        xvfb = subprocess.Popen(["Xvfb", ":98", "-screen", "0", "1280x720x24"])
        os.environ["DISPLAY"] = ":98"
        time.sleep(2)
        driver = None
        try:
            options = uc.ChromeOptions()
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            driver = uc.Chrome(options=options, headless=False, use_subprocess=True)
            driver.get("https://www.nodeseek.com/board")
            time.sleep(5)
            for part in ns_cookie.split(";"):
                part = part.strip()
                if "=" in part:
                    k, v = part.split("=", 1)
                    try:
                        driver.add_cookie({"name": k.strip(), "value": v.strip(), "domain": ".nodeseek.com", "path": "/"})
                    except Exception:
                        pass
            driver.get("https://www.nodeseek.com/board")
            for i in range(15):
                time.sleep(2)
                if "Just a moment" not in driver.title:
                    break
            # CF 挑战升级为 Turnstile 交互框时，主动点复选框位置（iframe 左侧约 28,28）
            for attempt in range(6):
                if "Just a moment" not in driver.title:
                    break
                try:
                    frames = driver.find_elements("tag name", "iframe")
                    clicked = False
                    for fr in frames:
                        src_attr = fr.get_attribute("src") or ""
                        if "challenges.cloudflare.com" in src_attr or "turnstile" in src_attr:
                            from selenium.webdriver.common.action_chains import ActionChains
                            ActionChains(driver).move_to_element_with_offset(fr, 28, 28).pause(0.5).click().perform()
                            print(f"UC clicked turnstile checkbox attempt {attempt + 1}")
                            clicked = True
                            break
                    if not clicked:
                        print("UC no turnstile iframe found")
                except Exception as ce:
                    print("UC click error:", ce)
                time.sleep(6)
            print("UC title:", driver.title)
            script = "var cb = arguments[arguments.length - 1]; fetch(arguments[0], {method: 'POST', credentials: 'include', headers: {'Content-Type': 'application/json'}}).then(function(r) { return r.text(); }).then(cb).catch(function(e) { cb('ERR ' + e); });"
            body = driver.execute_async_script(script, f"https://www.nodeseek.com/api/attendance?random={ns_random}")
            print("UC post body:", str(body)[:500])
            return body
        finally:
            if driver is not None:
                driver.quit()
            xvfb.terminate()
    except Exception as e:
        print(f"UC error: {e}")
        return None
def se_sign(ns_cookie, ns_random):
    """用 Selenium(仿 FlareSolverr 配置)过 CF 后 fetch POST 签到，返回响应文本或 None。"""
    try:
        import os, subprocess, time
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.common.action_chains import ActionChains
        xvfb = subprocess.Popen(["Xvfb", ":97", "-screen", "0", "1280x720x24"])
        os.environ["DISPLAY"] = ":97"
        time.sleep(2)
        driver = None
        try:
            options = webdriver.ChromeOptions()
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_experimental_option("excludeSwitches", ["enable-automation"])
            options.add_experimental_option("useAutomationExtension", False)
            driver = webdriver.Chrome(options=options)
            driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"})
            driver.get("https://www.nodeseek.com/board")
            time.sleep(5)
            for part in ns_cookie.split(";"):
                part = part.strip()
                if "=" in part:
                    k, v = part.split("=", 1)
                    try:
                        driver.add_cookie({"name": k.strip(), "value": v.strip(), "domain": ".nodeseek.com", "path": "/"})
                    except Exception:
                        pass
            driver.get("https://www.nodeseek.com/board")
            for i in range(10):
                time.sleep(2)
                if "Just a moment" not in driver.title:
                    break
            if "Just a moment" in driver.title:
                for tabs in range(1, 4):
                    actions = ActionChains(driver)
                    actions.pause(2)
                    for t in range(tabs):
                        actions.send_keys(Keys.TAB).pause(0.3)
                    actions.pause(1)
                    actions.send_keys(Keys.SPACE).perform()
                    print(f"SE pressed tab x{tabs} + space")
                    time.sleep(5)
                    if "Just a moment" not in driver.title:
                        break
            print("SE title:", driver.title)
            js = " ".join([
                "var cb = arguments[arguments.length - 1];",
                "fetch(arguments[0], {method: 'POST', credentials: 'include',"
                "headers: {'Content-Type': 'application/json'}})",
                ".then(function(r) { return r.text(); })",
                ".then(cb).catch(function(e) { cb('ERR ' + e); });",
            ])
            body = driver.execute_async_script(js, f"https://www.nodeseek.com/api/attendance?random={ns_random}")
            print("SE post body:", str(body)[:500])
            return body
        finally:
            if driver is not None:
                driver.quit()
            xvfb.terminate()
    except Exception as e:
        print(f"SE error: {e}")
        return None
def pw_sign(ns_cookie, ns_random):
    """用 Playwright 真浏览器（有头模式）过 CF 后在页面内 fetch POST 签到，返回响应文本或 None。"""
    try:
        import os, subprocess, time
        from playwright.sync_api import sync_playwright
        cookies = []
        for part in ns_cookie.split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                cookies.append({"name": k.strip(), "value": v.strip(), "domain": ".nodeseek.com", "path": "/"})
        xvfb = subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1280x720x24"])
        os.environ["DISPLAY"] = ":99"
        time.sleep(2)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=False, args=["--no-sandbox", "--disable-blink-features=AutomationControlled"], ignore_default_args=["--enable-automation"])
                ctx = browser.new_context(user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
                ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                ctx.add_cookies(cookies)
                page = ctx.new_page()
                page.goto("https://www.nodeseek.com/board", wait_until="domcontentloaded", timeout=60000)
                for i in range(4):
                    page.wait_for_timeout(2000)
                    if "Just a moment" not in page.title():
                        break
                print("PW frames:", [f.url for f in page.frames])
                if "Just a moment" in page.title():
                    for attempt in range(6):
                        if "Just a moment" not in page.title():
                            break
                        try:
                            clicked = False
                            for fr in page.frames:
                                if "challenges.cloudflare.com" in fr.url or "turnstile" in fr.url:
                                    el = fr.frame_element()
                                    box = el.bounding_box()
                                    if box:
                                        page.mouse.move(box["x"] + 28, box["y"] + 28, steps=10)
                                        page.wait_for_timeout(500)
                                        page.mouse.click(box["x"] + 28, box["y"] + 28)
                                        print(f"PW clicked turnstile checkbox attempt {attempt + 1} at {box}")
                                        clicked = True
                                        break
                            if not clicked:
                                print("PW no turnstile frame box")
                        except Exception as ce:
                            print("PW click error:", ce)
                        page.wait_for_timeout(6000)
                for i in range(15):
                    page.wait_for_timeout(2000)
                    if "Just a moment" not in page.title():
                        break
                print("PW title:", page.title())
                result = page.evaluate("(async (url) => { const r = await fetch(url, {method: 'POST', credentials: 'include', headers: {'Content-Type': 'application/json'}}); return await r.text(); })", f"https://www.nodeseek.com/api/attendance?random={ns_random}")
                print("PW post body:", result[:500])
                browser.close()
                return result
        finally:
            xvfb.terminate()
    except Exception as e:
        print(f"PW error: {e}")
        return None
def fs_post_attendance(ns_cookie, ns_random):
    """用FlareSolverr的真实浏览器会话直接POST签到接口，返回响应文本或None。"""
    try:
        import requests as plain_requests
        base = "http://localhost:8191/v1"
        cookies = []
        for part in ns_cookie.split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                cookies.append({"name": k.strip(), "value": v.strip(), "domain": ".nodeseek.com", "path": "/"})
        plain_requests.post(base, json={"cmd": "sessions.create", "session": "ns"}, timeout=30)
        try:
            r1 = plain_requests.post(base, json={"cmd": "request.get", "url": "https://www.nodeseek.com/board", "session": "ns", "cookies": cookies, "maxTimeout": 60000}, timeout=120)
            print("FS board status:", r1.json().get("status"))
            r2 = plain_requests.post(base, json={"cmd": "request.post", "url": f"https://www.nodeseek.com/api/attendance?random={ns_random}", "session": "ns", "postData": "{}", "maxTimeout": 60000}, timeout=120)
            sol = r2.json().get("solution", {})
            body = sol.get("response", "")
            print("FS post status:", sol.get("status"), "body:", body[:500])
            return body
        finally:
            try:
                plain_requests.post(base, json={"cmd": "sessions.destroy", "session": "ns"}, timeout=30)
            except Exception:
                pass
    except Exception as e:
        print(f"FS post error: {e}")
        return None
def get_cf_clearance():
    """通过本地 FlareSolverr 获取 Cloudflare 放行 Cookie 与 UA，失败返回 (None, None)。"""
    try:
        import requests as plain_requests
        resp = plain_requests.post("http://localhost:8191/v1", json={"cmd": "request.get", "url": "https://www.nodeseek.com/board", "maxTimeout": 60000}, timeout=90)
        sol = resp.json().get("solution", {})
        clearance = None
        for c in sol.get("cookies", []):
            if c.get("name") == "cf_clearance":
                clearance = c.get("value")
        ua = sol.get("userAgent")
        print(f"FlareSolverr clearance: {'yes' if clearance else 'none'}, UA: {ua}")
        return clearance, ua
    except Exception as e:
        print(f"FlareSolverr error: {e}")
        return None, None

def sign(ns_cookie, ns_random):
    if not ns_cookie:
        return "invalid", "无有效Cookie"
    headers = {
        'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
        'origin': "https://www.nodeseek.com",
        'referer': "https://www.nodeseek.com/board",
        'Content-Type': 'application/json',
        'Cookie': ns_cookie        
    }
    clearance, cf_ua = get_cf_clearance()
    if clearance:
        if cf_ua:
            headers['User-Agent'] = cf_ua
        if 'cf_clearance=' not in headers.get('Cookie', ''):
            headers['Cookie'] = headers.get('Cookie', '') + f"; cf_clearance={clearance}"
    try:
        url = f"https://www.nodeseek.com/api/attendance?random={ns_random}"
        data = None
        # 依次尝试多种过 CF 方式；只有拿到可解析的 JSON 才算数，
        # 拿到 403 HTML 时继续换下一种（旧逻辑 SE 返回 HTML 就不再试 FS，是 bug）
        import re as _re
        for method in (se_sign, fs_post_attendance, uc_sign, pw_sign):
            try:
                body = method(ns_cookie, ns_random)
            except Exception as me:
                print(f"{method.__name__} raised: {me}")
                body = None
            if not body:
                continue
            m = _re.search(r"\{.*\}", str(body), _re.S)
            if m:
                try:
                    parsed = json.loads(m.group(0))
                except Exception:
                    parsed = None
                if isinstance(parsed, dict) and ("message" in parsed or "success" in parsed):
                    data = parsed
                    break
            print(f"{method.__name__} 未拿到有效 JSON，换下一种方式")
        if data is None:
            session = requests.Session(impersonate="chrome124")
            session.get("https://www.nodeseek.com/board", headers=headers)
            response = session.post(url, headers=headers)
            print("DIAG status:", response.status_code, "body:", response.text[:800])
            data = response.json()
        msg = data.get("message", "")
        if "鸡腿" in msg or data.get("success"):
                return "success", msg
        elif "已完成签到" in msg:
            return "already", msg
        elif data.get("status") == 404:
            return "invalid", msg
        return "fail", msg
    except Exception as e:
        return "error", str(e)

# ---------------- 查询签到收益统计函数 ----------------
def get_signin_stats(ns_cookie, days=30):
    """查询前days天内的签到收益统计"""
    if not ns_cookie:
        return None, "无有效Cookie"
    
    if days <= 0:
        days = 1
    
    headers = {
        'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
        'origin': "https://www.nodeseek.com",
        'referer': "https://www.nodeseek.com/board",
        'Cookie': ns_cookie
    }
    
    try:
        # 使用UTC+8时区（上海时区）
        shanghai_tz = ZoneInfo("Asia/Shanghai")
        now_shanghai = datetime.now(shanghai_tz)
        
        # 计算查询开始时间：当前时间减去指定天数
        query_start_time = now_shanghai - timedelta(days=days)
        
        # 获取多页数据以确保覆盖指定天数内的所有数据
        all_records = []
        page = 1
        
        while page <= 20:  # 最多查询20页，防止无限循环
            url = f"https://www.nodeseek.com/api/account/credit/page-{page}"
            response = requests.get(url, headers=headers, impersonate="chrome110")
            data = response.json()
            
            if not data.get("success") or not data.get("data"):
                break
                
            records = data.get("data", [])
            if not records:
                break
                
            # 检查最后一条记录的时间，如果超出查询范围就停止
            last_record_time = datetime.fromisoformat(
                records[-1][3].replace('Z', '+00:00'))
            last_record_time_shanghai = last_record_time.astimezone(shanghai_tz)
            if last_record_time_shanghai < query_start_time:
                # 只添加在查询范围内的记录
                for record in records:
                    record_time = datetime.fromisoformat(
                        record[3].replace('Z', '+00:00'))
                    record_time_shanghai = record_time.astimezone(shanghai_tz)
                    if record_time_shanghai >= query_start_time:
                        all_records.append(record)
                break
            else:
                all_records.extend(records)
                
            page += 1
            time.sleep(0.5)
        
        # 筛选指定天数内的签到收益记录
        signin_records = []
        for record in all_records:
            amount, balance, description, timestamp = record
            record_time = datetime.fromisoformat(
                timestamp.replace('Z', '+00:00'))
            record_time_shanghai = record_time.astimezone(shanghai_tz)
            
            # 只统计指定天数内的签到收益
            if (record_time_shanghai >= query_start_time and
                    "签到收益" in description and "鸡腿" in description):
                signin_records.append({
                    'amount': amount,
                    'date': record_time_shanghai.strftime('%Y-%m-%d'),
                    'description': description
                })
        
        # 生成时间范围描述
        period_desc = f"近{days}天"
        if days == 1:
            period_desc = "今天"
        
        if not signin_records:
            return {
                'total_amount': 0,
                'average': 0,
                'days_count': 0,
                'records': [],
                'period': period_desc,
            }, f"查询成功，但没有找到{period_desc}的签到记录"
        
        # 统计数据
        total_amount = sum(record['amount'] for record in signin_records)
        days_count = len(signin_records)
        average = round(total_amount / days_count, 2) if days_count > 0 else 0
        
        stats = {
            'total_amount': total_amount,
            'average': average,
            'days_count': days_count,
            'records': signin_records,
            'period': period_desc
        }
        
        return stats, "查询成功"
        
    except Exception as e:
        return None, f"查询异常: {str(e)}"

# ---------------- 显示签到统计信息 ----------------
def print_signin_stats(stats, account_name):
    """打印签到统计信息"""
    if not stats:
        return
        
    print(f"\n==== {account_name} 签到收益统计 ({stats['period']}) ====")
    print(f"签到天数: {stats['days_count']} 天")
    print(f"总获得鸡腿: {stats['total_amount']} 个")
    print(f"平均每日鸡腿: {stats['average']} 个")
    

# ---------------- 今日所得与当前余额（供TG推送展示） ----------------
def get_today_and_balance(ns_cookie):
    """查询今日签到所得与当前鸡腿余额，返回 (今日所得或None, 当前余额或None)。
    信用流水记录格式: [amount, balance, description, timestamp]，按时间倒序；
    第一条流水的 balance 即当前余额，今日「签到收益」流水的 amount 之和即今日所得。"""
    if not ns_cookie:
        return None, None
    headers = {
        'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
        'origin': "https://www.nodeseek.com",
        'referer': "https://www.nodeseek.com/board",
        'Cookie': ns_cookie
    }
    shanghai_tz = ZoneInfo("Asia/Shanghai")
    today_str = datetime.now(shanghai_tz).strftime('%Y-%m-%d')
    balance = None
    today_amount = None
    try:
        for page in range(1, 4):
            url = f"https://www.nodeseek.com/api/account/credit/page-{page}"
            response = requests.get(url, headers=headers, impersonate="chrome110")
            data = response.json()
            if not data.get("success") or not data.get("data"):
                break
            records = data.get("data", [])
            if not records:
                break
            if page == 1:
                balance = records[0][1]
            stop = False
            for record in records:
                amount, bal, description, timestamp = record
                rt = datetime.fromisoformat(timestamp.replace('Z', '+00:00')).astimezone(shanghai_tz)
                if rt.strftime('%Y-%m-%d') == today_str and "签到收益" in description:
                    today_amount = (today_amount or 0) + amount
                if rt.strftime('%Y-%m-%d') < today_str:
                    stop = True
            if stop:
                break
            time.sleep(0.5)
    except Exception as e:
        print(f"查询今日所得/余额异常: {e}")
    return today_amount, balance


def write_status(today_amount, balance):
    """把今日所得与当前余额写入 checkin_status.json，供每日 TG 核查读取展示。
    同一天重复运行时，本次数值缺失则保留当天先前已记录的数值。"""
    status_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkin_status.json")
    shanghai_tz = ZoneInfo("Asia/Shanghai")
    today_str = datetime.now(shanghai_tz).strftime('%Y-%m-%d')
    prev = {}
    try:
        if os.path.exists(status_path):
            with open(status_path, encoding="utf-8") as f:
                prev = json.load(f)
    except Exception:
        prev = {}
    if today_amount is None and prev.get("date") == today_str:
        today_amount = prev.get("today")
    if balance is None and prev.get("date") == today_str:
        balance = prev.get("balance")
    data = {
        "site": "nodeseek",
        "date": today_str,
        "today": today_amount,
        "balance": balance,
        "unit": "鸡腿",
        "updated_at": datetime.now(shanghai_tz).isoformat(timespec="seconds"),
    }
    with open(status_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"状态文件已更新：今日所得 {today_amount}，当前余额 {balance}")


# ---------------- 主流程 ----------------
if __name__ == "__main__":
    solver_type = os.getenv("SOLVER_TYPE", "turnstile")
    api_base_url = os.getenv("API_BASE_URL", "")
    client_key = os.getenv("CLIENTT_KEY", "") 
    ns_random = os.getenv("NS_RANDOM", "true")

    env_type = detect_environment()
    print(f"当前运行环境: {env_type}")
    
    accounts = []

    # 先收集账号密码配置
    user = os.getenv("USER")
    password = os.getenv("PASS")
    if user and password:
        accounts.append({"user": user, "password": password})

    index = 1
    while True:
        user = os.getenv(f"USER{index}")
        password = os.getenv(f"PASS{index}")
        if user and password:
            accounts.append({"user": user, "password": password})
            index += 1
        else:
            break
    
    # 读取现有Cookie
    all_cookies = os.getenv("NS_COOKIE", "")
    cookie_list = all_cookies.split("&")
    cookie_list = [c.strip() for c in cookie_list if c.strip()]
    
    print(f"共发现 {len(accounts)} 个账户配置，{len(cookie_list)} 个现有Cookie")
    
    if len(accounts) == 0 and len(cookie_list) > 0:
        for i in range(len(cookie_list)):
            accounts.append({"user": "", "password": ""})
    
    max_count = max(len(accounts), len(cookie_list))
    
    while len(accounts) < max_count:
        accounts.append({"user": "", "password": ""})
    
    while len(cookie_list) < max_count:
        cookie_list.append("")
    
    cookies_updated = False
    
    for i in range(max_count):
        account_index = i + 1
        account = accounts[i]
        user = account["user"]
        password = account["password"]
        cookie = cookie_list[i] if i < len(cookie_list) else ""
        
        display_user = user if user else f"账号{account_index}"
        
        print(f"\n==== 账号 {display_user} 开始签到 ====")
        
        if cookie:
            result, msg = sign(cookie, ns_random)
        else:
            result, msg = "invalid", "无Cookie"

        if result in ["success", "already"]:
            print(f"账号 {display_user} 签到成功: {msg}")
            
            print("正在查询签到收益统计...")
            stats, stats_msg = get_signin_stats(cookie, 30)
            if stats:
                print_signin_stats(stats, display_user)
            else:
                print(f"统计查询失败: {stats_msg}")

            try:
                t_amt, t_bal = get_today_and_balance(cookie)
                write_status(t_amt, t_bal)
            except Exception as e:
                print(f"写状态文件异常（不影响签到结果）: {e}")
            
            if hadsend:
                try:
                    notification_msg = f"账号 {display_user} 签到成功：{msg}"
                    if stats:
                        notification_msg += f"\n{stats['period']}已签到{stats['days_count']}天，共获得{stats['total_amount']}个鸡腿，平均{stats['average']}个/天"
                    send("NodeSeek 签到", notification_msg)
                except Exception as e:
                    print(f"发送通知失败: {e}")
        else:
            print(f"签到失败或Cookie无效: {msg}")
            
            if user and password:
                print("尝试重新登录获取新Cookie...")
                new_cookie = session_login(user, password, solver_type, api_base_url, client_key)
                if new_cookie:
                    print("登录成功，使用新Cookie重新签到...")
                    result, msg = sign(new_cookie, ns_random)
                    if result in ["success", "already"]:
                        print(f"账号 {display_user} 签到成功: {msg}")
                        cookies_updated = True
                        
                        print("正在查询签到收益统计...")
                        stats, stats_msg = get_signin_stats(new_cookie, 30)
                        if stats:
                            print_signin_stats(stats, display_user)
                        else:
                            print(f"统计查询失败: {stats_msg}")

                        try:
                            t_amt, t_bal = get_today_and_balance(new_cookie)
                            write_status(t_amt, t_bal)
                        except Exception as e:
                            print(f"写状态文件异常（不影响签到结果）: {e}")
                        
                        cookie_list[i] = new_cookie
                        
                        if hadsend:
                            try:
                                notification_msg = f"账号 {display_user} 签到成功：{msg}"
                                if stats:
                                    notification_msg += f"\n{stats['period']}已签到{stats['days_count']}天，共获得{stats['total_amount']}个鸡腿，平均{stats['average']}个/天"
                                send("NodeSeek 签到", notification_msg)
                            except Exception as e:
                                print(f"发送通知失败: {e}")
                    else:
                        print(f"账号 {display_user} 重新签到仍然失败: {msg}")
                else:
                    print(f"账号 {display_user} 登录失败，无法获取新Cookie")
                    if hadsend:
                        try:
                            send("NodeSeek 登录失败", f"账号 {display_user} 登录失败")
                        except Exception as e:
                            print(f"发送通知失败: {e}")
            else:
                print(f"账号 {display_user} 无法重新登录: 未配置用户名或密码")
    
    if cookies_updated and cookie_list:
        print("\n==== 处理完毕，保存更新后的Cookie ====")
        all_cookies_new = "&".join([c for c in cookie_list if c.strip()])
        try:
            save_cookie("NS_COOKIE", all_cookies_new)
            print("所有Cookie已成功保存")
        except Exception as e:
            print(f"保存Cookie变量异常: {e}")
