#!/usr/bin/env python3
"""Al Kifah HQ: publish and update the encrypted site. Token and password are read from files, never printed.
Env: HQ_TOKEN_FILE, HQ_PW_FILE. Repo: ahmadhusseinkifah-crypto/alkifah-hq (branch main).
Commands:
  publish SHELL_DIR APP_DIR DATA_DIR   fresh orphan commit: plain shell + encrypted app + encrypted data (resets history)
  placeholder SHELL_DIR                fresh orphan commit with only the private placeholder page
  put REMOTE_PATH LOCAL_FILE           encrypt LOCAL_FILE to enc/REMOTE_PATH.bin (e.g. data/status.json, files/nafs/x.pdf)
  get REMOTE_PATH OUT_FILE             decrypt enc/REMOTE_PATH.bin
  rm REMOTE_PATH                       delete enc/REMOTE_PATH.bin
  app APP_DIR                          re-encrypt the app (style.css, body.html, app.js)
  putplain REMOTE_PATH LOCAL_FILE      upload an unencrypted public file (shell: index.html, sw.js)
  ls                                   list encrypted paths
"""
import os, sys, json, base64, urllib.request, urllib.error
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
R = 'ahmadhusseinkifah-crypto/alkifah-hq'
TOK = open(os.environ['HQ_TOKEN_FILE']).read().strip()
def api(m, path, body=None):
    req = urllib.request.Request('https://api.github.com' + path, method=m, data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization': 'token ' + TOK, 'Accept': 'application/vnd.github+json', 'User-Agent': 'hq'})
    try:
        r = urllib.request.urlopen(req); return r.status, json.loads(r.read() or b'null')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]
def getmeta():
    s, x = api('GET', '/repos/%s/contents/enc/meta.json' % R)
    if s != 200: return None
    return json.loads(base64.b64decode(x['content']))
def key(meta):
    pw = open(os.environ['HQ_PW_FILE'], 'rb').read().rstrip(b'\r\n')
    return PBKDF2HMAC(hashes.SHA256(), 32, base64.b64decode(meta['salt']), meta['iter']).derive(pw)
def enc(k, data): iv = os.urandom(12); return iv + AESGCM(k).encrypt(iv, data, None)
def dec(k, blob): return AESGCM(k).decrypt(blob[:12], blob[12:], None)
def putfile(path, data, msg='Update'):
    s, ex = api('GET', '/repos/%s/contents/%s' % (R, path))
    b = {'message': msg, 'content': base64.b64encode(data).decode(), 'branch': 'main'}
    if s == 200: b['sha'] = ex['sha']
    s, x = api('PUT', '/repos/%s/contents/%s' % (R, path), b); print(path, s)
    if s >= 300: print(x); sys.exit(1)
def walk(d):
    for root, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(root, f); yield os.path.relpath(p, d), open(p, 'rb').read()
def orphan(files):
    ents = []
    for p, data in files.items():
        s, b = api('POST', '/repos/%s/git/blobs' % R, {'content': base64.b64encode(data).decode(), 'encoding': 'base64'})
        assert s == 201, b
        ents.append({'path': p, 'mode': '100644', 'type': 'blob', 'sha': b['sha']})
    s, t = api('POST', '/repos/%s/git/trees' % R, {'tree': ents}); assert s == 201, t
    s, c = api('POST', '/repos/%s/git/commits' % R, {'message': 'Publish', 'tree': t['sha'], 'parents': []}); assert s == 201, c
    s, u = api('PATCH', '/repos/%s/git/refs/heads/main' % R, {'sha': c['sha'], 'force': True}); print('ref', s); assert s == 200, u
def appblob(k, d):
    a = {'css': open(d + '/style.css').read(), 'body': open(d + '/body.html').read(), 'js': open(d + '/app.js').read()}
    return enc(k, json.dumps(a).encode())
c = sys.argv[1]
if c == 'putplain':
    putfile(sys.argv[2], open(sys.argv[3], 'rb').read()); sys.exit(0)
if c == 'placeholder':
    sh = dict(walk(sys.argv[2])); sh['index.html'] = sh.pop('placeholder.html'); orphan(sh)
elif c == 'publish':
    shell, app, data = sys.argv[2:5]
    meta = {'salt': base64.b64encode(os.urandom(16)).decode(), 'iter': 600000}
    k = key(meta)
    files = {p: d for p, d in walk(shell) if p != 'placeholder.html'}
    files['enc/meta.json'] = json.dumps(meta).encode()
    files['enc/app.bin'] = appblob(k, app)
    for p, d in walk(data): files['enc/' + p + '.bin'] = enc(k, d)
    orphan(files)
else:
    meta = getmeta(); k = key(meta)
    if c == 'put': putfile('enc/%s.bin' % sys.argv[2], enc(k, open(sys.argv[3], 'rb').read()))
    elif c == 'get': open(sys.argv[3], 'wb').write(dec(k, base64.b64decode(api('GET', '/repos/%s/contents/enc/%s.bin' % (R, sys.argv[2]))[1]['content'])))
    elif c == 'app': putfile('enc/app.bin', appblob(k, sys.argv[2]))
    elif c == 'rm':
        s, ex = api('GET', '/repos/%s/contents/enc/%s.bin' % (R, sys.argv[2]))
        print(api('DELETE', '/repos/%s/contents/enc/%s.bin' % (R, sys.argv[2]), {'message': 'Remove', 'sha': ex['sha'], 'branch': 'main'})[0])
    elif c == 'ls':
        s, t = api('GET', '/repos/%s/git/trees/main?recursive=1' % R)
        for e in t['tree']:
            if e['path'].startswith('enc/') and e['type'] == 'blob': print(e['path'])
