"""Согласование проекта в СЭД: этап1 (SED_APPROVE_STAGE1 из .env, "Фамилия|подсказка" через запятую)
-> этап2 (SED_APPROVE_STAGE2). --send отправляет. Без --send — сухой прогон + скриншот."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sed-api", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sed_tasks as st
from sed_config import SED_APPROVE_STAGE1, SED_APPROVE_STAGE2, SED_APPROVE_DAYS, SED_APPROVE_LOCK, require
from playwright.sync_api import sync_playwright
SEND="--send" in sys.argv
U=next((x for x in sys.argv[1:] if x.startswith("http")), "https://sed.admsakhalin.ru/Docs35/Draft35/Lists/ProjectRecord/DispForm.aspx?ID=39931")
# --- сценарий согласования: --scenario <имя> из templates/scenarios/<имя>.json ---
# approval.stages перекрывает SED_APPROVE_*. null в сценарии = маршрут уточнить у пользователя.
STAGES=None
if "--scenario" in sys.argv:
    from scenarios import load_scenario
    _nm = sys.argv[sys.argv.index("--scenario")+1]
    _sc = load_scenario(_nm)
    if _sc is None:
        print(f"Сценарий {_nm!r} не найден"); sys.exit(2)
    _ap = _sc.get("approval")
    if not _ap:
        raise SystemExit(f"Сценарий {_nm!r}: маршрут согласования не задан (approval=null) — уточните участников, сроки и порядок у пользователя")
    STAGES=[]
    for _st in _ap.get("stages", []):
        STAGES.append({"users": [(u.get("surname",""), u.get("hint")) for u in _st.get("users", [])],
                       "lock": _st.get("lock", "sequential"), "days": str(_st.get("days", SED_APPROVE_DAYS))})
    print(f"Сценарий согласования: {_nm} — этапов {len(STAGES)}")
else:
    SED_APPROVE_STAGE1 = require("SED_APPROVE_STAGE1", SED_APPROVE_STAGE1,
                                 'формат "Фамилия|подсказка,Фамилия|подсказка"')
    SED_APPROVE_STAGE2 = require("SED_APPROVE_STAGE2", SED_APPROVE_STAGE2)
STAGE1=[(p.split("|")[0].strip(), (p.split("|")[1].strip() if "|" in p else None)) for p in SED_APPROVE_STAGE1.split(",") if p.strip()] if SED_APPROVE_STAGE1 else []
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
    if STAGES:
        for si, stg in enumerate(STAGES):
            idx = si+1
            for name,opt in stg["users"]: pick(pg,fr,idx,name,opt)
            fr.locator(f"[id$=ctl0{idx}_TextDue]").first.fill(stg["days"])
            fr.get_by_text("Основные параметры этапа").first.click(); pg.wait_for_timeout(1000)
            if stg["lock"]=="parallel":
                fr.get_by_label("одновременно",exact=False).first.check()
            else:
                fr.get_by_label("каждому участнику по очереди",exact=False).first.check()
            pg.wait_for_timeout(500)
            if si < len(STAGES)-1:
                fr.locator(f"[id$=ctl0{idx}_ButtonAddItem]").first.click(); pg.wait_for_timeout(6000)
    else:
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
