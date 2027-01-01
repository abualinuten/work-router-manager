# -*- coding: utf-8 -*-
"""
مدير راوتر العمل — تطبيق منفصل لراوتر المحل (TP-Link).
يدير شبكة الضيوف فقط: الزبون ياخذ نت فوراً، وينبّهك التطبيق، وأنت تعطيه وقت أو تطلعه.
لا يحذف ولا يطلع أحداً إلا بضغطة منك، ولا يغيّر أجهزة شبكة المحل الرئيسية.
الباسوردات تُحفظ على الهاتف فقط.
"""
from oui_vendors import vendor
import json, os, re, socket, threading, time, traceback
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlencode


VERSION = '1.8'
CFG = os.path.expanduser('~/.config/shopapp.json')

LOCK = threading.Lock()
_RL = {}


def rlock(rid):
    with LOCK:
        return _RL.setdefault(rid, threading.RLock())


SESS = {}
FAIL = {}


# ---------------- الإعدادات (الباسوردات تُحفظ على الهاتف فقط) ----------------
def load_cfg():
    try:
        with open(CFG, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {'passwords': {}}


def save_cfg(c):
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    with open(CFG, 'w', encoding='utf-8') as f:
        json.dump(c, f, ensure_ascii=False)
    try:
        os.chmod(CFG, 0o600)
    except Exception:
        pass


# ---------------- أدوات ----------------
def norm_mac(m):
    m = re.sub(r'[^0-9A-Fa-f]', '', str(m or '')).upper()
    return '-'.join(m[i:i + 2] for i in range(0, 12, 2)) if len(m) == 12 else str(m or '').upper()


def is_random(m):
    m = norm_mac(m)
    return len(m) > 1 and m[1] in '26AE'


AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')


def norm_name(n):
    n = str(n or '').translate(AR_DIGITS).lower()
    n = re.sub(r'[\d\s\-_.]+', '', n)
    return n.replace('ه', 'ة').replace('أ', 'ا').replace('إ', 'ا').replace('ى', 'ي')


def port_open(ip, port, t=1.5):
    try:
        with socket.create_connection((ip, port), timeout=t):
            return True
    except Exception:
        return False


def hosts_for(r):
    # راوتر المحل: فقط ونحن على واي فاي المحل نفسه (بالاسم)، حتى لا يُجرَّب الباسورد على راوتر آخر
    if not shop_here():
        return []
    if port_open(r['lan'], 80):
        return ['http://' + r['lan']]
    raise Unreachable('هاتفك على واي فاي المحل، بس ما يوصل لصفحة الراوتر %s.\n'
                      '• إذا الهاتف متصل بشبكة الضيوف، حوّله للشبكة الرئيسية.\n'
                      '• جرّب تطفي نقطة الاتصال (الهوت سبوت) بالهاتف.\n\n%s' % (r['lan'], net_report(r['lan'])))


class NeedPassword(Exception):
    pass


class Unreachable(Exception):
    pass


class Dropped(Unreachable):
    """كان الراوتر متاحاً ثم انقطع الاتصال به أثناء الطلب (إعادة تطبيق إعدادات أو تقطّع الواي فاي)."""
    pass


_CONN_WORDS = ('NewConnectionError', 'Max retries', 'ConnectionError', 'ConnectTimeout', 'ReadTimeout',
               'timed out', 'Connection aborted', 'Connection reset', 'Connection refused',
               'RemoteDisconnected', 'Network is unreachable', 'No route to host', 'BrokenPipe')


def is_conn_err(e):
    t = type(e).__name__ + ' ' + str(e)
    return isinstance(e, (ConnectionError, TimeoutError, socket.timeout)) or any(w in t for w in _CONN_WORDS)


# أنواع صفحات دخول TP-Link التي تدعم القائمة السوداء وشبكة الضيوف، بنفس ترتيب مكتبة tplinkrouterc6u.
# الـAX53 الجديد يستعمل تشفير SG والقديم الطريقة العادية. نحفظ النوع اللي اشتغل حتى ما نعيد الفحص كل مرة.
CLIENTS = ('TplinkRouterSG', 'TplinkRouterV1_11', 'TplinkRouterAX72', 'TplinkRouter')


def _client_classes():
    import tplinkrouterc6u as T
    out = []
    for n in CLIENTS:
        cls = getattr(T, n, None)
        if cls is None:
            for mod in ('c6u', 'sg', 'ax72'):
                try:
                    m = __import__('tplinkrouterc6u.client.' + mod, fromlist=[n])
                    cls = getattr(m, n, None)
                except Exception:
                    cls = None
                if cls is not None:
                    break
        if cls is not None:
            out.append((n, cls))
    return out


def _wrong_password(e):
    t = str(e).lower()
    return 'login failed' in t or '-5002' in t


def _locked(e):
    t = str(e).lower()
    return 'exceeded' in t or 'attemptsallowed=0' in t or 'max attempts' in t


# بعد أي فشل دخول نوقف المحاولات التلقائية (المراقبة كل 15 ثانية) حتى لا يُقفل الراوتر من كثرة المحاولات.
# ترجع المحاولة لما يضغط «أعد المحاولة» أو يكتب الباسورد من جديد.
LOGIN_FAIL = {}      # rid -> (وقت، رسالة، هل الباسورد خطأ)


def _save_block(v):
    c = load_cfg()
    if v:
        c['login_block'] = list(v)
    else:
        c.pop('login_block', None)
    save_cfg(c)


def login_retry(rid='shop'):
    LOGIN_FAIL.pop(rid, None)
    SESS.pop(rid, None)
    if load_cfg().get('login_block'):
        _save_block(None)


def _probe(h):
    """فحص بلا باسورد: هل الصفحة صفحة TP-Link، وحجم مفتاحها (يدل على نوع التشفير)."""
    import requests
    out = []
    for form in ('keys', 'auth'):
        try:
            r = requests.post('%s/cgi-bin/luci/;stok=/login?form=%s' % (h, form), params={'operation': 'read'},
                              timeout=8, verify=False)
            try:
                d = r.json().get('data') or {}
                k = d.get('password') if form == 'keys' else d.get('key')
                out.append('%s=%d/%s' % (form, r.status_code, len(k[0]) if k else '-'))
            except Exception:
                out.append('%s=%d/ليس JSON' % (form, r.status_code))
        except Exception as e:
            out.append('%s=خطأ %s' % (form, type(e).__name__))
    return '، '.join(out)


def _login(h, pwd, cfg, rid):
    """يرجع (العميل، اسم النوع). يجرّب النوع المحفوظ أولاً، ثم البقية. كل نوع يُجرَّب بدخول حقيقي مرة وحدة،
    ويوقف عند أول رد «باسورد خطأ» حتى لا تكثر المحاولات."""
    classes = _client_classes()
    known = cfg.get('shop_client')
    # إذا عرفنا نوع الراوتر، نجرّب نوعه بس: كل محاولة بنوع غلط تنحسب على الراوتر محاولة فاشلة
    classes = [x for x in classes if x[0] == known] or classes
    tried = []
    for name, cls in classes:
        c = cls(h, pwd, verify_ssl=False, timeout=15)
        if hasattr(c, '_retry_login_on_403'):
            c._retry_login_on_403 = False          # محاولة وحدة لكل نوع
        try:
            c.authorize()
            return c, name
        except Exception as e:
            if is_conn_err(e):
                raise
            msg = str(e).replace('TplinkRouter - ', '').replace('Cannot authorize! ', '')[:140]
            if _wrong_password(e):
                # الراوتر فهم طريقة الدخول هذي (رد عليها برسالته): نثبّتها ولا نجرّب غيرها بعد
                if cfg.get('shop_client') != name:
                    c2 = load_cfg()
                    c2['shop_client'] = name
                    save_cfg(c2)
                if _locked(e):
                    raise NeedPassword('الراوتر قفل الدخول مؤقتاً لأن صارت محاولات دخول فاشلة كثيرة.\n'
                                       'حتى ينفتح: طفّي الراوتر من الكهرباء 10 ثواني وشغّله، أو انتظر ساعة تقريباً.\n'
                                       'بعدها اضغط «أعد المحاولة» مرة وحدة بس.\n\n(%s)' % msg)
                raise NeedPassword('الراوتر رفض الباسورد.\nاكتب باسورد صفحة الراوتر من جديد (مو باسورد الواي فاي).\n\n(%s)' % msg)
            tried.append('• %s: %s' % (name, msg))
    raise Unreachable('ما گدرت أدخل لصفحة راوتر المحل.\n'
                      '• تأكد من باسورد صفحة الراوتر المحلي (مو باسورد الواي فاي).\n'
                      '• إذا تدخل لصفحة الراوتر بإيميل TP-Link ID، التطبيق يحتاج الباسورد المحلي.\n'
                      '• سكّر صفحة الراوتر أو تطبيق Tether إذا فاتحهم.\n\n'
                      'فحص الصفحة: %s\n%s' % (_probe(h), '\n'.join(tried)))


def client_for(r, fresh=False):
    rid = r['id']
    if not fresh and rid in SESS:
        return SESS[rid][0]
    f = LOGIN_FAIL.get(rid) or (tuple(load_cfg().get('login_block') or ()) or None)
    if f:
        raise (NeedPassword if f[2] else Unreachable)(f[1] + '\n\n(التطبيق ما يحاول وحده حتى ما يزيد القفل. اضغط «أعد المحاولة» لما تكون جاهز.)')
    cfg = load_cfg()
    pwd = cfg.get('passwords', {}).get(rid)
    if not pwd:
        raise NeedPassword()
    hosts = hosts_for(r)
    if not hosts:
        raise Unreachable()
    h = hosts[0]
    try:
        c, name = _login(h, pwd, cfg, rid)
    except NeedPassword as e:
        LOGIN_FAIL[rid] = (time.time(), str(e), True)
        _save_block(LOGIN_FAIL[rid])
        FAIL[rid] = FAIL.get(rid, 0) + 1
        raise
    except Unreachable as e:
        if str(e).startswith('ما گدرت أدخل'):
            LOGIN_FAIL[rid] = (time.time(), str(e), False)
            _save_block(LOGIN_FAIL[rid])
        raise
    except Exception as e:
        if is_conn_err(e):
            raise Unreachable('ما گدرت أوصل لراوتر المحل على %s' % h)
        raise
    SESS[rid] = (c, h)
    FAIL[rid] = 0
    LOGIN_FAIL.pop(rid, None)
    if load_cfg().get('login_block'):
        _save_block(None)
    if cfg.get('shop_client') != name:
        cfg = load_cfg()
        cfg['shop_client'] = name
        save_cfg(cfg)
    return c


def call(r, fn):
    """ينفذ أمراً على الراوتر، ويعيد الدخول مرة واحدة إذا انتهت الجلسة.
    إذا انقطع الاتصال أثناء الطلب ننتظر قليلاً ونعيد المحاولة مرتين (الأوامر هنا آمنة للتكرار)."""
    try:
        return fn(client_for(r))
    except (NeedPassword, Unreachable):
        raise
    except Exception as e:
        SESS.pop(r['id'], None)
        if not is_conn_err(e):
            return fn(client_for(r, fresh=True))
    for wait in (2, 4):
        time.sleep(wait)
        try:
            return fn(client_for(r, fresh=True))
        except NeedPassword:
            raise
        except Exception as e:
            SESS.pop(r['id'], None)
            if not (is_conn_err(e) or isinstance(e, Unreachable)):
                raise
    raise Dropped()


def my_ip():
    """عنوان الهاتف في شبكة المحل (لا يُرسل شيئاً)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((shop_router()['lan'], 80))
            return s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        return None


def is_my_phone(r, mac):
    ip = my_ip()
    if not ip:
        return False
    try:
        st = call(r, lambda c: c.get_status())
    except Exception:
        return False
    return any(norm_mac(d.macaddr) == norm_mac(mac) and getattr(d, 'ipaddr', '') == ip for d in st.devices)


TZ_OFF = None


def fmt(t, f):
    if TZ_OFF is None:
        return time.strftime(f, time.localtime(t))
    return time.strftime(f, time.gmtime(t + TZ_OFF))


class Warn(Exception):
    pass


def _wf_read(c, form):
    d = c.request('admin/wireless?form=' + form, 'operation=read')
    return d if isinstance(d, dict) else {}


def _wv(d, form, key):
    v = d.get('%s_%s' % (form, key))
    return d.get(key) if v is None else v


def _on(v):
    return str(v).lower() in ('on', 'true', '1', 'yes')


def _wf_write(c, form, **kw):
    """كتابة حقول محددة فقط بنفس أسماء صفحة الراوتر، مع ترميز صحيح للرموز (& و = و + …)."""
    data = {'operation': 'write'}
    for k, v in kw.items():
        data['%s_%s' % (form, k)] = v
    c.request('admin/wireless?form=' + form, urlencode(data))


def _qr_esc(s):
    return re.sub(r'([\\;,:"])', r'\\\1', str(s))


def wifi_qr_matrix(ssid, psk):
    """مصفوفة رمز QR للاتصال بالواي فاي (الصفحة ترسمها بنفسها)."""
    import qrcode
    txt = 'WIFI:T:WPA;S:%s;P:%s;;' % (_qr_esc(ssid), _qr_esc(psk)) if psk else 'WIFI:T:nopass;S:%s;;' % _qr_esc(ssid)
    q = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(txt)
    q.make(fit=True)
    return [''.join('1' if b else '0' for b in row) for row in q.get_matrix()]


def check_wifi_password(p):
    if not 8 <= len(p) <= 63:
        raise ValueError('الباسورد يجب أن يكون من 8 إلى 63 حرفاً')
    if not all(32 <= ord(ch) < 127 for ch in p):
        raise ValueError('استعمل حروفاً إنجليزية وأرقاماً ورموزاً فقط (بلا حروف عربية)')
    if p != p.strip():
        raise ValueError('لا تبدأ الباسورد أو تنهيه بمسافة')


SHOP = {'ssid': '', 'gw': '', 'net': ''}           # يملؤها التطبيق (جافا): اسم الواي فاي المتصل به الهاتف وعنوان البوابة
SHOP_LOCK = threading.RLock()
SHOP_PC_PORT = 8799
SHOP_TIMES = (30, 60, 120)


def set_wifi_info(ssid, gw='', net=''):
    """يُستدعى من التطبيق كلما تغيّر الواي فاي. بدون إذن الموقع يأتي الاسم فارغاً."""
    s = str(ssid or '').strip()
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1]
    if s in ('<unknown ssid>', '0x'):
        s = ''
    SHOP['ssid'], SHOP['gw'] = s, str(gw or '').strip()
    if net:
        SHOP['net'] = str(net)[:600]


def shop_target():
    """عنوان راوتر المحل (للتطبيق حتى يختار شبكة الواي فاي اللي توصله)."""
    return shop_cfg().get('lan') or SHOP['gw'] or ''


def net_report(lan=''):
    """سطور فحص الشبكة للمستخدم حتى نعرف ليش الراوتر ما يوصل."""
    lines = ['الواي فاي: %s' % (SHOP['ssid'] or 'غير معروف'), 'البوابة: %s' % (SHOP['gw'] or '-')]
    if lan:
        lines.append('عنوان الراوتر المحفوظ: %s' % lan)
    if SHOP['net']:
        lines.append('شبكات الهاتف:\n' + SHOP['net'])
    return '\n'.join(lines)


def shop_cfg():
    return load_cfg().get('shop') or {}


def shop_configured():
    return bool(shop_cfg().get('lan'))


def shop_router():
    c = shop_cfg()
    if not c.get('lan'):
        raise ValueError('راوتر المحل غير مُعدّ بعد')
    return {'id': 'shop', 'name': c.get('name') or 'راوتر المحل', 'lan': c['lan'], 'ssid': c.get('ssid', ''),
            'wan': None, 'site': 'shop'}


def shop_here():
    """نجرّب باسورد المحل فقط ونحن على واي فاي المحل نفسه (بالاسم)، حتى لا يُجرَّب على راوتر البيت
    ولو كان عنوانه مثل عنوان راوتر المحل."""
    c = shop_cfg()
    return bool(c.get('lan') and SHOP['ssid'] and SHOP['ssid'] == c.get('ssid'))


def _shop_data():
    c = load_cfg()
    return c, c.setdefault('shop_sess', {}), c.setdefault('shop_seen', {})


def _guest_nets(c):
    out = []
    for form, band in (('guest_2g', '2.4G'), ('guest_5g', '5G')):
        try:
            d = _wf_read(c, form)
        except Exception:
            continue
        if not d:
            continue
        out.append({'form': form, 'band': band, 'enable': _on(_wv(d, form, 'enable')),
                    'ssid': _wv(d, form, 'ssid') or '', 'psk': _wv(d, form, 'psk_key') or ''})
    return out


def shop_setup(body):
    """أول مرة: يحفظ راوتر المحل (العنوان من البوابة الحالية، والاسم من الواي فاي الحالي) وباسورد صفحته،
    ويقرأ وضع الحماية بدون ما يغيّره. لا يحذف أحداً ولا يغيّر شبكة المحل الرئيسية."""
    pwd = str(body.get('password') or '')
    if not SHOP['ssid']:
        raise ValueError('لم أعرف اسم الواي فاي المتصل به الهاتف.\nاسمح للتطبيق بإذن «الموقع» ثم جرّب، لأن أندرويد لا يعطي اسم الشبكة بدونه.')
    lan = str(body.get('lan') or SHOP['gw'] or '').strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+\.\d+', lan):
        raise ValueError('لم أعرف عنوان الراوتر. اكتبه (مثل 192.168.0.1)')
    if not pwd:
        raise ValueError('اكتب باسورد صفحة الراوتر')
    cfg = load_cfg()
    cfg['shop'] = {'lan': lan, 'ssid': SHOP['ssid'], 'name': str(body.get('name') or 'راوتر المحل').strip()[:40]}
    cfg.setdefault('passwords', {})['shop'] = pwd
    save_cfg(cfg)
    login_retry()
    r = shop_router()
    with rlock('shop'):
        ac = call(r, lambda c: c.get_access_control())
        nets = call(r, _guest_nets)
    lines = ['✔ حُفظ %s (%s) على شبكة «%s».' % (r['name'], lan, SHOP['ssid'])]
    try:
        with rlock('shop'):
            fw = call(r, lambda c: c.get_firmware())
        model = ('%s %s' % (getattr(fw, 'model', '') or '', getattr(fw, 'hardware_version', '') or '')).strip()
        if model:
            lines.append('✔ نوع الراوتر: %s' % model)
    except Exception:
        pass
    # ما نغيّر وضع الحماية أبداً: التطبيق يشتغل على الوضع اللي عندك
    _MODE.update(t=time.time(), v=_mode_of(ac))
    if _MODE['v'] == 'white':
        lines.append('✔ الراوتر باقي على القائمة البيضاء مثل ما هو.\n'
                     'الزبون الجديد يوصلك إشعاره، ويصير عنده نت لما تضغط الوقت (التطبيق يضيفه للقائمة البيضاء باسم «زبون»).')
    elif _MODE['v'] == 'black':
        lines.append('✔ الحماية تعمل بالقائمة السوداء: الزبون عنده نت فوراً، والإطلاع يحجبه.')
    else:
        lines.append('⚠️ الحماية (Access Control) مطفأة بالراوتر، فالحجب ما يشتغل. ما غيّرت شي.')
    g = [n for n in nets if n['enable']]
    if g:
        lines.append('✔ شبكة الضيوف تعمل: «%s».' % g[0]['ssid'])
    else:
        lines.append('⚠️ شبكة الضيوف مطفأة. شغّلها من صفحة الراوتر (الشبكة اللاسلكية ← شبكة الضيوف) ثم افتح «زبائن المحل».')
    return '\n'.join(lines)


_MODE = {'t': 0, 'v': ''}


def _mode_of(ac):
    if not ac.enable:
        return 'off'
    return 'white' if ac.mode == 'whitelist' else 'black'


def shop_mode(r):
    """وضع الحماية بالراوتر (نقرأه كل دقيقتين بس): white / black / off."""
    if time.time() - _MODE['t'] > 120 or not _MODE['v']:
        with rlock('shop'):
            ac = call(r, lambda c: c.get_access_control())
        _MODE.update(t=time.time(), v=_mode_of(ac))
    return _MODE['v']


WL = 'admin/access_control?form=white_list'


def wl_rows(c):
    data = c.request(WL, 'operation=load')
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get('list') or []
    return []


def wl_find(rows, mac):
    mac = norm_mac(mac)
    for i, row in enumerate(rows):
        if norm_mac(row.get('mac')) == mac:
            return i, row
    return None, None


def wl_add(c, mac, name):
    mac = norm_mac(mac)
    if not re.fullmatch(r'([0-9A-F]{2}-){5}[0-9A-F]{2}', mac):
        raise ValueError('عنوان MAC غير صحيح')
    rows = wl_rows(c)
    if wl_find(rows, mac)[1] is not None:
        return
    c.request(WL, urlencode({'operation': 'insert',
                             'new': json.dumps({'name': (name or mac)[:64], 'mac': mac}, ensure_ascii=False),
                             'index': 0}))
    if wl_find(wl_rows(c), mac)[1] is None:
        raise RuntimeError('الراوتر قبل الطلب لكنه ما حفظ الزبون بالقائمة البيضاء (بيها الآن %d جهاز، يمكن امتلأت)'
                           % len(rows))


def wl_remove(c, mac):
    rows = wl_rows(c)
    i, row = wl_find(rows, mac)
    if row is None:
        return
    c.request(WL, urlencode({'operation': 'remove', 'key': row['mac'], 'index': i}))
    if wl_find(wl_rows(c), mac)[1] is not None:
        raise RuntimeError('الراوتر ما حذف الزبون من القائمة البيضاء')


def shop_read():
    """يقرأ زبائن شبكة الضيوف والمحجوبين، ويحدّث الجلسات. يرجع (الحالة، أحداث جديدة للتنبيه)."""
    r = shop_router()
    if not shop_here():
        return {'ok': False, 'away': True, 'name': r['name'], 'ssid': r['ssid'], 'cur_ssid': SHOP['ssid']}, []
    mode = shop_mode(r)
    with rlock('shop'):
        st = call(r, lambda c: c.get_status())
        if mode == 'white':
            wl = {norm_mac(x.get('mac')) for x in call(r, wl_rows)}
            blocked = []
        else:
            wl = set()
            blocked = call(r, lambda c: c.get_blocked_devices())
    bl = {norm_mac(str(b.macaddr)): b.hostname or '' for b in blocked}
    if mode == 'white':
        bl = dict((m, v.get('label', '')) for m, v in (load_cfg().get('shop_refused') or {}).items())
    now = time.time()
    events = []
    guests = []
    with SHOP_LOCK:
        cfg, sess, seen = _shop_data()
        day = time.strftime('%Y-%m-%d', time.localtime())
        cnt = cfg.setdefault('shop_n', {})
        for k in list(cnt):
            if k != day:
                cnt.pop(k)
        live = set()
        for d in st.devices:
            try:
                is_guest = d.type.is_guest_wifi()
            except Exception:
                is_guest = 'guest' in str(getattr(d.type, 'value', d.type))
            if not is_guest:
                continue                      # شبكة المحل الرئيسية لا تُلمس
            mac = norm_mac(d.macaddr)
            if mac in bl:
                continue                      # محجوب نهائياً: لا جلسة ولا تنبيه
            if mode == 'white' and mac in wl and mac not in (cfg.get('shop_wl') or {}):
                continue                      # جهاز مسجّل عندك بالقائمة البيضاء: مو زبون
            live.add(mac)
            s = sess.get(mac)
            if not s:
                cnt[day] = cnt.get(day, 0) + 1
                old = seen.get(mac)
                s = {'label': (old or {}).get('label') or ('زبون %d' % cnt[day]), 'since': int(now), 'until': 0,
                     'back': bool(old), 'last': (old or {}).get('last', 0)}
                sess[mac] = s
                events.append(('new', mac, s))
            s.pop('gone', None)
            if s.get('until') and now >= s['until'] and not s.get('end_note'):
                s['end_note'] = int(now)
                events.append(('end', mac, s))
            v = vendor(mac)
            guests.append({'mac': mac, 'label': s['label'], 'host': d.hostname or '', 'since': s['since'],
                           'until': s.get('until', 0), 'back': s.get('back', False),
                           'allowed': mode != 'white' or mac in wl,
                           'vendor': v, 'random': is_random(mac)})
            seen[mac] = {'label': s['label'], 'last': int(now)}
        for mac, s in list(sess.items()):
            if mac in live:
                continue
            s.setdefault('gone', int(now))
            if now - s['gone'] > 2 * 3600 or mac in bl:
                sess.pop(mac)                 # خرج وطال غيابه: إذا رجع يُعامل كزبون سابق رجع
        if len(seen) > 500:                   # لا يكبر الملف بلا حد
            for mac in sorted(seen, key=lambda m: seen[m].get('last', 0))[:len(seen) - 500]:
                seen.pop(mac)
        save_cfg(cfg)
    guests.sort(key=lambda g: g['since'])
    blist = [{'mac': m, 'label': (seen.get(m) or {}).get('label') or n or m} for m, n in bl.items()]
    return {'ok': True, 'name': r['name'], 'ssid': r['ssid'], 'guests': guests, 'blocked': blist, 'mode': mode,
            'wl_added': len(cfg.get('shop_wl') or {}),
            'guest_on': bool(getattr(st, 'guest_2g_enable', False) or getattr(st, 'guest_5g_enable', False)),
            'last_min': cfg.get('shop_last_min') or 60, 'pc': bool(cfg.get('shop_pc'))}, events


def shop_state():
    return shop_read()[0]


def _ago(t):
    d = max(0, time.time() - (t or 0))
    if d < 3600:
        return 'قبل %d دقيقة' % max(1, d // 60)
    if d < 86400:
        return 'قبل %d ساعة' % (d // 3600)
    return 'قبل %d يوم' % (d // 86400)


def _tm(m):
    return {30: 'نص ساعة', 60: 'ساعة', 120: 'ساعتين'}.get(m, '%d دقيقة' % m)


def shop_poll():
    """يُستدعى كل 15 ثانية من خدمة المراقبة. يرجع تنبيهات زبائن المحل مع أزرارها."""
    if not shop_configured():
        return json.dumps({'notes': [], 'stop': True})
    try:
        stt, events = shop_read()
    except Exception as e:
        return json.dumps({'notes': [], 'error': str(e)[:100]}, ensure_ascii=False)
    notes = []
    last = stt.get('last_min') or 60
    for kind, mac, s in events:
        v = vendor(mac)
        dev = ('%s %s' % ({'p': 'هاتف', 'c': 'حاسبة'}.get((v or {}).get('kind'), 'جهاز'), v['name'])) if v else 'جهاز'
        if kind == 'new':
            first = [last] + [m for m in SHOP_TIMES if m != last]
            acts = [{'label': _tm(m), 'body': {'action': 'shop_time', 'mac': mac, 'minutes': m}} for m in first[:2]]
            acts.append({'label': 'رفض', 'body': {'action': 'shop_remove', 'mac': mac}})
            title = ('🔁 رجع زبون سابق: ' + s['label'] + ' (' + _ago(s.get('last')) + ')') if s.get('back') \
                else ('🆕 زبون جديد: ' + s['label'])
            notes.append({'type': 'shop_new', 'router': 'shop', 'mac': mac, 'title': title,
                          'text': dev + (' — ما عنده نت لحد ما تعطيه وقت.' if _MODE['v'] == 'white'
                                         and mac not in (load_cfg().get('shop_wl') or {})
                                         else ' — النت يعمل عنده الآن. كم تعطيه وقت؟'), 'actions': acts})
        elif kind == 'end':
            acts = [{'label': '+نص ساعة', 'body': {'action': 'shop_time', 'mac': mac, 'minutes': 30, 'extend': True}},
                    {'label': '+ساعة', 'body': {'action': 'shop_time', 'mac': mac, 'minutes': 60, 'extend': True}},
                    {'label': 'إطلاع', 'body': {'action': 'shop_remove', 'mac': mac}}]
            notes.append({'type': 'shop_end', 'router': 'shop', 'mac': mac,
                          'title': '⏰ ' + s['label'] + ' خلص وقته وبعده متصل',
                          'text': 'النت ما زال عنده. مدّد له أو أطلعه.', 'actions': acts})
    return json.dumps({'notes': notes}, ensure_ascii=False)


def shop_time(mac, minutes, extend=False):
    mac, minutes = norm_mac(mac), int(minutes)
    if minutes <= 0 or minutes > 24 * 60:
        raise ValueError('وقت غير صحيح')
    with SHOP_LOCK:
        cfg, sess, seen = _shop_data()
        s = sess.get(mac)
        if not s:
            raise ValueError('هذا الزبون لم يعد متصلاً')
        now = time.time()
        s['until'] = int((max(now, s.get('until') or now) if extend else now) + minutes * 60)
        s.pop('end_note', None)
        if not extend:
            cfg['shop_last_min'] = minutes
        save_cfg(cfg)
        lab = s['label']
    note = ''
    r = shop_router()
    if shop_mode(r) == 'white' and mac not in (load_cfg().get('shop_wl') or {}):
        # القائمة البيضاء: النت يصير عنده لما نضيفه (مرة وحدة، وبعدها التمديد ما يكتب شي)
        with rlock('shop'):
            call(r, lambda c: wl_add(c, mac, lab))
        with SHOP_LOCK:
            cfg = load_cfg()
            cfg.setdefault('shop_wl', {})[mac] = lab
            save_cfg(cfg)
        note = ' وصار عنده نت'
    return ('%s: %s %s، حتى %s' + note) % (lab, 'مُدّد' if extend else 'أُعطي', _tm(minutes), fmt(s['until'], '%H:%M'))


def shop_remove(macs):
    """الإطلاع: حجب نهائي في القائمة السوداء. هذا الوقت الوحيد الذي نكتب فيه على الراوتر."""
    r = shop_router()
    if not shop_here():
        raise Unreachable('لست على واي فاي المحل الآن')
    done, fail = [], []
    with SHOP_LOCK:
        cfg, sess, seen = _shop_data()
        labels = {m: (sess.get(m) or seen.get(m) or {}).get('label') or m for m in macs}
    white = shop_mode(r) == 'white'
    mine = load_cfg().get('shop_wl') or {}
    for mac in macs:
        try:
            if is_my_phone(r, mac):
                raise ValueError('هذا هاتفك')
            if white:
                # القائمة البيضاء: نشيل الزبون منها بس إذا التطبيق هو اللي ضافه، وما نلمس أجهزتك المسجّلة
                with rlock('shop'):
                    on_wl = wl_find(call(r, wl_rows), mac)[1] is not None
                    if on_wl and mac not in mine:
                        raise ValueError('هذا جهاز مسجّل عندك بالقائمة البيضاء، ما أشيله')
                    if on_wl:
                        call(r, lambda c: wl_remove(c, mac))
            else:
                with rlock('shop'):
                    call(r, lambda c: c.block_device(mac, labels[mac]))
            done.append(labels[mac])
        except Exception as e:
            fail.append('%s: %s' % (labels[mac], str(e)[:80]))
    with SHOP_LOCK:
        cfg, sess, seen = _shop_data()
        for mac in macs:
            if labels[mac] in done:
                sess.pop(mac, None)
                seen.setdefault(mac, {})['blocked'] = int(time.time())
                if white:
                    cfg.setdefault('shop_refused', {})[mac] = {'label': labels[mac], 't': int(time.time())}
                    (cfg.get('shop_wl') or {}).pop(mac, None)
        save_cfg(cfg)
    if fail and not done:
        raise ValueError('لم يُحجب:\n' + '\n'.join(fail))
    msg = 'أُطلع وحُجب: ' + '، '.join(done)
    return msg + ('\nلم يُحجب: ' + '، '.join(fail) if fail else '')


def shop_unblock(mac):
    r = shop_router()
    mac = norm_mac(mac)
    cfg = load_cfg()
    if mac in (cfg.get('shop_refused') or {}):
        cfg['shop_refused'].pop(mac)
        save_cfg(cfg)
        if shop_mode(r) == 'white':
            return 'رُفع الحجب. إذا اتصل من جديد يطلع لك إشعار وتعطيه وقت.'
    with rlock('shop'):
        call(r, lambda c: c.unblock_device(mac))
    return 'رُفع الحجب. يقدر يتصل من جديد ويطلع لك إشعار.'


def shop_wl_clean():
    """تنظيف يدوي: يشيل من القائمة البيضاء الزبائن اللي التطبيق ضافهم وهم مو متصلين الآن. أجهزتك ما تنلمس."""
    r = shop_router()
    stt = shop_state()
    if not stt.get('ok'):
        raise Unreachable('لست على واي فاي المحل الآن')
    live = {g['mac'] for g in stt['guests']}
    mine = dict(load_cfg().get('shop_wl') or {})
    gone = [m for m in mine if m not in live]
    done = []
    for mac in gone:
        try:
            with rlock('shop'):
                call(r, lambda c: wl_remove(c, mac))
            done.append(mac)
        except Exception:
            pass
    cfg = load_cfg()
    for mac in done:
        (cfg.get('shop_wl') or {}).pop(mac, None)
    save_cfg(cfg)
    return 'شلت %d زبون قديم من القائمة البيضاء.' % len(done) if done else 'ماكو زبائن قدامى بالقائمة البيضاء'


def shop_end_all():
    stt = shop_state()
    if not stt.get('ok'):
        raise Unreachable('لست على واي فاي المحل الآن')
    macs = [g['mac'] for g in stt['guests']]
    if not macs:
        return 'لا يوجد زبائن متصلون'
    return shop_remove(macs)


def shop_guest(with_qr=True):
    r = shop_router()
    with rlock('shop'):
        nets = call(r, _guest_nets)
    on = [n for n in nets if n['enable'] and n['ssid']]
    if not on:
        raise ValueError('شبكة الضيوف مطفأة في راوتر المحل')
    n = on[0]
    out = {'ssid': n['ssid'], 'psk': n['psk'], 'bands': [x['band'] for x in on if (x['ssid'], x['psk']) == (n['ssid'], n['psk'])],
           'text': ('WIFI:T:WPA;S:%s;P:%s;;' % (_qr_esc(n['ssid']), _qr_esc(n['psk']))) if n['psk'] else 'WIFI:T:nopass;S:%s;;' % _qr_esc(n['ssid'])}
    if with_qr:
        out['qr'] = wifi_qr_matrix(n['ssid'], n['psk'])
    return out


def shop_guest_password(pwd):
    """تبديل باسورد شبكة الضيوف يدوياً: كل الزبائن المتصلين سينقطعون. ثم يُرسل الرمز الجديد للحاسبة."""
    check_wifi_password(pwd)
    r = shop_router()
    with rlock('shop'):
        nets = call(r, _guest_nets)
        on = [n for n in nets if n['enable']]
        if not on:
            raise ValueError('شبكة الضيوف مطفأة')
        for n in on:
            call(r, lambda c: _wf_write(c, n['form'], psk_key=pwd))
        after = call(r, _guest_nets)
    bad = [n['band'] for n in after if n['enable'] and n['psk'] != pwd]
    if bad:
        raise ValueError('الراوتر لم يقبل الباسورد الجديد في: ' + '، '.join(bad))
    with SHOP_LOCK:
        cfg, sess, seen = _shop_data()
        sess.clear()
        save_cfg(cfg)
    msg = '✔ تبدّل باسورد الضيوف، وخرج كل الزبائن المتصلين.'
    try:
        msg += '\n' + shop_pc_push()
    except Exception as e:
        msg += '\n⚠️ لم يصل الرمز الجديد للحاسبة: ' + str(e)[:80]
    return msg


# ---- ربط برنامج الحاسبة ----
def shop_pc_pair(code):
    """الرمز الظاهر على الحاسبة بشكل «50-48213»: آخر رقم من عنوان الحاسبة، ثم رقم سري."""
    m = re.fullmatch(r'\s*(\d{1,3})\s*[-–— ]\s*(\d{4,8})\s*', str(code or '').translate(AR_DIGITS))
    if not m or not 1 <= int(m.group(1)) <= 254:
        raise ValueError('اكتب الرمز كما يظهر على الحاسبة، مثل 50-48213')
    ip = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((shop_router()['lan'], 80))
        ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    if not ip:
        raise Unreachable('لست على واي فاي المحل الآن')
    pc = ip.rsplit('.', 1)[0] + '.' + m.group(1)
    cfg = load_cfg()
    cfg['shop_pc'] = {'ip': pc, 'token': m.group(2)}
    save_cfg(cfg)
    try:
        return '✔ رُبطت الحاسبة (%s).\n%s' % (pc, shop_pc_push())
    except Exception as e:
        cfg = load_cfg()
        cfg.pop('shop_pc', None)
        save_cfg(cfg)
        raise ValueError('لم أصل للحاسبة %s: %s\nتأكد أن البرنامج يعمل عليها، وأنك سمحت له في جدار الحماية على «الشبكات الخاصة».' % (pc, str(e)[:80]))


def shop_pc_push():
    pc = load_cfg().get('shop_pc')
    if not pc:
        raise ValueError('الحاسبة غير مربوطة')
    g = shop_guest(with_qr=False)
    import http.client
    body = json.dumps({'ssid': g['ssid'], 'text': g['text'], 'qr': wifi_qr_matrix(g['ssid'], g['psk'])},
                      ensure_ascii=False).encode('utf-8')
    h = http.client.HTTPConnection(pc['ip'], SHOP_PC_PORT, timeout=5)
    h.request('POST', '/qr?t=' + pc['token'], body, {'Content-Type': 'application/json; charset=utf-8'})
    resp = h.getresponse()
    txt = resp.read().decode('utf-8', 'replace')
    h.close()
    if resp.status != 200:
        raise ValueError('الحاسبة رفضت (%d): %s' % (resp.status, txt[:60]))
    return '✔ وصل رمز «%s» للحاسبة.' % g['ssid']


def shop_action(a, body):
    if a == 'shop_setup':
        return shop_setup(body)
    if a == 'shop_password':
        pwd = str(body.get('password') or '')
        if not pwd:
            raise ValueError('اكتب باسورد صفحة الراوتر')
        cfg = load_cfg()
        cfg.setdefault('passwords', {})['shop'] = pwd
        save_cfg(cfg)
        login_retry()
        return 'حُفظ الباسورد'
    if a == 'shop_info':
        return json.dumps({'configured': shop_configured(), 'ssid': SHOP['ssid'],
                           'lan': shop_cfg().get('lan', '')}, ensure_ascii=False)
    if a == 'shop_state':
        if body.get('retry'):
            login_retry()
        return json.dumps(shop_state(), ensure_ascii=False)
    if a == 'shop_time':
        return shop_time(body['mac'], body.get('minutes') or 60, bool(body.get('extend')))
    if a == 'shop_remove':
        return shop_remove([norm_mac(body['mac'])])
    if a == 'shop_unblock':
        return shop_unblock(body['mac'])
    if a == 'shop_end_all':
        return shop_end_all()
    if a == 'shop_wl_clean':
        return shop_wl_clean()
    if a == 'shop_label':
        with SHOP_LOCK:
            cfg, sess, seen = _shop_data()
            mac = norm_mac(body['mac'])
            lab = str(body.get('label') or '').strip()[:30]
            if not lab:
                raise ValueError('اكتب الاسم')
            if mac in sess:
                sess[mac]['label'] = lab
            seen.setdefault(mac, {})['label'] = lab
            save_cfg(cfg)
        return 'تغيّر الاسم إلى «%s»' % lab
    if a == 'shop_guest':
        return json.dumps(shop_guest(), ensure_ascii=False)
    if a == 'shop_guest_password':
        if not body.get('confirmed'):
            raise ValueError('يلزم التأكيد')
        return shop_guest_password(str(body.get('password') or ''))
    if a == 'shop_pc_pair':
        return shop_pc_pair(body.get('code'))
    if a == 'shop_pc_push':
        return shop_pc_push()
    if a == 'shop_forget':
        cfg = load_cfg()
        for k in ('shop', 'shop_sess', 'shop_pc', 'shop_client', 'login_block'):
            cfg.pop(k, None)
        cfg.get('passwords', {}).pop('shop', None)
        save_cfg(cfg)
        SESS.pop('shop', None)
        return 'حُذف راوتر المحل من التطبيق (الراوتر نفسه لم يتغير)'
    raise ValueError('أمر غير معروف')


def action(body):
    a = str(body.get('action') or '')
    if a.startswith('shop_'):
        return shop_action(a, body)
    raise ValueError('أمر غير معروف')


def action_json(s):
    """لأزرار التنبيهات."""
    try:
        return action(json.loads(s))
    except Exception as e:
        return 'خطأ: ' + str(e)[:150]


# ---------------- الواجهة ----------------
import secrets
TOKEN = secrets.token_hex(16)   # يمنع أي تطبيق آخر على الهاتف من إرسال أوامر
from ui_page import PAGE as _PAGE
PAGE = _PAGE.replace('__VERSION__', VERSION).replace('__TOKEN__', TOKEN)

DROP_MSG = ('انقطع الاتصال بالراوتر أثناء التنفيذ، وأعدت المحاولة دون فائدة.\n'
            'ربما انقطع الواي فاي عن هاتفك لحظة. تأكد أن هاتفك متصل ثم حدّث الشاشة وتحقق من النتيجة.')


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json; charset=utf-8'):
        data = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/' or self.path.startswith('/?'):
            return self.send(200, PAGE, 'text/html; charset=utf-8')
        self.send(404, '{}')

    def do_POST(self):
        if self.path != '/api/action':
            return self.send(404, '{}')
        if self.headers.get('X-T') != TOKEN:
            return self.send(403, '{}')
        try:
            n = int(self.headers.get('Content-Length') or 0)
            body = json.loads(self.rfile.read(n) or b'{}')
            msg = action(body)
            self.send(200, json.dumps({'ok': True, 'message': msg}, ensure_ascii=False))
        except Warn as e:
            self.send(200, json.dumps({'ok': False, 'warn': str(e)}, ensure_ascii=False))
        except NeedPassword as e:
            self.send(200, json.dumps({'ok': False, 'need_password': True,
                                       'error': 'يحتاج باسورد صفحة الراوتر ' + str(e)}, ensure_ascii=False))
        except Dropped:
            self.send(200, json.dumps({'ok': False, 'error': DROP_MSG}, ensure_ascii=False))
        except Unreachable as e:
            self.send(200, json.dumps({'ok': False, 'error': str(e) or 'راوتر المحل غير متاح من هذه الشبكة'},
                                      ensure_ascii=False))
        except Exception as e:
            traceback.print_exc()
            msg = DROP_MSG if is_conn_err(e) else 'خطأ: ' + str(e)[:200]
            self.send(200, json.dumps({'ok': False, 'error': msg}, ensure_ascii=False))


_SRV = None

# ---------------- وسيط صفحة الراوتر ----------------
# بعض الهواتف ترسل طلبات صفحة الويب عبر بيانات الهاتف لما الواي فاي ما بيه إنترنت، فصفحة الراوتر ما تنفتح.
# الحل: الصفحة تنفتح على 127.0.0.1، وبايثون (المربوط بالواي فاي) يوصّل كل طلب للراوتر كما هو.
import http.client

_PX = {'srv': None, 'target': '', 'until': 0}
_HOP = {'connection', 'keep-alive', 'proxy-connection', 'transfer-encoding', 'te', 'trailer', 'upgrade',
        'content-length', 'accept-encoding'}


class PX(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _go(self):
        if time.time() > _PX['until'] or not _PX['target']:
            self.send_error(410)
            return
        tgt = _PX['target']
        me = 'http://%s' % self.headers.get('Host', '')
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n) if n else None
        hd = {}
        for k, v in self.headers.items():
            if k.lower() in _HOP or k.lower() == 'host':
                continue
            if k.lower() in ('referer', 'origin'):
                v = v.replace(me, 'http://' + tgt)
            hd[k] = v
        hd['Host'] = tgt
        try:
            c = http.client.HTTPConnection(tgt, 80, timeout=20)
            c.request(self.command, self.path, body=body, headers=hd)
            r = c.getresponse()
            data = r.read()
            c.close()
        except Exception as e:
            msg = ('<h3>ما وصلت لصفحة الراوتر %s</h3><p>%s</p><pre style="white-space:pre-wrap">%s</pre>'
                   % (tgt, str(e)[:80], net_report(tgt).replace('<', '')))
            b = msg.encode('utf-8')
            self.send_response(502)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(b)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(b)
            return
        ct = (r.getheader('Content-Type') or '').lower()
        if any(t in ct for t in ('text/', 'javascript', 'json')):
            data = data.replace(('http://' + tgt).encode(), me.encode())
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() in _HOP:
                continue
            if k.lower() == 'location':
                v = v.replace('http://' + tgt, me)
            if k.lower() == 'set-cookie':
                v = re.sub(r';\s*domain=[^;]*', '', v, flags=re.I)
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_HEAD = _go


def router_proxy(target=''):
    """يشغّل الوسيط لعشر دقائق ويرجع عنوانه. الهدف: العنوان المحفوظ أو المعطى (أرقام ونقاط بس)."""
    t = re.sub(r'[^0-9.]', '', str(target or '')) or shop_cfg().get('lan') or SHOP['gw'] or '192.168.0.1'
    _PX['target'], _PX['until'] = t, time.time() + 600
    if _PX['srv'] is None:
        _PX['srv'] = ThreadingHTTPServer(('127.0.0.1', 0), PX)
        threading.Thread(target=_PX['srv'].serve_forever, daemon=True).start()
    return 'http://127.0.0.1:%d/' % _PX['srv'].server_address[1]


def router_proxy_stop():
    _PX['until'] = 0


def configure(files_dir, tz_offset=None):
    """يُستدعى من التطبيق لتحديد مكان حفظ الإعدادات وفرق التوقيت."""
    global CFG, TZ_OFF
    CFG = os.path.join(files_dir, 'shopapp.json')
    if tz_offset is not None:
        TZ_OFF = int(tz_offset)


def start(port=8767):
    global _SRV
    if _SRV is None:
        try:
            _SRV = ThreadingHTTPServer(('127.0.0.1', port), H)
        except OSError:
            _SRV = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=_SRV.serve_forever, daemon=True).start()
    return 'http://127.0.0.1:%d/' % _SRV.server_address[1]


