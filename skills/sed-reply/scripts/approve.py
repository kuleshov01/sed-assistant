"""Согласование проекта в СЭД: этап1 (SED_APPROVE_STAGE1 из .env, "Фамилия|подсказка" через запятую)
-> этап2 (SED_APPROVE_STAGE2). --send отправляет. Без --send — сухой прогон + скриншот."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sed-api", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sed_tasks as st
from sed_config import SED_APPROVE_STAGE1, SED_APPROVE_STAGE2, SED_APPROVE_DAYS, SED_APPROVE_LOCK, require
SED_APPROVE_STAGE1 = require("SED_APPROVE_STAGE1", SED_APPROVE_STAGE1,
                             'формат "Фамилия|подсказка,Фамилия|подсказка"')
SED_APPROVE_STAGE2 = require("SED_APPROVE_STAGE2", SED_APPROVE_STAGE2)
from playwright.sync_api import sync_playwright
SEND="--send" in sys.argv
U=sys.argv[1] if len(sys.argv)>1 and sys.argv[1].startswith("http") else "https://sed.admsakhalin.ru/Docs35/Draft35/Lists/ProjectRecord/DispForm.aspx?ID=39931"
STAGE1=[(p.split("|")[0].strip(), (p.split("|")[1].strip() if "|" in p else None)) for p in SED_APPROVE_STAGE1.split(",") if p.strip()]
def pick(pg,fr,idx,name,opt=None):
    inp=fr.locator("[id$=ctl0%d_EditorUsers_DivInput]"%idx).first
    inp.click(); inp.press_sequentially(name,delay=80); pg.wait_for_timeout(1500); inp.press("Enter"); pg.wait_for_timeout(3000)
    if opt: fr.get_by_text(opt,exact=False).locator("visible=true").first.click(); pg.wait_for_timeout(1500)
with sync_playwright() as p:
    b=p.chromium.launch(args=["--no-proxy-server"])
    c=b.new_context(http_credentials={"username":st.USER,"password":st.PASS},viewport={"width":1500,"height":1500})
    pg=c.new_page(); pg.goto(U,wait_until="load",timeout=120000); pg.wait_for_timeout(3000)
    pg.get_by_text("Процессы",exact=False).locator("visible=true").first.click(); pg.wait_for_timeout(1200)
    pg.get_by_text("Согласование",exact=False).locator("visible=true").first.click()
    fr=None
    for _ in range(40):
        fr=next((f for f in pg.frames if "IsDlg=1" in f.url),None)
        if fr and fr.locator("[id$=EditorUsers_DivInput]").count(): break
        pg.wait_for_timeout(1000)
    pg.wait_for_timeout(1500)
    for name,opt in STAGE1: pick(pg,fr,1,name,opt)
    fr.locator("[id$=ctl01_TextDue]").first.fill(SED_APPROVE_DAYS)
    fr.get_by_text("Основные параметры этапа").first.click(); pg.wait_for_timeout(1000)
    if SED_APPROVE_LOCK=="parallel":
        fr.get_by_label("одновременно",exact=False).first.check()
    else:
        fr.get_by_label("каждому участнику по очереди",exact=False).first.check()
    pg.wait_for_timeout(500)
    fr.locator("[id$=ctl01_ButtonAddItem]").first.click(); pg.wait_for_timeout(6000)
    pick(pg,fr,2,SED_APPROVE_STAGE2)
    print("sequential:",fr.locator("[id$=ctl01_RadioWorkflowType_0]").is_checked(),"parallel:",fr.locator("[id$=ctl01_RadioWorkflowType_1]").is_checked())
    pg.screenshot(path="final_dlg.png")
    if SEND:
        fr.locator("[id$=StartWorkflow]").first.click(); pg.wait_for_timeout(8000)
        pg.screenshot(path="sent.png"); print("SENT")
    else: print("DRY")
    b.close()
