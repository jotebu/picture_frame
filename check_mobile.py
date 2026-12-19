"""Browser-only CSS regression check. No running Pi or dashboard credentials needed."""
from pathlib import Path
import re

from playwright.sync_api import sync_playwright


web = Path("web")
html = re.sub(r'<script .*?</script>|<link [^>]+>', '', (web / "index.html").read_text())
css = (web / "style.css").read_text() + "\n" + (web / "logo.css").read_text()


def check(page, name, width):
    dimensions = page.evaluate("""() => {
        const root = document.documentElement
        return [root.clientWidth, root.scrollWidth,
                ...Array.from(document.querySelectorAll('header,main,.surface,#login,#gallery'))
                  .filter(el => el.offsetWidth).map(el => el.getBoundingClientRect().right)]
    }""")
    assert dimensions[0] == width and max(dimensions) <= width + 1, (name, width, dimensions)


def check_playback_toggle(page, width):
    assert page.locator("#morePlayback summary").evaluate("""el =>
        Math.abs(el.offsetWidth - el.parentElement.clientWidth) <= 1 &&
        el.scrollHeight <= el.clientHeight + 1 &&
        el.scrollWidth <= el.clientWidth + 1
    """), ("playback toggle", width)


with sync_playwright() as pw:
    for engine in (pw.chromium, pw.webkit):
        browser = engine.launch()
        for width in (320, 360, 375, 390, 430, 844, 986, 1280):
            page = browser.new_page(viewport={"width": width, "height": 390 if width == 844 else 844},
                                    is_mobile=True, has_touch=True)
            page.set_content(html)
            page.add_style_tag(content=css)
            page.focus("#username")
            assert page.eval_on_selector("#username", "el => parseFloat(getComputedStyle(el).fontSize)") >= 16
            check(page, "login", width)
            page.evaluate("""() => {
                document.querySelector('#login').hidden = true
                document.querySelector('main').hidden = false
                for (const id of ['account','panel','logout']) document.getElementById(id).hidden = false
                document.getElementById('gallery').innerHTML = '<article><img><button class="mobileTile"></button></article>'.repeat(10)
                const select = document.getElementById('folderSelect')
                select.hidden = false
                select.add(new Option('Bärengruppe mit einem langen Namen', 'test'))
                document.getElementById('count').textContent = '135 Medien'
                document.getElementById('groupEdit').hidden = false
                document.getElementById('groupList').innerHTML = '<div class="groupRow"><img><strong>Schmetterlingsgruppe</strong><button>Bearbeiten</button><button>Löschen</button></div>'
                document.getElementById('remoteServer').textContent = 'a'.repeat(90)
            }""")
            for section in ("library", "settings", "branding", "collections", "network", "members", "system", "protocol"):
                page.evaluate("""id => {
                    const library = id === 'library'
                    for (const el of document.querySelectorAll('main .surface')) el.hidden = el.id !== id
                    document.querySelector('#categories').hidden = library
                    document.querySelector('#homeButton').hidden = library
                    document.querySelector('#gear').hidden = !library
                    document.querySelector('#pageTitle').textContent = library ? 'Mediathek' : 'Einstellungen'
                }""", section)
                check(page, section, width)
                if section == "protocol":
                    page.evaluate("""() => {
                        const li=document.createElement('li')
                        li.innerHTML='<time>12:34:56</time><span>'+ 'A'.repeat(160) +
                          '<small>Ankündigungen</small></span><strong>Übersprungen</strong>'
                        document.getElementById('logEntries').append(li)
                    }""")
                if section == "library":
                    picker = page.locator("#folderSelect").bounding_box()
                    icon = page.locator("#refresh").bounding_box()
                    assert picker and icon and picker["x"]+picker["width"] <= icon["x"]+1
                    assert abs(picker["y"]-icon["y"]) <= 3
                    assert page.locator("#gallery").bounding_box()["y"] >= icon["y"]+icon["height"]-1
                else:
                    assert page.locator("#settingsPage").is_visible() == (width <= 960)
                    if section == "settings":
                        assert page.locator("#rotation").is_visible()
                        assert not page.locator("#fit").is_visible()
                        assert page.locator("#eventTitle").is_visible()
                        check_playback_toggle(page, width)
                        page.locator("#morePlayback summary").click()
                        check_playback_toggle(page, width)
                        assert page.locator("#fit").is_visible()
                        check(page, "playback expanded", width)
                    if section == "network":
                        scan = page.locator("#scan").bounding_box()
                        wlan = page.locator("#visibleNetworks").bounding_box()
                        assert scan["width"] >= 44 and scan["x"] >= wlan["x"] + wlan["width"] - 1
                        assert abs(scan["y"] - wlan["y"]) <= 2
                    assert page.evaluate("""id => {
                        const panel = document.getElementById(id)
                        const nav = document.getElementById('settingsPage').offsetWidth ?
                            document.getElementById('settingsPage') : document.getElementById('categories')
                        const before = nav.getBoundingClientRect().top
                        const extra = document.createElement('div')
                        extra.style.height = '2000px'
                        panel.append(extra)
                        panel.scrollTop = 500
                        const ok = panel.scrollTop > 0 && panel.clientHeight > 80 &&
                            panel.scrollWidth <= panel.clientWidth + 1 &&
                            document.documentElement.scrollHeight <= innerHeight + 1 &&
                            nav.getBoundingClientRect().top === before && window.scrollY === 0
                        extra.remove()
                        panel.scrollTop = 0
                        return ok
                    }""", section), (width, section)
            page.close()
        page = browser.new_page()
        page.set_content(html)
        admin = (web / "admin.js").read_text()
        groups = admin[admin.index("let folder="):admin.index("function programFields")]
        logs = admin[admin.index("let logBusy="):admin.index("setInterval(refreshLog")]
        page.evaluate("""async () => {
            const $=id=>document.getElementById(id)
            const token='abc',role='admin', model={folders:{}}, calls=[]
            const api=async(url,method,file)=>{
              calls.push([url,JSON.parse((await file.text()).split(String.fromCharCode(10))[0])])
              return {folder:'fox'}
            }
            const refresh=async()=>{model.folders.fox={name:'Füchse',corner:'br',logo:'1'}}
            """ + groups + logs + """
            $('addGroup').click()
            $('groupName').value='Füchse'
            $('groupName').dispatchEvent(new Event('change'))
            await groupSession.chain
            $('groupPosition').value='bl'
            $('groupPosition').dispatchEvent(new Event('change'))
            await groupSession.chain
            if(calls.length!==2 || calls[0][1].name!=='Füchse' ||
              calls[1][0]!=='/logo?folder=fox&corner=bl') throw Error('autosave')
            logHistory=[{id:1,mode:'Liste',status:'done',plan:[['n','Ankündigungen','Info.pdf',1,3]],
              events:[1,2,3].map(at=>({at,item:'n',duration:1200,kind:'show'}))}]
            drawLog()
            if(!$('logSummary').textContent.includes('Vollständig') ||
              !$('logAudit').textContent.includes('3/3')) throw Error('journal')
            logHistory[0].events.pop()
            drawLog()
            if(!$('logSummary').textContent.includes('Abweichungen')) throw Error('missing notice')
        }""")
        page.close()
        # The local splash must stay up while the server is unavailable.
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        def player(route):
            name = route.request.url.rsplit("/", 1)[-1]
            if name == "state":
                route.fulfill(status=503, body="waiting")
            elif name in ("show.html", "boot.png", "logo.css", "show.js"):
                route.fulfill(path=web / name)
            else:
                route.abort()
        page.route("**/*", player)
        with page.expect_request("**/state"):
            page.goto("http://frame.test/show.html")
        assert page.locator("#boot").is_visible()
        assert page.locator("#boot img").evaluate("img => img.naturalWidth > 0")
        assert page.evaluate("getComputedStyle(document.elementFromPoint(10,10)).cursor") == "none"
        page.route("**/state", lambda route: route.fulfill(json={
            "settings": {"rotation": 0, "order": []}, "images": {}, "videos": {}, "version": "test"
        }))
        page.locator("#boot").wait_for(state="detached", timeout=10000)
        page.close()
        browser.close()
