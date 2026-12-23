from __future__ import annotations

import re
import time
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
)
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from .browser import wait_until
from .models import MAX_TAGS, RewriteData

XHS_IMAGE_PUBLISH_URL = "https://creator.xiaohongshu.com/publish/publish?from=menu&target=image"


def _paste_text(driver: webdriver.Chrome, text: str, wait_seconds: float = 0.5) -> None:
    driver.execute_cdp_cmd("Input.insertText", {"text": str(text or "")})
    time.sleep(wait_seconds)


def _send_key(driver: webdriver.Chrome, key, wait_seconds: float = 0.4) -> None:
    ActionChains(driver).send_keys(key).perform()
    time.sleep(wait_seconds)


def _clear_input(driver: webdriver.Chrome, element) -> None:
    driver.execute_script(
        """
        const el=arguments[0]; el.focus();
        if(typeof el.value==='string'){
          const proto=el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
          const setter=Object.getOwnPropertyDescriptor(proto,'value')?.set;
          if(setter) setter.call(el,''); else el.value='';
        }else{ el.innerHTML=''; }
        el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'deleteContentBackward'}));
        el.dispatchEvent(new Event('change',{bubbles:true}));
        """,
        element,
    )


def _dismiss_guide_overlays(driver: webdriver.Chrome) -> None:
    """Close Xiaohongshu's floating coach-mark / tooltip layers that block inputs."""
    try:
        ActionChains(driver).send_keys(Keys.ESCAPE).perform()
    except Exception:
        pass
    try:
        driver.execute_script(
            """
            const marks = document.querySelectorAll(
              'img[src*="imageTooltip"],[class*="imageTooltip"],[class*="guideMask"],[class*="guide-mask"],[class*="coachMark"]'
            );
            marks.forEach(el => {
              let node = el;
              for (let i = 0; i < 3; i++) {
                if (!node || !node.parentElement) break;
                const cs = getComputedStyle(node);
                if (cs.position === 'fixed' || cs.position === 'absolute') { node.remove(); return; }
                node = node.parentElement;
              }
              el.remove();
            });
            """
        )
    except Exception:
        pass


def _set_input_value_js(driver: webdriver.Chrome, element, value: str) -> bool:
    """Fallback for Vue-controlled inputs when a normal click is intercepted."""
    try:
        driver.execute_script(
            """
            const el = arguments[0];
            const text = String(arguments[1] || '');
            const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
            const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
            el.focus();
            if (setter) setter.call(el, text); else el.value = text;
            el.dispatchEvent(new InputEvent('input', {bubbles: true}));
            el.dispatchEvent(new Event('change', {bubbles: true}));
            return el.value === text;
            """,
            element,
            value,
        )
    except Exception:
        return False
    time.sleep(0.8)
    return True


def open_publish_page(driver: webdriver.Chrome) -> str:
    previous = set(driver.window_handles)
    target = driver.execute_cdp_cmd(
        "Target.createTarget", {"url": XHS_IMAGE_PUBLISH_URL, "background": True}
    )
    target_id = str(target.get("targetId") or "")
    created = [handle for handle in driver.window_handles if handle not in previous]
    handle = target_id if target_id in driver.window_handles else (created[-1] if created else "")
    if not handle:
        raise RuntimeError("无法创建小红书创作中心标签页。")
    driver.switch_to.window(handle)

    def ready() -> bool:
        body = driver.find_element(By.TAG_NAME, "body").text
        url = driver.current_url or ""
        if "登录" in body and "creator.xiaohongshu.com" in url and "上传" not in body:
            return False
        return "上传图片" in body or "上传图文" in body or "发布笔记" in body

    wait_until(ready, 60, "等待小红书图文发布页超时；请确认当前浏览器已登录创作中心。", 1.0)
    print("✅ 小红书图文发布页已打开。", flush=True)
    return handle


def _find_file_input(driver: webdriver.Chrome):
    def find():
        inputs = driver.find_elements(By.CSS_SELECTOR, 'input[type="file"]')
        for element in inputs:
            accept = (element.get_attribute("accept") or "").lower()
            if not accept or "image" in accept or "jpg" in accept or "png" in accept:
                return element
        return inputs[0] if inputs else None

    return wait_until(find, 30, "没有找到图片上传输入框。", 1.0)


def upload_images(driver: webdriver.Chrome, images: list[Path]) -> None:
    paths = [Path(path).expanduser().resolve() for path in images]
    if not paths or any(not path.is_file() for path in paths):
        raise FileNotFoundError("待上传图片不存在。")
    _find_file_input(driver)
    document = driver.execute_cdp_cmd("DOM.getDocument", {"depth": -1, "pierce": True})
    root_id = int(document["root"]["nodeId"])
    nodes = driver.execute_cdp_cmd(
        "DOM.querySelectorAll", {"nodeId": root_id, "selector": "input[type='file']"}
    ).get("nodeIds") or []
    if not nodes:
        raise RuntimeError("没有找到可由 CDP 控制的图片上传输入框。")
    driver.execute_cdp_cmd(
        "DOM.setFileInputFiles",
        {"nodeId": int(nodes[-1]), "files": [str(path) for path in paths]},
    )

    expected = len(paths)

    def uploaded() -> bool:
        body = driver.find_element(By.TAG_NAME, "body").text
        if "上传失败" in body:
            raise RuntimeError("小红书页面提示图片上传失败。")
        state = driver.execute_script(
            """
            const visible=el=>{const r=el.getBoundingClientRect(); const s=getComputedStyle(el);
              return r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden';};
            const imgs=Array.from(document.querySelectorAll('img')).filter(img=>visible(img)&&
              ((img.src||'').startsWith('blob:')||(img.src||'').startsWith('data:image/')||
               /xhscdn|sns-img|ci.xiaohongshu/i.test(img.src||'')));
            return imgs.length;
            """
        )
        return int(state or 0) >= expected and "上传中" not in body and "处理中" not in body

    wait_until(uploaded, 240, "等待小红书图片上传处理完成超时。", 2.0)
    print(f"✅ 已上传 {expected} 张图片。", flush=True)


def _find_title_input(driver: webdriver.Chrome):
    def find():
        for element in driver.find_elements(By.CSS_SELECTOR, "input,textarea"):
            try:
                if not element.is_displayed():
                    continue
                placeholder = element.get_attribute("placeholder") or ""
                maxlength = element.get_attribute("maxlength") or ""
                if "标题" in placeholder or maxlength in {"20", "30", "50"}:
                    return element
            except Exception:
                continue
        return None

    return wait_until(find, 30, "没有找到标题输入框。", 1.0)


def fill_title(driver: webdriver.Chrome, title: str) -> None:
    title = str(title or "").strip()[:20]
    if not title:
        raise ValueError("标题为空。")
    for attempt in range(1, 4):
        element = _find_title_input(driver)
        _dismiss_guide_overlays(driver)
        try:
            element.click()
            _clear_input(driver, element)
            _paste_text(driver, title, 0.8)
            if (element.get_attribute("value") or "").strip():
                print("✅ 标题填写完成。", flush=True)
                return
            raise ElementClickInterceptedException("标题输入没有生效。")
        except ElementClickInterceptedException:
            print("⚠️ 标题输入框被浮层挡住，改用直接写入。", flush=True)
            if _set_input_value_js(driver, element, title):
                print("✅ 标题填写完成。", flush=True)
                return
            if attempt >= 3:
                raise
            time.sleep(1)
        except StaleElementReferenceException:
            if attempt >= 3:
                raise
            time.sleep(1)


def _find_content_input(driver: webdriver.Chrome):
    def find():
        selectors = (
            '[contenteditable="true"][role="textbox"]',
            '.tiptap.ProseMirror',
            '.ProseMirror[contenteditable="true"]',
            'textarea[placeholder*="正文"]',
            'textarea[placeholder*="说点什么"]',
            'textarea',
        )
        for selector in selectors:
            for element in driver.find_elements(By.CSS_SELECTOR, selector):
                try:
                    if not element.is_displayed():
                        continue
                    placeholder = element.get_attribute("placeholder") or ""
                    rect = element.rect
                    if "标题" in placeholder:
                        continue
                    if selector == "textarea" and rect.get("height", 0) < 70:
                        continue
                    return element
                except Exception:
                    continue
        return None

    return wait_until(find, 30, "没有找到正文输入框。", 1.0)


def _move_caret_to_end(driver: webdriver.Chrome, element) -> None:
    driver.execute_script(
        """
        const el=arguments[0]; el.focus();
        if(typeof el.value==='string'&&typeof el.setSelectionRange==='function'){
          const end=el.value.length; el.setSelectionRange(end,end); return;
        }
        const selection=window.getSelection(); const range=document.createRange();
        range.selectNodeContents(el); range.collapse(false); selection.removeAllRanges(); selection.addRange(range);
        """,
        element,
    )
    time.sleep(0.2)


def _click_topic_suggestion(driver: webdriver.Chrome, editor, topic: str) -> bool:
    return bool(driver.execute_script(
        r"""
        const editor=arguments[0],topic=String(arguments[1]||'').replace(/^#/,'').trim(),wanted='#'+topic;
        const visible=el=>{const r=el.getBoundingClientRect(),s=getComputedStyle(el);
          return r.width>20&&r.height>12&&r.height<100&&s.visibility!=='hidden'&&s.display!=='none';};
        const selectors=['#creator-editor-topic-container .item.is-selected','#creator-editor-topic-container .item',
          '[role="option"]','[role="listbox"] li','[class*="suggest" i] li','[class*="dropdown" i] li'];
        const candidates=Array.from(document.querySelectorAll(selectors.join(','))).filter(el=>!editor.contains(el)&&visible(el))
          .filter(el=>{const text=(el.innerText||el.textContent||'').trim();
            return text===topic||text===wanted||text.startsWith(wanted+' ')||text.startsWith(wanted+'\n');});
        if(!candidates.length)return false; candidates[0].click(); return true;
        """,
        editor,
        topic,
    ))


def _topic_confirmed(driver: webdriver.Chrome, editor, topic: str) -> bool:
    return bool(driver.execute_script(
        r"""
        const editor=arguments[0],topic=String(arguments[1]||'').replace(/^#/,'').trim();
        return Array.from(editor.querySelectorAll('a.tiptap-topic,[data-topic],[class*="topic" i]')).some(el=>{
          const raw=(el.getAttribute('data-topic')||'').trim();
          if(raw){
            try{
              const data=JSON.parse(raw);
              if(String(data?.name||'').trim()===topic) return true;
            }catch(_){
              if(raw.includes(topic)) return true;
            }
          }
          const text=(el.innerText||el.textContent||'').replace('[话题]#','').trim();
          return text==='#'+topic||text===topic;
        });
        """,
        editor,
        topic,
    ))


def fill_content(driver: webdriver.Chrome, body: str, tags: list[str]) -> None:
    editor = _find_content_input(driver)
    _dismiss_guide_overlays(driver)
    try:
        editor.click()
    except ElementClickInterceptedException:
        print("⚠️ 正文输入框被浮层挡住，改用直接聚焦。", flush=True)
        driver.execute_script("arguments[0].focus();", editor)
    _clear_input(driver, editor)
    body = str(body or "").strip()
    if body:
        _paste_text(driver, body, 0.8)
        _move_caret_to_end(driver, editor)
        _send_key(driver, Keys.ENTER, 0.5)

    confirmed = 0
    for raw_topic in tags[:MAX_TAGS]:
        topic = re.sub(r"\s+", "", str(raw_topic or "").strip().strip("#"))
        if not topic:
            continue
        editor = _find_content_input(driver)
        if _topic_confirmed(driver, editor, topic):
            confirmed += 1
            print(f"✅ 话题已存在：#{topic}", flush=True)
            continue

        success = False
        for _ in range(2):
            editor = _find_content_input(driver)
            _move_caret_to_end(driver, editor)
            _paste_text(driver, f"#{topic}", 0.8)
            time.sleep(1.2)
            if _click_topic_suggestion(driver, editor, topic):
                time.sleep(0.8)
            else:
                _send_key(driver, Keys.ARROW_DOWN, 0.2)
                _send_key(driver, Keys.ENTER, 0.6)
            editor = _find_content_input(driver)
            if _topic_confirmed(driver, editor, topic):
                success = True
                break
            _send_key(driver, Keys.ESCAPE, 0.2)
            _send_key(driver, Keys.BACKSPACE, 0.2)
        if success:
            confirmed += 1
            _send_key(driver, Keys.SPACE, 0.2)
            print(f"✅ 话题已确认：#{topic}", flush=True)
        else:
            print(f"⚠️ 话题未能确认，已跳过：#{topic}", flush=True)

    if tags and confirmed == 0:
        raise RuntimeError("所有话题都未能确认成创作中心话题节点。")
    print("✅ 正文与话题填写完成。", flush=True)


def _matching_local_draft(
    driver: webdriver.Chrome,
    title: str,
    body: str,
    tags: list[str],
    image_count: int,
) -> dict | None:
    expected_tags = [str(item).strip().strip("#") for item in tags[:MAX_TAGS] if str(item).strip()]
    # The editor rewrites blank lines as "\n\t" when it stores the draft, so compare
    # with all whitespace removed instead of doing a strict substring match.
    body_probe = re.sub(r"\s+", "", str(body or ""))[:40]
    result = driver.execute_async_script(
        """
        const [title,body,tags,imageCount,done]=arguments;
        const req=indexedDB.open('draft-database-v1');
        req.onerror=()=>done(null);
        req.onsuccess=()=>{
          const db=req.result;
          if(!Array.from(db.objectStoreNames).includes('image-draft')){done(null);return;}
          const tx=db.transaction('image-draft','readonly');
          const all=tx.objectStore('image-draft').getAll();
          all.onerror=()=>done(null);
          all.onsuccess=()=>{
            const items=(all.result||[]).slice().reverse();
            for(const item of items){
              const store=item?.content?.draftStore||{};
              const hash=Array.isArray(store.hashTag)?store.hashTag:[];
              const names=hash.map(x=>String(x?.name||'').trim()).filter(Boolean);
              const desc=String(store.desc||'').replace(/\\s+/g,'');
              const imgs=Array.isArray(store.imgList)?store.imgList:[];
              const bodyOk=!body||desc.includes(String(body));
              const tagsOk=tags.every(tag=>names.includes(tag));
              if(String(store.title||'').trim()===String(title||'').trim() && bodyOk &&
                 imgs.length===Number(imageCount||0) && names.length<=10 && tagsOk){
                done({draftId:String(item.draftId||''),timeStamp:Number(item.timeStamp||0),
                  imageCount:imgs.length,tagCount:names.length});
                return;
              }
            }
            done(null);
          };
        };
        """,
        str(title or "").strip(),
        body_probe,
        expected_tags,
        int(image_count),
    )
    return result if isinstance(result, dict) else None


def _open_draft_box(driver: webdriver.Chrome) -> bool:
    """Open the draft drawer so the local draft database is actually mounted.

    The creator-center publish page does not initialise `draft-database-v1` until
    the draft drawer is opened once, so reading IndexedDB too early returns an
    empty database even when the draft was saved.
    """
    try:
        for element in driver.find_elements(By.XPATH, "//*[contains(text(),'草稿箱')]"):
            try:
                if element.is_displayed():
                    element.click()
                    time.sleep(3)
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def confirm_existing_local_draft(
    driver: webdriver.Chrome,
    images: list[Path],
    rewritten: RewriteData,
) -> bool:
    for handle in reversed(driver.window_handles):
        try:
            driver.switch_to.window(handle)
            if "creator.xiaohongshu.com" not in (driver.current_url or ""):
                continue
            found = _matching_local_draft(
                driver,
                rewritten.title,
                rewritten.body,
                rewritten.tags,
                len(images),
            )
            if not found:
                if _open_draft_box(driver):
                    found = _matching_local_draft(
                        driver,
                        rewritten.title,
                        rewritten.body,
                        rewritten.tags,
                        len(images),
                    )
            if found:
                print(
                    f"✅ 已确认电脑本地草稿：{found['imageCount']} 张图片，{found['tagCount']} 个话题；未执行发布。",
                    flush=True,
                )
                return True
        except Exception:
            continue
    return False


def click_save_draft(
    driver: webdriver.Chrome,
    images: list[Path],
    rewritten: RewriteData,
) -> bool:
    driver.execute_script("window.scrollTo(0,document.body.scrollHeight);")
    time.sleep(1)

    def click_stash_leave() -> bool:
        for host in driver.find_elements(By.CSS_SELECTOR, "xhs-publish-btn"):
            try:
                if str(host.get_attribute("save-text") or "").strip() != "暂存离开":
                    continue
                root = host.shadow_root
                for button in root.find_elements(By.CSS_SELECTOR, "button,[role='button']"):
                    if str(button.text or "").strip() != "暂存离开":
                        continue
                    if not button.is_displayed() or not button.is_enabled():
                        continue
                    button.click()
                    return True
            except Exception:
                continue

        return bool(driver.execute_script(
            """
            const visible=el=>{const r=el.getBoundingClientRect(),s=getComputedStyle(el);
              return r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden';};
            const clean=el=>(el.innerText||el.textContent||'').replace(/\\s+/g,'').trim();
            const labels=Array.from(document.querySelectorAll('button,[role="button"],div,span'))
              .filter(visible).filter(el=>clean(el)==='暂存离开');
            if(!labels.length)return false;
            const label=labels[labels.length-1];
            const target=label.closest('button,[role="button"],[class*="btn" i],[class*="button" i]')||label;
            if(clean(target).includes('发布'))return false;
            target.click();
            return true;
            """
        ))

    clicked = False
    deadline = time.time() + 15
    while time.time() < deadline and not clicked:
        clicked = click_stash_leave()
        if not clicked:
            time.sleep(1)

    if not clicked:
        found = _matching_local_draft(
            driver,
            rewritten.title,
            rewritten.body,
            rewritten.tags,
            len(images),
        )
        if found:
            print(
                f"⚠️ 页面未找到“暂存离开”，已用本地草稿记录兜底确认：{found['imageCount']} 张图片，{found['tagCount']} 个话题；未执行发布。",
                flush=True,
            )
            return True
        raise RuntimeError("页面未找到“暂存离开”，本地草稿库也没有匹配记录。")

    print("✅ 已点击“暂存离开”。", flush=True)
    time.sleep(1)

    confirmed = bool(driver.execute_script(
        """
        const visible=el=>{const r=el.getBoundingClientRect(),s=getComputedStyle(el);
          return r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden';};
        const clean=el=>(el.innerText||el.textContent||'').replace(/\\s+/g,'').trim();
        const wanted=['确认离开','暂存并离开','保存草稿并离开','保存并离开','确定'];
        const candidates=Array.from(document.querySelectorAll('button,[role="button"],div,span'))
          .filter(visible).filter(el=>wanted.includes(clean(el))&&!clean(el).includes('发布'));
        if(!candidates.length)return false;
        const label=candidates[candidates.length-1];
        const target=label.closest('button,[role="button"],[class*="btn" i],[class*="button" i]')||label;
        if(clean(target).includes('发布'))return false;
        target.click();
        return true;
        """
    ))
    if confirmed:
        print("✅ 已确认暂存离开。", flush=True)
        time.sleep(1)

    deadline = time.time() + 30
    while time.time() < deadline:
        found = _matching_local_draft(
            driver,
            rewritten.title,
            rewritten.body,
            rewritten.tags,
            len(images),
        )
        if found:
            print(
                f"✅ 草稿保存校验成功：{found['imageCount']} 张图片，{found['tagCount']} 个话题；未执行发布。",
                flush=True,
            )
            return True
        time.sleep(1)

    print("⚠️ 已点击“暂存离开”，但没有在草稿库中找到匹配记录。", flush=True)
    return False


def save_draft(driver: webdriver.Chrome, images: list[Path], rewritten: RewriteData) -> bool:
    open_publish_page(driver)
    upload_images(driver, images)
    fill_title(driver, rewritten.title)
    fill_content(driver, rewritten.body, rewritten.tags)
    return click_save_draft(driver, images, rewritten)
