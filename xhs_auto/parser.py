from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from PIL import Image

from .config import Settings
from .models import NoteData
from .privacy import display_path

USER_AGENT = "Mozilla/5.0"
INITIAL_STATE_RE = re.compile(r"window\.__INITIAL_STATE__=(.*?)</script>", re.S)


def _docs_url(api_url: str) -> str:
    parsed = urlparse(api_url)
    return f"{parsed.scheme}://{parsed.netloc}/docs"


def _parser_api_available(settings: Settings) -> bool:
    try:
        requests.get(_docs_url(settings.parser_api), timeout=2).raise_for_status()
        return True
    except requests.RequestException:
        return False


def ensure_parser_api(settings: Settings) -> subprocess.Popen[str] | None:
    """Optionally start the legacy-compatible parser fallback.

    The public-page SSR parser is built into this repository, so an external
    parser service is no longer required. If a compatible fallback directory is
    explicitly configured, it may still be auto-started.
    """
    if _parser_api_available(settings):
        print("✅ 可选外部解析服务已在线；必要时可作为备用。", flush=True)
        return None

    if settings.parser_dir is None:
        print("✅ 使用项目内置公开页面解析器；未配置外部备用解析服务。", flush=True)
        return None
    if not settings.parser_dir.is_dir():
        raise FileNotFoundError("配置的备用解析服务目录不存在。")

    print("▶️ 可选备用解析服务未运行，正在当前终端中启动...", flush=True)
    process = subprocess.Popen(
        [settings.parser_python, "main.py", "api"],
        cwd=settings.parser_dir,
        text=True,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError("备用解析服务启动失败。")
        if _parser_api_available(settings):
            return process
        time.sleep(1)
    process.terminate()
    raise TimeoutError("等待备用解析服务启动超时。")


def _resolve_public_page(note_url: str) -> tuple[str, str]:
    response = requests.get(
        note_url,
        allow_redirects=True,
        timeout=30,
        headers={"User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    return response.url, response.text


def _load_initial_state(html: str) -> dict:
    match = INITIAL_STATE_RE.search(html)
    if not match:
        raise RuntimeError("公开页面中没有找到可解析的初始数据。")
    raw = match.group(1).strip().rstrip(";")
    # Xiaohongshu currently emits JavaScript `undefined` in several fields,
    # while the rest of the payload is JSON-compatible.
    raw = re.sub(r"(?<![\w\"'])\bundefined\b", "null", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("公开页面初始数据格式发生变化。") from exc


def _find_note_candidates(value, path: str = "root") -> list[tuple[str, dict]]:
    found: list[tuple[str, dict]] = []
    if isinstance(value, dict):
        image_list = value.get("imageList")
        if isinstance(image_list, list) and image_list and value.get("noteId"):
            found.append((path, value))
        for key, item in value.items():
            found.extend(_find_note_candidates(item, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_find_note_candidates(item, f"{path}[{index}]"))
    return found


def _pick_note_payload(state: dict, resolved_url: str) -> dict:
    candidates = _find_note_candidates(state)
    if not candidates:
        raise RuntimeError("公开页面中没有找到图文笔记数据。")
    match = re.search(r"/item/([0-9a-fA-F]+)", resolved_url)
    wanted_id = match.group(1) if match else ""
    if wanted_id:
        for _, candidate in candidates:
            if str(candidate.get("noteId") or "") == wanted_id:
                return candidate
    return candidates[0][1]


def _image_url(image: dict) -> str:
    candidates: list[str] = []
    for key in ("urlDefault", "url", "urlPre"):
        value = str(image.get(key) or "").strip()
        if value:
            candidates.append(value)
    for item in image.get("infoList") or []:
        if not isinstance(item, dict):
            continue
        value = str(item.get("url") or "").strip()
        if not value:
            continue
        if str(item.get("imageScene") or "") == "WB_DFT":
            candidates.insert(0, value)
        else:
            candidates.append(value)
    if not candidates:
        return ""
    url = candidates[0]
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    return url


def _native_note_data(note_url: str) -> dict:
    resolved_url, html = _resolve_public_page(note_url)
    state = _load_initial_state(html)
    note = _pick_note_payload(state, resolved_url)
    images = [_image_url(item) for item in note.get("imageList") or [] if isinstance(item, dict)]
    images = [item for item in images if item]
    if not images:
        raise RuntimeError("公开页面笔记数据中没有找到图片。")
    tags = []
    for item in note.get("tagList") or []:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            if name:
                tags.append(name)
    return {
        "note_id": str(note.get("noteId") or ""),
        "title": str(note.get("title") or "").strip(),
        "description": str(note.get("desc") or "").strip(),
        "tags": tags,
        "image_urls": images,
    }


def _browser_note_data(note_url: str, settings: Settings) -> dict:
    """Read the note through the already logged-in automation browser.

    Xiaohongshu redirects every anonymous request (requests and headless
    Chrome alike) to its login wall, so the SSR parser cannot see the note
    payload. Attaching to the user's own Chrome via CDP reuses its session.
    """
    from .browser import connect_local_chrome, wait_until

    driver = connect_local_chrome(settings)
    previous = list(driver.window_handles)
    target = driver.execute_cdp_cmd("Target.createTarget", {"url": note_url, "background": True})
    target_id = str(target.get("targetId") or "")
    created = [handle for handle in driver.window_handles if handle not in previous]
    handle = target_id if target_id in driver.window_handles else (created[-1] if created else "")
    if not handle:
        raise RuntimeError("无法在自动化浏览器中打开笔记页面。")
    try:
        driver.switch_to.window(handle)

        note_id_match = re.search(r"/(?:explore|discovery/item)/([0-9a-fA-F]+)", note_url)
        wanted_id = note_id_match.group(1) if note_id_match else ""

        def note_payload() -> dict | None:
            # Never stringify the whole __INITIAL_STATE__: it holds Vue reactive
            # proxies whose nesting depth overflows the stack. Walk it inside
            # the page and return only the flat fields this pipeline needs.
            raw = driver.execute_script(
                """
                const wanted = arguments[0] || '';
                const safe = v => { try { return String(v == null ? '' : v); } catch (e) { return ''; } };
                const grab = n => {
                  const images = [];
                  const list = (n && n.imageList) || [];
                  for (let i = 0; i < list.length; i++) {
                    const item = list[i] || {};
                    const out = {};
                    try {
                      if (item.urlDefault) out.urlDefault = safe(item.urlDefault);
                      if (item.url) out.url = safe(item.url);
                      if (item.urlPre) out.urlPre = safe(item.urlPre);
                      if (Array.isArray(item.infoList)) {
                        out.infoList = item.infoList
                          .filter(x => x && x.url)
                          .map(x => ({ url: safe(x.url), imageScene: safe(x.imageScene) }));
                      }
                    } catch (e) {}
                    images.push(out);
                  }
                  return {
                    noteId: safe(n && n.noteId),
                    title: safe(n && n.title),
                    desc: safe(n && n.desc),
                    tagList: Array.isArray(n && n.tagList)
                      ? n.tagList.map(t => ({ name: safe(t && t.name) })) : [],
                    imageList: images
                  };
                };
                let note = null;
                try {
                  const detail = window.__INITIAL_STATE__ && window.__INITIAL_STATE__.note
                    && window.__INITIAL_STATE__.note.noteDetailMap;
                  if (wanted && detail && detail[wanted] && detail[wanted].note) {
                    note = detail[wanted].note;
                  }
                } catch (e) {}
                if (!note) {
                  const seen = new WeakSet();
                  const find = (obj, depth) => {
                    if (!obj || typeof obj !== 'object' || depth > 12) return null;
                    if (seen.has(obj)) return null;
                    seen.add(obj);
                    if (Array.isArray(obj.imageList) && obj.imageList.length
                        && (obj.noteId || obj.title || obj.desc)) return obj;
                    let keys = [];
                    try { keys = Object.keys(obj); } catch (e) { return null; }
                    for (let i = 0; i < keys.length; i++) {
                      let v = null;
                      try { v = obj[keys[i]]; } catch (e) { continue; }
                      if (v && typeof v === 'object') {
                        const hit = find(v, depth + 1);
                        if (hit) return hit;
                      }
                    }
                    return null;
                  };
                  try { note = find(window.__INITIAL_STATE__ || {}, 0); } catch (e) { note = null; }
                }
                if (!note) return '';
                try { return JSON.stringify(grab(note)); } catch (e) { return ''; }
                """,
                wanted_id,
            )
            raw = str(raw or "").strip()
            if not raw:
                return None
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                return None
            if not payload.get("imageList"):
                return None
            return payload

        note = wait_until(
            note_payload,
            45,
            "等待笔记页面初始数据超时；请确认该浏览器已登录小红书且链接未失效。",
            1.0,
        )
        images = [_image_url(item) for item in note.get("imageList") or [] if isinstance(item, dict)]
        images = [item for item in images if item]
        if not images:
            images = _dom_image_urls(driver)
        if not images:
            raise RuntimeError("浏览器页面里没有找到笔记图片。")
        tags = []
        for item in note.get("tagList") or []:
            if isinstance(item, dict):
                name = str(item.get("name") or "").strip()
                if name:
                    tags.append(name)
        return {
            "note_id": str(note.get("noteId") or ""),
            "title": str(note.get("title") or "").strip(),
            "description": str(note.get("desc") or "").strip(),
            "tags": tags,
            "image_urls": images,
        }
    finally:
        try:
            driver.close()
        except Exception:
            pass
        alive = driver.window_handles
        for candidate in previous:
            if candidate in alive:
                try:
                    driver.switch_to.window(candidate)
                    break
                except Exception:
                    continue


def _dom_image_urls(driver) -> list[str]:
    """Last resort: pull image src straight out of the rendered slider."""
    selectors = (
        ".media-container img",
        ".swiper-slide img",
        "#noteContainer img",
        "img.note-slider-img",
    )
    urls: list[str] = []
    for selector in selectors:
        found = driver.execute_script(
            """
            const sel=arguments[0];
            return Array.from(document.querySelectorAll(sel))
              .map(i=>i.currentSrc||i.src||i.getAttribute('src')||'')
              .filter(u=>u&&u.startsWith('http'));
            """,
            selector,
        ) or []
        for item in found:
            value = str(item).strip()
            if value.startswith("http://"):
                value = "https://" + value[len("http://"):]
            if value not in urls:
                urls.append(value)
        if urls:
            break
    return urls


def _external_note_data(note_url: str, settings: Settings, max_images: int) -> dict:
    if not _parser_api_available(settings):
        raise RuntimeError("外部备用解析服务不可用。")
    resolved = requests.get(
        note_url,
        allow_redirects=True,
        timeout=30,
        headers={"User-Agent": USER_AGENT},
    ).url
    request_payload: dict[str, object] = {"url": resolved, "download": False, "skip": False}
    if max_images > 0:
        request_payload["index"] = list(range(1, max_images + 1))
    response = requests.post(settings.parser_api, json=request_payload, timeout=180)
    response.raise_for_status()
    payload = response.json()
    data = payload.get("data") or {}
    image_urls = [str(item) for item in (data.get("下载地址") or []) if str(item).strip()]
    if not data or not image_urls:
        raise RuntimeError(f"备用解析失败：{payload.get('message') or '没有返回可用素材'}")
    return {
        "note_id": str(data.get("作品ID") or ""),
        "title": str(data.get("作品标题") or "").strip(),
        "description": str(data.get("作品描述") or "").strip(),
        "tags": [part.strip().strip("#") for part in str(data.get("作品标签") or "").split() if part.strip()],
        "image_urls": image_urls,
    }


def _download_source(url: str, target: Path) -> Path:
    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT, "Referer": "https://www.xiaohongshu.com/"},
        timeout=120,
    )
    response.raise_for_status()
    temp = target.with_suffix(".download")
    temp.write_bytes(response.content)

    content_type = (response.headers.get("Content-Type") or "").lower()
    header = response.content[:16]
    is_video = "video/" in content_type or (len(header) >= 8 and header[4:8] == b"ftyp")
    if is_video:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            temp.unlink(missing_ok=True)
            raise RuntimeError("检测到视频素材，但系统没有找到 ffmpeg。")
        subprocess.run(
            [ffmpeg, "-y", "-ss", "0.5", "-i", str(temp), "-frames:v", "1", "-q:v", "2", str(target)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        temp.unlink(missing_ok=True)
    else:
        temp.replace(target)

    with Image.open(target) as image:
        image.verify()
    return target


def _resolve_note_data(note_url: str, settings: Settings, max_images: int) -> tuple[dict, str]:
    """Try the SSR parser, then the logged-in browser, then an external service."""
    failures: list[str] = []
    try:
        return _native_note_data(note_url), "项目内置公开页面解析器"
    except Exception as native_error:
        failures.append(f"内置解析：{native_error}")

    mode = str(getattr(settings, "browser_mode", "bit") or "bit").lower()
    if mode == "cdp" or str(getattr(settings, "chrome_debug", "") or "").strip():
        try:
            return _browser_note_data(note_url, settings), "已登录浏览器解析器"
        except Exception as browser_error:
            failures.append(f"浏览器解析：{browser_error}")

    try:
        return _external_note_data(note_url, settings, max_images), "外部备用解析服务"
    except Exception as fallback_error:
        failures.append(f"备用解析：{fallback_error}")

    raise RuntimeError("笔记解析失败；" + "；".join(failures))


def parse_note(note_url: str, source_dir: Path, settings: Settings, max_images: int = 0) -> NoteData:
    """Parse one public note and download every image in original order.

    max_images=0 means all images. A positive value is only a test/debug cap.
    The built-in SSR parser is tried first; an explicitly configured compatible
    parser service is only used as a fallback.
    """
    source_dir.mkdir(parents=True, exist_ok=True)
    data, source = _resolve_note_data(note_url, settings, max_images)
    print(f"✅ 已使用{source}。", flush=True)

    image_urls = [str(item) for item in data.get("image_urls") or [] if str(item).strip()]
    selected_urls = image_urls if max_images == 0 else image_urls[:max_images]
    if not selected_urls:
        raise RuntimeError("没有解析到可用图片。")

    source_images: list[Path] = []
    for index, image_url in enumerate(selected_urls, 1):
        target = source_dir / f"source_image_{index:02d}.jpg"
        try:
            source_images.append(_download_source(image_url, target))
        except Exception as exc:
            raise RuntimeError(f"第 {index} 张原图下载失败，已停止以避免生成不完整草稿：{exc}") from exc

    if len(source_images) != len(selected_urls):
        raise RuntimeError(
            f"原图下载数量不完整：解析到 {len(selected_urls)} 张，实际下载 {len(source_images)} 张。"
        )

    note = NoteData(
        note_id=str(data.get("note_id") or ""),
        title=str(data.get("title") or "").strip(),
        description=str(data.get("description") or "").strip(),
        tags=[str(item).strip().strip("#") for item in data.get("tags") or [] if str(item).strip()],
        source_images=source_images,
    )
    (source_dir / "note.json").write_text(
        json.dumps(note.public_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"✅ 笔记解析完成：{len(source_images)} 张素材，保存到 {display_path(source_dir)}", flush=True)
    return note
