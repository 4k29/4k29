from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    for name in ['calibration','pilot']:
        html=Path(name+'.html').read_text()
        t=b.new_page(viewport={'width':380,'height':780},offline=True)
        t.set_default_timeout(4000)
        t.set_content(html)
        print(name,t.locator('#count').inner_text())
        t.fill('#rid','R002')
        for s in t.locator('#fields select').all():s.select_option('?')
        assert t.locator('#count').inner_text().startswith('1 ')
        with t.expect_download() as file:t.click('#save')
        data=file.value.path().read_bytes()
        t=b.new_page(offline=True)
        t.set_content(html)
        t.set_input_files('#file',dict(name='test.json',mimeType='application/json',buffer=data))
        t.wait_for_function("document.getElementById('index').value==='1'",timeout=4000)
        t.click('#prev')
        assert t.input_value('#score')=='?'
        print('offline import/export OK')
    b.close()
