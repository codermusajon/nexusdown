"""UI regression checks against the isolated 127.0.0.1:8193 test server."""
from pathlib import Path
import io,json,zipfile
from playwright.sync_api import sync_playwright
from PIL import Image

root=Path(__file__).resolve().parents[1]
out=root/'build'/'ui'
out.mkdir(parents=True,exist_ok=True)
origin='http://127.0.0.1:8193'
errors=[]
def record(e):
    errors.append(str(e))
    print(e)
def click(key):
    page.locator('[data-act="'+key+'"]').first.click()
def idle():
    page.locator('#wait').wait_for(state='hidden')
def screenshot(name):
    page.wait_for_timeout(250)
    page.screenshot(path=out/(name+'.png'))
def response(route,data):
    route.fulfill(status=200,content_type='application/json',body=json.dumps(data))
def boot():
    page.goto(origin+'/mobile/ui/')
    page.locator('#server',has_text='USB').wait_for()
    page.locator('#recent').locator('div,button').first.wait_for()
with sync_playwright() as p:
    b=p.chromium.launch()
    page=b.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
    page.set_default_timeout(5500)
    page.on('pageerror',record)
    boot()
    for tab in ['home','music','image','time','person']:
        click('tab-'+tab)
        screenshot(tab)
        for width in [320,360,430]:
            page.set_viewport_size({'width':width,'height':790})
            assert page.evaluate('document.documentElement.scrollWidth')<=width,(tab,width)
        page.set_viewport_size({'width':390,'height':844})
    click('auth:signup')
    page.fill('[name=password]','DemoPass123')
    assert page.locator('#strength').inner_text()=='Kuchli parol'
    click('auth:login');click('reset');click('close')
    click('tab-image')
    data=io.BytesIO()
    Image.new('RGB',(100,120),'purple').save(data,format='PNG')
    page.set_input_files('#pickImages',[dict(name=x+'.png',mimeType='image/png',buffer=data.getvalue()) for x in ['b','a']])
    click('sort')
    assert 'a.png' in page.locator('.filename').first.inner_text()
    click('rot:0');click('next:0')
    click('large:1');click('ccw:1');click('close')
    page.select_option('[data-setting=page_size]','fit')
    page.select_option('[data-setting=output_mode]','zip')
    with page.expect_download(timeout=10000) as d:
        click('convert')
    with zipfile.ZipFile(d.value.path()) as archive:
        assert len(archive.namelist())==2 and archive.read(archive.namelist()[0]).startswith(b'%PDF')
    click('tab-time')
    page.locator('[data-act="recent:0"]').wait_for()
    click('recent:0');click('remove:0');click('do-delete:0');idle()
    click('tab-home')
    page.route('**/mobile/inspect/',lambda r:response(r,dict(title='Mobile <test>',artist='NexusDown',duration='3:20',cover='',
        token='fixture',quota=dict(searches_today=1,max_searches=2),best=1,album=[],audio="https://example.org/a",
        cards=[dict(index=0,kind='video',label='4K',locked=True,ext='mp4'),dict(index=1,kind='video',label='720p',ext='mp4',link='https://example.org/video')])))
    page.fill('#url','https://example.org/movie')
    page.locator('#inspection button[type=submit]').click();idle()
    click('pick:0');click('close');click('pick:1');click('links')
    assert page.locator('#sheet input').input_value()=='https://example.org/video'
    click('close');screenshot('media')
    click('tab-music')
    page.route('**/mobile/search/',lambda route:response(route,dict(results=[dict(title='Audio test',duration=142,uploader='Artist')],quota={})))
    page.fill('#query','Audio test');page.press('#query','Enter')
    page.locator('[data-act="listenSong:0"]').wait_for()
    page.route('**/mobile/recognize/',lambda route:response(route,dict(track=dict(title='Test track',artist='Singer',year='2026'))))
    page.set_input_files('#clip',dict(name='voice.wav',mimeType='audio/wav',buffer=b'test'))
    click('identify')
    page.locator('#identified h2',has_text='Test track').wait_for()
    click('tab-home');click('help');page.locator('#sheet [data-act="settings"]').click();click('reconnect')
    idle()
    page.route('**/mobile/me/',lambda r:response(r,dict(user=dict(name='Demo',email='demo@example.org',is_staff=True,count=1),
        telegram=dict(id='1',name='Demo',admin=True,downloads=1,shazam=1,today=dict(used=0,limit=10)),quota=dict(is_premium=True))))
    page.route('**/api/admin/users/',lambda r:response(r,dict(users=[dict(id=1,name='Demo',email='demo@example.org',search_count_today=1,total_downloads=1)])))
    page.route('**/mobile/bot-admin/',lambda r:response(r,dict(users=[dict(id=1,name='Demo',downloads=1,shazam=0)],stats=dict(users=1))))
    boot()
    click('tab-person');click('admin:web');click('user:0');click('close')
    click('tab-person');click('admin:bot');click('broadcast')
    page.fill('#announcement','Fixture'); click('review');click('close')
    assert not errors,errors
    b.close()
print('PASS: responsive screens, converter download, history, forms, player choices, recognition UI and both admin menus')
