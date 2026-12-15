# -*- coding: utf-8 -*-
import re, sys, shutil, os, subprocess, json, zipfile
# Использование: fill_blank.py [opts.json] — ключи in_number,in_date,to_org,to_person,address,body_file,
#   executor_full,executor_phone,blank,line,sz,space_after,gap
# Без opts — значения по умолчанию из .env (SED_EXECUTOR_FULL/PHONE) + тестовый пример Авроры.
# Бланк: opts["blank"] или templates/blank-mincifr.docx рядом со скриптом (распаковывается в x/).
_opts = {}
_i = 1
while _i < len(sys.argv) and sys.argv[_i].endswith(".json"):
    _opts = json.load(open(sys.argv[_i], encoding="utf8")); _i += 1
LINE = str(_opts.get("line", sys.argv[_i] if _i < len(sys.argv) else "360")); _i += 0 if "line" in _opts else 1
SZ = str(_opts.get("sz", sys.argv[_i] if _i < len(sys.argv) else "28")); _i += 0 if "sz" in _opts else 1
SPACE_AFTER = str(_opts.get("space_after", sys.argv[_i] if _i < len(sys.argv) else "0")); _i += 0 if "space_after" in _opts else 1
GAP = str(_opts.get("gap", sys.argv[_i] if _i < len(sys.argv) else "120"))
base = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, base)
from sed_config import SED_EXECUTOR_FULL as _DEF_EXE_FULL, SED_EXECUTOR_PHONE as _DEF_EXE_PHONE, require
_DEF_EXE_FULL = require("SED_EXECUTOR_FULL (opts.executor_full или .env)", _opts.get("executor_full", _DEF_EXE_FULL))
_DEF_EXE_PHONE = require("SED_EXECUTOR_PHONE (opts.executor_phone или .env)", _opts.get("executor_phone", _DEF_EXE_PHONE))
EXECUTOR_FULL = _opts.get("executor_full", _DEF_EXE_FULL)
EXECUTOR_PHONE = _opts.get("executor_phone", _DEF_EXE_PHONE)
# бланк: opts.blank / templates/blank-mincifr.docx -> распаковать в x/ (если x/ уже есть — как раньше)
_blank = _opts.get("blank") or os.path.join(base, "..", "templates", "blank-mincifr.docx")
src = os.path.join(base, "x")
if not os.path.isdir(src) and os.path.isfile(_blank):
    os.makedirs(src, exist_ok=True)
    zipfile.ZipFile(_blank).extractall(src)
dst = os.path.join(base, "y")
if os.path.exists(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)
p = os.path.join(dst, "word/document.xml")
t = open(p, encoding="utf8").read()

def rep1(old, new):
    global t
    assert t.count(old) == 1, (old, t.count(old))
    t = t.replace(old, new)

# На номер / дата
rep1("<w:t>____________</w:t>", "<w:t>%s</w:t>" % require("opts.in_number", _opts.get("in_number")))
rep1("<w:t>__________</w:t></w:r>", "<w:t>%s</w:t></w:r>" % require("opts.in_date", _opts.get("in_date")))
rep1('<w:r w:rsidR="00445444"><w:rPr><w:noProof /><w:sz w:val="28" /><w:szCs w:val="28" /></w:rPr><w:t>__</w:t></w:r>', "")
rep1('<w:r w:rsidRPr="00C436B3"><w:rPr><w:noProof /><w:sz w:val="28" /><w:szCs w:val="28" /></w:rPr><w:t>_____</w:t></w:r>', "")
# Куда / Кому
rep1("<w:t>Куда</w:t>", "<w:t>%s</w:t>" % require("opts.to_org", _opts.get("to_org")))
rep1("<w:t>Кому</w:t>", "<w:t>%s</w:t>" % require("opts.to_person", _opts.get("to_person")))
# Обращение
rep1("<w:t>Уважаем________________!</w:t>", "<w:t>%s</w:t>" % require("opts.address", _opts.get("address")))

paras = [l.strip() for l in open(os.path.join(base, _opts.get("body_file","paras_short.txt")),encoding="utf8") if l.strip()]
def para(txt):
    return ('<w:p><w:pPr><w:spacing w:after="%s" w:line="%s" w:lineRule="auto" /><w:ind w:firstLine="709" /><w:jc w:val="both" />'
            '<w:rPr><w:sz w:val="%s" /><w:szCs w:val="%s" /></w:rPr></w:pPr><w:r><w:rPr><w:sz w:val="%s" /><w:szCs w:val="%s" /></w:rPr>'
            '<w:t>%s</w:t></w:r></w:p>') % (SPACE_AFTER, LINE, SZ, SZ, SZ, SZ, txt)
new = "".join(para(x) for x in paras)
m = re.search(r'<w:p w14:paraId="30919779".*?</w:p>', t, re.S)
assert m and "Текст письма" in m.group(0)
t = t[:m.start()] + new + t[m.end():]
# ужать пустые абзацы-отступы бланка (чтобы всё вошло на одну страницу)
t = t.replace('<w:spacing w:after="360" /><w:jc w:val="both" />', '<w:spacing w:after="0" /><w:jc w:val="both" />')
t = t.replace('<w:spacing w:after="720" /><w:jc w:val="both" />', '<w:spacing w:after="120" /><w:jc w:val="both" />')
for pid in ("3091977B", "30919782", "30919770", "40FD4DE5"):
    m2 = re.search(r'<w:p w14:paraId="%s"[^>]*><w:pPr><w:jc w:val="both" />(<w:rPr>.*?</w:rPr>)?</w:pPr></w:p>' % pid, t, re.S)
    if m2:
        t = t[:m2.start()] + t[m2.end():]
        print("removed empty", pid)
t = t.replace('<w:spacing w:before="360" /><w:ind w:right="4960" />', '<w:spacing w:before="120" w:after="120" /><w:ind w:right="0" />')
t = t.replace('<w:spacing w:before="360" /><w:ind w:right="5102" />', '<w:spacing w:before="0" /><w:ind w:right="5102" />')
for pid in ("30919771", "402AE145", "30919775", "30919776", "30919777", "3091977A"):
    m3 = re.search(r'<w:p w14:paraId="%s"[^>]*>.*?</w:p>' % pid, t, re.S)
    if not m3: 
        print("nf", pid); continue
    blk = m3.group(0)
    assert "<w:r>" not in blk and "<w:r " not in blk, pid
    nb = re.sub(r'<w:spacing [^>]*/>', '', blk)
    nb = nb.replace("<w:pPr>", '<w:pPr><w:spacing w:before="0" w:after="0" w:line="%s" w:lineRule="exact" />' % GAP, 1)
    t = t.replace(blk, nb)
t = t.replace('<w:trHeight w:val="2250" />', '<w:trHeight w:val="1900" />')

# исполнитель и телефон в одну строку (ФИО/телефон — из opts или .env; в бланке ищем текущее ФИО)
m4=re.search(r'<w:p w14:paraId="30919784"[^>]*>.*?</w:p>', t, re.S)
_ph_blank=''.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', m4.group(0))) if m4 else ""
if m4: t=t.replace(m4.group(0), "")
# в шаблоне ФИО может быть любым: находим <w:t>ФИО</w:t> перед удалённым абзацем телефона — простой способ:
# заменяем первое вхождение полного ФИО из бланка (regex: три слова заглавных подряд как <w:t>...</w:t>)
_mname = re.search(r"<w:t[^>]*>([А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+)</w:t>", t)
_old_full = require("ФИО исполнителя в бланке (не найдено в шаблоне)", _mname.group(1) if _mname else "")
_phone = EXECUTOR_PHONE or _ph_blank
t=t.replace("<w:t>%s</w:t>" % _old_full, '<w:t xml:space="preserve">%s %s</w:t>' % (EXECUTOR_FULL, _phone), 1)
# меньше отступ между «На … от …» и адресатом
m5=re.search(r'<w:p w14:paraId="3091976E"[^>]*>.*?</w:p>', t, re.S)
b5=m5.group(0); assert "<w:r>" not in b5
nb5=re.sub(r'<w:spacing [^>]*/>','',b5)
nb5=nb5.replace("<w:pPr>",'<w:pPr><w:spacing w:before="0" w:after="0" w:line="120" w:lineRule="exact" />',1) if "<w:pPr>" in nb5 else re.sub(r'(<w:p [^>]*>)', r'\1<w:pPr><w:spacing w:before="0" w:after="0" w:line="120" w:lineRule="exact" /></w:pPr>', nb5, 1)
t=t.replace(b5,nb5)
open(p, "w", encoding="utf8").write(t)
out = os.path.join(base, "filled.docx")
if os.path.exists(out):
    os.remove(out)
subprocess.check_call("cd '%s' && zip -q -X -r '%s' '[Content_Types].xml' _rels docProps word customXml 2>/dev/null || cd '%s' && zip -q -X -r '%s' .", shell=True) if False else None
subprocess.check_call("cd '%s' && zip -q -X -r '%s' ." % (dst, out), shell=True)
print("ok", out)
