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
        !el.textContent.trim() && el.getAttribute('aria-label')==='Weitere Einstellungen' &&
        el.offsetWidth===44 && el.offsetHeight>=44 &&
        Math.abs(el.getBoundingClientRect().left + el.offsetWidth/2 -
          el.parentElement.getBoundingClientRect().left - el.parentElement.clientWidth/2) <= 1 &&
        getComputedStyle(el,'::after').transform!=='none' &&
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
                if section == "settings":
                    panel_width = page.locator("#settings").bounding_box()["width"]
                if section == "collections":
                    assert page.locator("#collections").bounding_box()["width"] == panel_width, width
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
        page.add_style_tag(content=css)
        page.set_viewport_size({"width":320,"height":620})
        groups = admin[admin.index("let folder="):admin.index("function programFields")]
        logs = admin[admin.index("let logBusy="):admin.index("setInterval(refreshLog")]
        page.evaluate("""async () => {
            const $=id=>document.getElementById(id)
            const token='abc',role='admin', model={folders:{}}, calls=[]
            const api=async(url,method,file)=>{
              if(!method) return new Blob(['<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"><circle cx="16" cy="16" r="15"/></svg>'],{type:'image/svg+xml'})
              calls.push([url,JSON.parse((await file.text()).split(String.fromCharCode(10))[0])])
              return {folder:'fox'}
            }
            const refresh=async()=>{model.folders.fox={name:'Füchse',corner:'br',logo:calls.at(-1)[1].removeLogo?null:'1'}}
            """ + groups + logs + """
            $('eventAlpha').value='72'
            $('eventAlpha').dispatchEvent(new Event('input'))
            if($('eventAlphaValue').textContent!=='72 %') throw Error('event slider')
            $('addGroup').click()
            if(!$('groupDialog').open || !$('groupPreview').hidden || !$('groupRemove').hidden) throw Error('new group')
            $('groupName').value='Füchse'
            $('groupName').dispatchEvent(new Event('change'))
            await groupSession.chain
            $('groupPosition').value='bl'
            $('groupPosition').dispatchEvent(new Event('change'))
            await groupSession.chain
            if(calls.length!==2 || calls[0][1].name!=='Füchse' ||
              calls[1][0]!=='/logo?folder=fox&corner=bl') throw Error('autosave')
            cancelGroup()
            editGroup('fox')
            await Promise.resolve()
            await $('groupPreview').decode()
            const box=$('groupDialog')
            if(!box.open || box.scrollWidth>box.clientWidth+1 || !$('groupPreview').naturalWidth ||
               $('groupChange').title!=='Bild ändern' || $('groupRemove').hidden) throw Error('group artwork')
            const originalConfirm=window.confirm
            window.confirm=()=>false
            $('groupRemove').click()
            if(calls.length!==2 || $('groupPreview').hidden) throw Error('cancel removal')
            window.confirm=()=>true
            $('groupRemove').click()
            window.confirm=originalConfirm
            await groupSession.chain
            if(!calls[2][1].removeLogo || !$('groupPreview').hidden || $('groupPickLabel').hidden) throw Error('remove artwork')
            $('cancelGroup').click()
            if(box.open || $('groupPreview').hasAttribute('src')) throw Error('close group')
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
        auto = admin[admin.index("function backgroundControls()"):admin.index("$('openPassword').onclick=")]
        fields = admin[admin.index("let folder="):admin.index("function renderFolders(")]
        page = browser.new_page()
        page.set_content(html)
        page.evaluate("""async () => {
            const $=id=>document.getElementById(id)
            const role='admin',token='test',calls=[]
            const model={settings:{event_background:'#000000',event_name:'Fest',event_position:'bc',
              event_transparency:35,announcement_seconds:20,seconds:10,resolution:'auto',shuffle:false}}
            const api=async(url,method,changes)=>{
              calls.push(changes)
              return changes
            }
            """ + fields + auto + """
            programFields()
            function change(id,value,type='change'){
              $(id).value=value
              $(id).dispatchEvent(new Event(type,{bubbles:true}))
            }
            change('eventColor','#126fa2')
            change('eventTitle','Weih','input')
            change('eventTitle','Weihnachten','input')
            change('eventAlpha','64','input')
            await new Promise(resolve=>setTimeout(resolve,500))
            change('seconds','0','input')
            change('resolution','fhd')
            change('shuffle','true')
            await flushDisplay()
            programFields()
            if(calls.length!==4 || $('eventColor').value!=='#126fa2' || $('eventAlpha').value!=='64' ||
              $('eventTitle').value!=='Weihnachten' || model.settings.seconds!==10 ||
              model.settings.resolution!=='fhd' || model.settings.shuffle!==true ||
              $('settings').querySelector('button')) throw Error('display autosave '+JSON.stringify(calls))
        }""")
        page.close()
        bulk = admin[admin.index("const picks=new Map()"):admin.index("async function refresh(full")]
        render = admin[admin.index("  const order=data.settings.order\n"):admin.index("$('login').onsubmit")]
        button = admin[admin.index("function button("):admin.index("let userStamp")]
        for width in (375,1280):
            page = browser.new_page(viewport={"width":width,"height":850},has_touch=width<600)
            page.set_content(html)
            page.add_style_tag(content=css)
            page.evaluate("""() => {
                const $=id=>document.getElementById(id)
                const folder='event',token='test',role='upload',viewer={open:false}
                const observer={observe(){},disconnect(){}},run=f=>f,refresh=async()=>{}
                const api=async(...args)=>{window.calls.push(args)}
                window.calls=[]
                const data={folder,settings:{order:['a.jpg','b.jpg']},images:{'a.jpg':'1','b.jpg':'2'},videos:{}}
                let stamp=null
                $('login').hidden=true
                document.querySelector('main').hidden=false
                for(const key of ['library','panel','folderSelect','deleteMarked']) $(key).hidden=false
                $('libraryPercent').textContent='10 %'
                """ + button + bulk + "function draw(){" + render + "draw()}")
            check(page, "event gallery", width)
            assert page.locator('#deleteMarked').is_visible()
            assert page.locator('#deleteMarked').evaluate("""button => {
                const style = getComputedStyle(button)
                return button.offsetWidth === 44 && button.offsetHeight === 44 &&
                    button.clientWidth === 30 && button.clientHeight === 30 &&
                    style.backgroundClip === 'padding-box' && button.querySelector('svg')?.clientWidth === 17
            }""")
            assert page.locator('#deleteMarked').bounding_box()['x'] > page.locator('#libraryBar').bounding_box()['x']
            assert page.locator('#gallery article button:not(.mobileTile,.dragHandle)').count()==0
            assert page.locator('#viewerDelete,#viewerMore').count()==0
            assert page.locator('.dragHandle').count()==2
            assert page.locator('.dragHandle').first.evaluate("b=>getComputedStyle(b).touchAction==='none'")
            grip = page.locator('.dragHandle').first if width<600 else page.locator('#gallery img').first
            grip.drag_to(page.locator('#gallery article').last, timeout=5000)
            assert page.evaluate("calls[0][2].order.join()") == "b.jpg,a.jpg"
            for box in page.locator('.pickMedia input').all():
                box.check(timeout=5000)
            page.click('#deleteMarked',timeout=5000)
            assert page.inner_text('#deleteQuestion') == 'Sollen 2 Bilder gelöscht werden?'
            page.click('#cancelMarked')
            assert page.evaluate("calls.length")==1
            page.click('#deleteMarked')
            page.click('#confirmMarked')
            page.wait_for_function("calls.length===3",timeout=5000)
            assert page.evaluate("calls[1].slice(0,2)") == ["/image/a.jpg?folder=event&revision=1","DELETE"]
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
        page.set_viewport_size({"width":1920,"height":1080})
        page.evaluate("""() => {
            const title=document.getElementById('extra')
            for(const [background,rgb] of [[undefined,"0,0,0"],["#126fa2","18,111,162"]]) for(const transparency of [35,0,100]){
                overlay({folder:'event',text:'Sommerfest',corner:'tc',transparency,background})
                const style=getComputedStyle(title)
                const expected=document.createElement('span')
                expected.style.backgroundColor='rgba('+rgb+','+(100-transparency)/100+')'
                document.body.append(expected)
                if(Math.abs(parseFloat(style.fontSize)-29.7)>.1 ||
                   style.backgroundColor!==getComputedStyle(expected).backgroundColor ||
                   style.opacity!=='1') throw Error('event appearance '+style.fontSize+' '+style.backgroundColor)
                expected.remove()
            }
        }""")
        page.close()
        browser.close()
