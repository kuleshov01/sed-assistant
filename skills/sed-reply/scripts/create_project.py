#!/usr/bin/env python3
"""Создание проекта исходящего письма в СЭД (черновик, StateId=19 «на редактировании»).

Запуск (СЭД доступен только НАПРЯМУЮ, без прокси):
  env -u HTTPS_PROXY -u HTTP_PROXY python3 -W ignore create_project.py \
      --section mincifr --title "О ..." --addressee "Кому, по письму" \
      --signer "Фамилия:логин" [--annotation "..."] [--send]
  Дефолты --signer/--executor берутся из .env (SED_SIGNER/SED_EXECUTOR); без них — ошибка.
Без --send — сухой прогон (только сводка). Отправлять только после «ок» пользователя.

Сценарий (рекомендуется): --scenario <имя> подставляет раздел/подписанта/исполнителя
из templates/scenarios/<имя>.json (null = .env SED_SIGNER/SED_EXECUTOR или ошибка с подсказкой);
явные --signer/--executor/--section перекрывают сценарий.
"""
import os, sys, json, copy, datetime, argparse, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sed-api", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sed_tasks as st
from sed_config import SED_SIGNER, SED_EXECUTOR, require

SECTIONS = {
    "mincifr": dict(  # проверено: проект создаётся
        base="https://sed.admsakhalin.ru/Docs35/Draft35", group=4374,
        web="c5996392-653c-44c5-818e-cf4c8fca5bbe", list="e28c0a18-ff31-44ba-bf2e-718029b7a4e9",
        folder="/Docs35/Draft35/Lists/ProjectRecord/Исходящая СК Министерство цифрового и технологического развития СО",
        dept="12782;#string;;#Министерство цифрового и технологического развития Сахалинской области", keep_x04=True),
    "crct": dict(  # НЕ РАБОТАЕТ: NullReference, вероятно нужен DepartmentLink ЦРЦТ (ID неизвестен)
        base="https://sed.admsakhalin.ru/Docs42/Draft42", group=4843,
        web="ec75588b-2095-44f8-b8c7-4db37d97e148", list="dc8a8ef4-6b2b-4c21-bd7a-8ed8d61fd8e2",
        folder="/Docs42/Draft42/Lists/ProjectRecord/Исходящая служебная корреспонденция ГКУ СО ЦРЦТ",
        dept="", keep_x04=False),
}
FIELD = {"Executors": "7e37b420-8357-4c38-9be0-7ede20ceb6cb", "SignedBy": "c333ecb3-6273-4e0a-a86a-08f92567f826"}
KEYS = ['IsGroup','Photo','JobTitle','Surname','Initials','Key','DisplayText','IsResolved','Description',
        'EntityType','EntityGroupName','HierarchyIdentifier','EntityData','MultipleMatches','ProviderName','ProviderDisplayName']

ap = argparse.ArgumentParser()
if "--list" in sys.argv:
    from scenarios import list_scenarios, load_scenario, describe
    for _nm, _p in sorted(list_scenarios().items()):
        _d = load_scenario(_nm) or {}
        print(f"{_nm}: {_d.get('description','')}")
    sys.exit(0)
ap.add_argument("--section", default="mincifr", choices=SECTIONS)
ap.add_argument("--title", required=True)
ap.add_argument("--addressee", required=True, help="внешний адресат текстом (AddresseeName)")
ap.add_argument("--annotation", default="")
ap.add_argument("--signer", default=SED_SIGNER, help='поиск:логин; дефолт — SED_SIGNER из .env')
ap.add_argument("--executor", default=SED_EXECUTOR, help='поиск:логин; дефолт — SED_EXECUTOR из .env')
ap.add_argument("--send", action="store_true")
ap.add_argument("--scenario", default="", help="имя сценария из templates/scenarios/ (напр. mincifr-reply, citizen-eks); --list — список")
a = ap.parse_args()
# --- сценарий письма: раздел/подписант/исполнитель из templates/scenarios/<имя>.json ---
_SCEN = None
if a.scenario:
    from scenarios import load_scenario, list_scenarios, describe
    _SCEN = load_scenario(a.scenario)
    if _SCEN is None:
        print(f"Сценарий {a.scenario!r} не найден. Доступны: {', '.join(list_scenarios()) or '(пусто)'}")
        sys.exit(2)
    if _SCEN.get("section") and "--section" not in sys.argv:
        a.section = _SCEN["section"]
    if _SCEN.get("signer") and "--signer" not in sys.argv:
        a.signer = _SCEN["signer"]
    elif not _SCEN.get("signer") and "--signer" not in sys.argv:
        a.signer = ""
    if _SCEN.get("executor") and "--executor" not in sys.argv:
        a.executor = _SCEN["executor"]
    elif not _SCEN.get("executor") and "--executor" not in sys.argv:
        a.executor = ""
    print(describe(_SCEN.get("name", a.scenario), _SCEN))

a.signer = require("--signer (или сценарий)" if _SCEN else "SED_SIGNER/--signer", a.signer, 'формат "Фамилия:логин" подписанта')
a.executor = require("--executor (или сценарий)" if _SCEN else "SED_EXECUTOR/--executor", a.executor, 'формат "Фамилия:логин" исполнителя')
C = SECTIONS[a.section]

s = st._requests_session(); s.trust_env = False   # прокси 127.0.0.1:2081 ломает доступ к СЭД

def user(spec, field):
    key, login = spec.split(":")
    r = s.post(C["base"] + "/_layouts/15/eos/FieldsService.asmx/SearchUsersForField",
        json={"webId": C["web"], "listId": C["list"], "FieldId": FIELD[field], "key": key, "InfoSearch": None,
              "docGroup": C["group"], "userSearchMode": 0, "camlSearch": "", "camlSearchEmpty": ""},
        headers={'Content-Type': 'application/json; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest',
                 'Accept': 'application/json'}, timeout=60)
    e = [x for x in r.json()['d'] if login in x['Description']][0]
    e = {k: e.get(k) for k in KEYS}; e['MultipleMatches'] = []   # без __type и Claim — иначе ошибка SPClaim
    return json.dumps([e], ensure_ascii=False), e["Key"]

signer, signer_name = user(a.signer, "SignedBy")
exe, exe_name = user(a.executor, "Executors")

p = copy.deepcopy(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "payload_submit.json"))))
p["ListId"] = C["list"]; p["FolderUrl"] = C["folder"]
if not C["keep_x04"]:
    p["formValues"] = [f for f in p["formValues"] if not f["FieldName"].startswith("_x04")]
today = datetime.date.today().strftime("%d.%m.%Y")
vals = {"Title": a.title, "Annotation": a.annotation, "ProjectDate": today, "SignedBy": signer, "Executors": exe,
        "DeliverToEos": "", "DepartmentLink": C["dept"], "AddresseeName": a.addressee}
seen = set()
for f in p["formValues"]:
    if f["FieldName"] in vals:
        f["FieldValue"] = vals[f["FieldName"]]; seen.add(f["FieldName"])
for k, v in vals.items():
    if k not in seen:
        p["formValues"].append({"ErrorMessage": "", "FieldName": k, "FieldValue": v, "HasException": False})
ac = p["AdditionalControls"]
cd = json.loads(ac["CreationData"]); cd["GroupId"] = C["group"]; ac["CreationData"] = json.dumps(cd, ensure_ascii=False)
up = json.loads(ac["UrlParams"]); up["RootFolder"] = C["folder"]; ac["UrlParams"] = json.dumps(up, ensure_ascii=False)

print(f"Раздел: {a.section} | Тема: {a.title} | Дата: {today}" + (f" | Сценарий: {_SCEN.get('name', a.scenario)}" if _SCEN else "") + f"\nПодписант: {signer_name}\nИсполнитель: {exe_name}\nАдресат: {a.addressee}")
if not a.send:
    print("DRY-RUN (добавьте --send)"); sys.exit()

H = {'Accept': 'application/json;odata=verbose'}
dg = s.post(C["base"] + "/_api/contextinfo", headers=H, timeout=30).json()['d']['GetContextWebInformation']['FormDigestValue']
r = s.post(C["base"] + "/_layouts/15/eos/SubmitForm.ashx", data={"NameFormContext": json.dumps(p, ensure_ascii=False)},
           headers={'X-RequestDigest': dg, 'X-Requested-With': 'XMLHttpRequest', 'Accept': '*/*',
                    'Origin': 'https://sed.admsakhalin.ru'}, timeout=90)
try:
    j = r.json()
    print("Valid:", j.get("Valid"), "|", j.get("RedirectUrl"))
    print({k: v for k, v in j.items() if k not in ("Values", "RedirectUrl", "Valid")})
    for v in j.get("Values", []) or []:
        if v.get("HasException") or v.get("ErrorMessage"):
            print("ERR FIELD:", v["FieldName"], v.get("ErrorMessage"))
except Exception:
    print(r.status_code, r.text[:800])
