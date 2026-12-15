#!/usr/bin/env python3
"""Вкладка «Ссылки» СЭД (EOS) и чтение связанных документов в обход прав на элемент.

Работает через тот же вызов, что и интерфейс: commonservicejs.asmx/GetItems
с RunAsAdmin=true и Source=2 (EDb). Запуск ВСЕГДА с env -u HTTPS_PROXY -u HTTP_PROXY.

  sed_links.py links <DocUniqueId>                       — ссылки документа
  sed_links.py doc <WebId> <ListId> <ItemId>             — все поля документа
  sed_links.py files <WebId> <DocFileFolder>             — файлы (папка /DocsNN/Site/DocFile/<группа>/<ItemId>)
  sed_links.py get <WebUrl> <WebId> <FileUniqueId> <out> — скачать файл

WebId/ListId/ItemId берутся из RefUrl ссылки (Transfer.ashx?...WebId=..&ListId=..&ItemId=..).
Папку файлов: FileDirRef документа вида /DocsNN/Site/Lists/DocRecord/... → /DocsNN/Site/DocFile/<DocGroupLink.ID>/<ItemId>,
ListId библиотеки «Файлы документа» — через /_api/web/lists этого веба (список читается).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sed_tasks as st  # noqa: E402

SITE = '84ddafa0-031f-409e-9b1d-d96f91351621'
HOST = 'https://sed.admsakhalin.ru'
BASE = HOST + '/Docs11/Internal11-02'  # любой веб, где есть доступ к asmx
RM_WEB = 'b8a052d5-77f6-40e9-b7c0-68f6f70ff30e'
RM_DOCLINK_LIST = '0f284a7f-1808-4792-b435-a63ec67b8ed1'
F_DOCUNIQUEID = '2e5d08ce-ba26-4ffa-968d-0cc2fa6966e4'


def _guid(g):
    g = g.replace('-', '').lower()
    return f'{g[:8]}-{g[8:12]}-{g[12:16]}-{g[16:20]}-{g[20:]}' if len(g) == 32 else g


def get_items(web_id, list_id, query, view_fields=None, source=2, row_limit=300, s=None):
    s = s or st._requests_session()
    d = s.post(BASE + '/_api/contextinfo', headers={'Accept': 'application/json;odata=verbose'},
               timeout=15).json()['d']['GetContextWebInformation']['FormDigestValue']
    p = {'Query': query, 'SiteID': SITE, 'WebID': _guid(web_id), 'ListID': _guid(list_id),
         'EDbLoadOptions': 2, 'Source': source, 'LCID': 1049, 'RowLimit': row_limit,
         'RunAsAdmin': True, 'NoCache': True, 'EItemDataFormat': 'Object',
         'CrossQuery': 'AllSites', 'ExpandUserField': True}
    if view_fields:
        p['ViewFields'] = view_fields
    r = s.post(BASE + '/_layouts/15/eos/commonservicejs.asmx/GetItems', data=json.dumps({'param': p}),
               headers={'Content-Type': 'application/json; charset=utf-8', 'X-RequestDigest': d,
                        'Accept': 'application/json'}, timeout=30)
    r.raise_for_status()
    return r.json()['d']


def links(doc_uid):
    q = (f"<Where><Eq><FieldRef ID='{F_DOCUNIQUEID}' /><Value Type='Guid'>{doc_uid}</Value></Eq></Where>")
    return get_items(RM_WEB, RM_DOCLINK_LIST, q, ['Created', 'Author', 'ObjectTypeId', 'RefCategoryId',
                                                   'RefTypeId', 'RefUrl', 'Comments', 'DocUniqueId'])


def doc(web_id, list_id, item_id):
    q = f"<Where><Eq><FieldRef Name='ID' /><Value Type='Counter'>{int(item_id)}</Value></Eq></Where>"
    return get_items(web_id, list_id, q, row_limit=5)


def files(web_id, list_id, folder):
    q = (f"<Where><BeginsWith><FieldRef Name='FileDirRef' /><Value Type='Text'>{folder}</Value>"
         f"</BeginsWith></Where>")
    return get_items(web_id, list_id, q, ['FileLeafRef', 'FileRef', 'Modified', 'File_x0020_Size'])


def download(web_url, web_id, file_uid, out):
    s = st._requests_session()
    u = (f"{web_url.rstrip('/')}/_layouts/15/eos/fileloader.ashx/doc?SiteId={SITE}"
         f"&WebId={_guid(web_id)}&Guid={file_uid}&AsAdmin=1")
    r = s.get(u, timeout=60)
    r.raise_for_status()
    open(out, 'wb').write(r.content)
    return len(r.content)


def main(a):
    if a[:1] == ['links']:
        for x in links(a[1]):
            ref = x.get('RefUrl') or {}
            au = (x.get('Author') or [{}])[0].get('Value')
            print(f"{ref.get('Text')} | {x.get('Comments')} | {au}\n    {ref.get('Url')}")
    elif a[:1] == ['doc']:
        for x in doc(a[1], a[2], a[3]):
            for k, v in x.items():
                if v not in (None, '', [], {}):
                    print(k, ':', json.dumps(v, ensure_ascii=False)[:300])
    elif a[:1] == ['files']:
        print(json.dumps(files(a[1], a[2], a[3]), ensure_ascii=False, indent=1))
    elif a[:1] == ['get']:
        print(download(a[1], a[2], a[3], a[4]), 'байт')
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
