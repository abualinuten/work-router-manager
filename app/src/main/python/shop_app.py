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


VERSION = '2.2'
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


GUEST_DIAG = {'v': ''}


def _guest_nets(c):
    """يقرأ شبكة الضيوف. بعض الراوترات تخزنها بنموذج لكل موجة (guest_2g) وبعضها بنموذج واحد (guest)،
    وإذا ما بان التشغيل بالنموذج ناخذه من صفحة الحالة."""
    out, diag = [], []
    shared = None
    st = None
    for form, band in (('guest_2g', '2.4G'), ('guest_5g', '5G')):
        d, wform = {}, form
        try:
            d = _wf_read(c, form)
        except Exception as e:
            diag.append('%s: %s' % (form, str(e)[:40]))
        if _wv(d, form, 'enable') is None and _wv(d, form, 'ssid') is None:
            if shared is None:
                try:
                    shared = _wf_read(c, 'guest')
                except Exception as e:
                    shared = {}
                    diag.append('guest: %s' % str(e)[:40])
            if shared.get(form + '_enable') is not None or shared.get(form + '_ssid') is not None:
                d, wform = shared, 'guest'
        en = _wv(d, form, 'enable') if wform == form else d.get(form + '_enable')
        if en is None:
            if st is None:
                try:
                    st = c.get_status()
                except Exception:
                    st = False
            if st:
                en = getattr(st, form + '_enable', None)
        diag.append('%s[%s]: %s' % (form, wform, ','.join(sorted(k for k in d if 'psk' not in k and 'key' not in k))[:120] or 'فارغ'))
        if not d and en is None:
            continue
        g = (lambda k: _wv(d, form, k)) if wform == form else (lambda k: d.get(form + '_' + k))
        out.append({'form': form, 'wform': wform, 'band': band, 'enable': _on(en) if not isinstance(en, bool) else en,
                    'ssid': g('ssid') or '', 'psk': g('psk_key') or '', 'raw': dict(d)})
    GUEST_DIAG['v'] = ' | '.join(diag)
    return out


def _guest_off_msg():
    return ('شبكة الضيوف مطفأة بالراوتر (أو ما گدرت أقراها).\n'
            'شغّلها مرة وحدة من صفحة الراوتر: «لاسلكي» أو «متقدم ← لاسلكي» ← «شبكة الضيوف» ← تشغيل وحط لها اسم وباسورد ← حفظ.\n'
            'إذا هي شغّالة أصلاً، صوّر هذي الرسالة وابعثها لي.\n'
            '(للفحص: %s)' % (GUEST_DIAG['v'] or '-'))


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
        lines.append('✔ الراوتر باقي على القائمة البيضاء مثل ما هو، والتطبيق ما يلمسها أبداً.\n'
                     'جرّب أول زبون على شبكة الضيوف: إذا ما صار عنده نت، يعني القائمة البيضاء تشمل شبكة الضيوف بهذا الراوتر.')
    else:
        lines.append('✔ التطبيق ما يغيّر أي إعداد بالراوتر غير باسورد شبكة الضيوف.')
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


def shop_read():
    """قراءة فقط: منو متصل بشبكة الضيوف الآن. ما يكتب أي شي على الراوتر."""
    r = shop_router()
    if not shop_here():
        return {'ok': False, 'away': True, 'name': r['name'], 'ssid': r['ssid'], 'cur_ssid': SHOP['ssid']}
    with rlock('shop'):
        st = call(r, lambda c: c.get_status())
    guests = []
    for d in st.devices:
        try:
            is_guest = d.type.is_guest_wifi()
        except Exception:
            is_guest = 'guest' in str(getattr(d.type, 'value', d.type))
        if not is_guest:
            continue                          # شبكة المحل الرئيسية لا تُلمس ولا تُعرض
        mac = norm_mac(d.macaddr)
        guests.append({'mac': mac, 'host': d.hostname or '', 'vendor': vendor(mac)})
    cfg = load_cfg()
    return {'ok': True, 'name': r['name'], 'ssid': r['ssid'], 'guests': guests, 'mode': _MODE['v'],
            'guest_on': bool(getattr(st, 'guest_2g_enable', False) or getattr(st, 'guest_5g_enable', False)),
            'pc': bool(cfg.get('shop_pc')), 'since': cfg.get('shop_since', 0), 'ended': cfg.get('shop_ended', 0)}


def shop_state():
    return shop_read()


def shop_poll():
    """ما نحتاج مراقبة بالخلفية بهالطريقة: نوقف الخدمة."""
    return json.dumps({'notes': [], 'stop': True})


def _new_guest_password():
    """باسورد ضيوف عشوائي (حروف صغيرة وأرقام واضحة، 10 خانات). الزبون ما يكتبه، يصوّر الـQR."""
    import secrets
    a = 'abcdefghjkmnpqrstuvwxyz23456789'
    return ''.join(secrets.choice(a) for _ in range(10))


def shop_new_customer():
    """«زبون جديد»: باسورد ضيوف جديد + QR. اللي على الباسورد القديم ينقطع. الرمز يروح للحاسبة إذا مربوطة."""
    msg = shop_guest_password(_new_guest_password(), push=True)
    cfg = load_cfg()
    cfg['shop_since'] = int(time.time())
    cfg.pop('shop_ended', None)
    save_cfg(cfg)
    g = shop_guest()
    g['message'] = msg
    return g


def shop_end():
    """«إنهاء»: باسورد ضيوف جديد بدون ما نعرضه، فكل الزبائن الحاليين ينقطعون.
    ما نرسله للحاسبة، حتى ما يتصل أحد إلا تضغط «زبون جديد»."""
    shop_guest_password(_new_guest_password(), push=False)
    cfg = load_cfg()
    cfg['shop_ended'] = int(time.time())
    cfg.pop('shop_since', None)
    save_cfg(cfg)
    return '✔ انتهى: كل زبائن شبكة الضيوف انقطعوا. للزبون الجاي اضغط «زبون جديد».'


def shop_guest(with_qr=True):
    r = shop_router()
    with rlock('shop'):
        nets = call(r, _guest_nets)
    on = [n for n in nets if n['enable'] and n['ssid']]
    if not on:
        raise ValueError(_guest_off_msg())
    n = on[0]
    enc = str(_wv(n['raw'], n['form'], 'encryption') or '').lower()
    if not n['psk'] and enc not in ('none', 'open', 'off', ''):
        raise ValueError('ما گدرت أقرا باسورد شبكة الضيوف من الراوتر، فما أطلع QR ممكن يكون غلط.\n(للفحص: %s)' % _hide(GUEST_DIAG['v'], []))
    out = {'ssid': n['ssid'], 'psk': n['psk'], 'bands': [x['band'] for x in on if (x['ssid'], x['psk']) == (n['ssid'], n['psk'])],
           'text': ('WIFI:T:WPA;S:%s;P:%s;;' % (_qr_esc(n['ssid']), _qr_esc(n['psk']))) if n['psk'] else 'WIFI:T:nopass;S:%s;;' % _qr_esc(n['ssid'])}
    if with_qr:
        out['qr'] = wifi_qr_matrix(n['ssid'], n['psk'])
    return out


def _scalar(v):
    if isinstance(v, bool):
        return 'on' if v else 'off'
    if v is None:
        return ''
    return str(v)


def _band_fields(raw, form):
    """حقول موجة وحدة من نموذج قرأناه، بنفس أسمائها (مع البادئة أو بدونها)."""
    out = {}
    for k, v in raw.items():
        if isinstance(v, (list, dict)) or k in ('operation',):
            continue
        out[k] = _scalar(v)
    return out


def _psk_key_name(fields, form):
    if form + '_psk_key' in fields:
        return form + '_psk_key'
    if 'psk_key' in fields:
        return 'psk_key'
    return form + '_psk_key'


def _hide(text, secrets_):
    t = str(text)
    t = re.sub(r'(psk_key|wpa_key|password|key)("?\s*[:=]\s*"?)[^",&\s}]*', r'\1\2***', t)
    for sec in secrets_:
        if sec:
            t = t.replace(sec, '***')
    return t


def _guest_write_plans(on):
    """طرق الحفظ بالترتيب: مثل صفحة الراوتر (كل الحقول) لكل موجة، ثم نموذج واحد للموجتين، ثم الباسورد وحده."""
    plans = []
    full = []
    for n in on:
        if n['wform'] != n['form']:
            continue
        f = _band_fields(n['raw'], n['form'])
        if f:
            full.append((n['form'], f))
    if full:
        plans.append(('full', full))
    plans.append(('combined', None))
    plans.append(('minimal', None))
    return plans


def shop_guest_password(pwd, push=True):
    """يبدّل باسورد شبكة الضيوف بس (2.4 و5 إذا شغّالة). ما يلمس الشبكة الرئيسية ولا القوائم.
    يجرّب طرق الحفظ ويتأكد من الراوتر بعد كل وحدة، ويوقف عند أول طريقة تنجح."""
    check_wifi_password(pwd)
    r = shop_router()
    diag = []
    with rlock('shop'):
        nets = call(r, _guest_nets)
        on = [n for n in nets if n['enable']]
        if not on:
            raise ValueError(_guest_off_msg())
        olds = [n['psk'] for n in on]
        if not all(olds):
            raise ValueError('الراوتر ما يعطي باسورد شبكة الضيوف لما أقراه، فما أگدر أتأكد من التغيير.\n'
                             'صوّر هذي الرسالة وابعثها.\n(للفحص: %s)' % _hide(GUEST_DIAG['v'], []))
        forms = [n['form'] for n in on]
        cfg_how = load_cfg().get('guest_write')
        plans = _guest_write_plans(on)
        if cfg_how:
            plans.sort(key=lambda p: 0 if p[0] == cfg_how else 1)

        def verify():
            for wait in (3, 3, 4):
                time.sleep(wait)
                after = call(r, _guest_nets)
                got = {n['form']: n['psk'] for n in after if n['enable']}
                if all(got.get(f) == pwd for f in forms):
                    return True
            return False

        ok_how = None
        for how, data in plans:
            try:
                if how == 'full':
                    for form, fields in data:
                        body = dict(fields)
                        body[_psk_key_name(body, form)] = pwd
                        call(r, lambda c, form=form, body=body: c.request(
                            'admin/wireless?form=' + form, urlencode(dict([('operation', 'write')] + list(body.items())))))
                elif how == 'combined':
                    shared = call(r, lambda c: _wf_read(c, 'guest'))
                    if not shared:
                        diag.append('combined: فارغ')
                        continue
                    body = {k: _scalar(v) for k, v in shared.items() if not isinstance(v, (list, dict)) and k != 'operation'}
                    for f in forms:
                        body[f + '_psk_key'] = pwd
                    call(r, lambda c: c.request('admin/wireless?form=guest',
                                                urlencode(dict([('operation', 'write')] + list(body.items())))))
                else:
                    for n in on:
                        call(r, lambda c, n=n: c.request('admin/wireless?form=' + n['wform'],
                                                         urlencode({'operation': 'write', n['form'] + '_psk_key': pwd})))
            except (NeedPassword, Unreachable):
                raise
            except Exception as e:
                diag.append('%s: %s' % (how, str(e)[:70]))
                continue
            if verify():
                ok_how = how
                break
            diag.append('%s: انقبل بس ما تغيّر' % how)
    if not ok_how:
        try:
            final = {n['form']: n for n in call(r, _guest_nets)}
            moved = [n['band'] for n in on if final.get(n['form'], {}).get('psk') not in (None, n['psk'])]
        except Exception:
            moved = []
        state = ('⚠️ باسورد %s تغيّر وغيره لا. شوفه بـ Tether.' % '، '.join(moved)) if moved else 'ما تغيّر شي، وشبكة الضيوف باقية مثل ما هي.'
        raise ValueError('الراوتر ما حفظ الباسورد الجديد بأي طريقة جرّبتها. ' + state + '\n'
                         'صوّر هذي الرسالة وابعثها.\n(للفحص: %s || %s)'
                         % (_hide(' | '.join(diag), [pwd] + olds), _hide(GUEST_DIAG['v'], [pwd] + olds)))
    cfg = load_cfg()
    if cfg.get('guest_write') != ok_how:
        cfg['guest_write'] = ok_how
        save_cfg(cfg)
    msg = '✔ تبدّل باسورد الضيوف.'
    if push and load_cfg().get('shop_pc'):
        try:
            msg += '\n' + shop_pc_push()
        except Exception as e:
            msg += '\n⚠️ ما وصل الرمز الجديد للحاسبة: ' + str(e)[:80]
    return msg


def shop_set_password(pwd):
    """الباسورد اللي يكتبه صاحب المحل بنفسه لشبكة الضيوف."""
    pwd = str(pwd or '')
    msg = shop_guest_password(pwd, push=True)
    g = shop_guest()
    g['message'] = msg
    return g


# ---- ربط برنامج الحاسبة ----
PC_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')


def parse_pair_code(code):
    """يقبل «205-82572» أو «20582572» أو «205 82572» أو بأرقام عربية، أو الرقم السري (5 أرقام) وحده.
    يرجع (آخر رقم من عنوان الحاسبة أو None، الرقم السري)."""
    t = str(code or '').translate(PC_DIGITS)
    groups = re.findall(r'\d+', t)
    if len(groups) >= 2 and 1 <= len(groups[-1]) and len(groups[-2]) <= 3:
        octet, token = groups[-2], groups[-1]
    elif len(groups) == 1:
        d = groups[0]
        if len(d) == 5:
            octet, token = None, d
        elif 6 <= len(d) <= 8:
            octet, token = d[:-5], d[-5:]
        else:
            octet, token = None, None
    else:
        octet, token = None, None
    if not token or not 4 <= len(token) <= 8 or (octet is not None and not 1 <= int(octet) <= 254):
        raise ValueError('اكتب رمز الربط كما يظهر على الحاسبة، مثل 205-82572 (تگدر تكتبه بدون الشارحة: 20582572)')
    return (int(octet) if octet is not None else None), token


def _my_shop_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((shop_router()['lan'], 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def _pc_http(ip, method, path, body=None, timeout=3.0):
    import http.client
    h = http.client.HTTPConnection(ip, SHOP_PC_PORT, timeout=timeout)
    try:
        h.request(method, path, body, {'Content-Type': 'application/json; charset=utf-8'} if body else {})
        r = h.getresponse()
        return r.status, r.read().decode('utf-8', 'replace')
    finally:
        h.close()


def _pc_alive(ip, timeout=1.5):
    try:
        st, _ = _pc_http(ip, 'GET', '/ping', timeout=timeout)
        return st == 200
    except Exception:
        return False


def _pc_scan(prefix, skip=()):
    """يدوّر على برنامج الحاسبة بكل عناوين شبكة المحل (ثواني قليلة)."""
    found, lock = [], threading.Lock()
    ips = [prefix + str(i) for i in range(1, 255) if prefix + str(i) not in skip]

    def work(chunk):
        for ip in chunk:
            if _pc_alive(ip, 0.7):
                with lock:
                    found.append(ip)
    ths = [threading.Thread(target=work, args=(ips[i::64],), daemon=True) for i in range(64)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(15)
    return sorted(found, key=lambda x: int(x.rsplit('.', 1)[1]))


def _pc_check_token(ip, token):
    """True صحيح، False غلط، None برنامج قديم ما يعرف الفحص."""
    try:
        st, _ = _pc_http(ip, 'POST', '/hello?t=' + token, b'{}')
    except Exception:
        return False
    if st == 200:
        return True
    if st == 403:
        return False
    return None


def _pc_find(token, octet=None):
    """يرجع عنوان الحاسبة اللي رمزها صحيح، أو يرفع خطأ واضح."""
    me = _my_shop_ip()
    if not me:
        raise Unreachable('الهاتف مو على واي فاي المحل الآن. اتصل بيه (وطفّي الهوت سبوت) وجرّب مرة ثانية.')
    prefix = me.rsplit('.', 1)[0] + '.'
    cands = []
    if octet:
        ip = prefix + str(octet)
        if _pc_alive(ip):
            cands.append(ip)
    if not cands:
        cands = _pc_scan(prefix, skip=(me,))
    if not cands:
        raise Unreachable(
            'ما لگيت برنامج الحاسبة على شبكة المحل (%s*).\n'
            'تأكد من 3 أشياء:\n'
            '1) برنامج «شاشة QR المحل» شغّال على الحاسبة.\n'
            '2) الحاسبة على شبكة المحل نفسها.\n'
            '3) بالحاسبة: كلك يمين على أيقونة البرنامج جنب الساعة ← «السماح في جدار الحماية» ← نعم.' % prefix)
    old = None
    for ip in cands:
        ok = _pc_check_token(ip, token)
        if ok:
            return ip, True
        if ok is None and old is None:
            old = ip
    if old:
        return old, None
    raise ValueError('لگيت برنامج الحاسبة بس الرمز غلط. اكتب الرقم الظاهر بعد «رمز الربط» على الحاسبة نفسها.')


def shop_pc_pair(code):
    octet, token = parse_pair_code(code)
    ip, checked = _pc_find(token, octet)
    cfg = load_cfg()
    cfg['shop_pc'] = {'ip': ip, 'token': token}
    save_cfg(cfg)
    msg = '✔ رُبطت الحاسبة (%s).' % ip
    if checked is None:
        msg += '\n(برنامج الحاسبة قديم: حدّثه من الملف الجديد حتى يشتغل أحسن)'
    try:
        msg += '\n' + shop_pc_push()
    except NeedPassword:
        msg += '\nالـQR يوصلها أول ما تضغط «زبون جديد».'
    except ValueError as e:
        if 'شبكة الضيوف مطفأة' in str(e):
            return msg + '\nشبكة الضيوف مطفأة بالراوتر، فالـQR يوصل الحاسبة بعد ما تشغّلها وتضغط «زبون جديد».'
        if 'bad token' in str(e) or '403' in str(e):
            cfg = load_cfg()
            cfg.pop('shop_pc', None)
            save_cfg(cfg)
            raise ValueError('الرمز غلط. اكتب الرقم الظاهر على الحاسبة نفسها.')
        msg += '\nالـQR يوصلها أول ما تضغط «زبون جديد».'
    except Exception:
        msg += '\nالـQR يوصلها أول ما تضغط «زبون جديد».'
    return msg


def shop_pc_push():
    pc = load_cfg().get('shop_pc')
    if not pc:
        raise ValueError('الحاسبة غير مربوطة')
    g = shop_guest(with_qr=False)
    body = json.dumps({'ssid': g['ssid'], 'text': g['text'], 'qr': wifi_qr_matrix(g['ssid'], g['psk'])},
                      ensure_ascii=False).encode('utf-8')

    def send(ip):
        st, txt = _pc_http(ip, 'POST', '/qr?t=' + pc['token'], body, timeout=5)
        if st != 200:
            raise ValueError('الحاسبة رفضت (%d): %s' % (st, txt[:60]))

    try:
        send(pc['ip'])
    except (OSError, socket.timeout):
        # يمكن الراوتر غيّر عنوان الحاسبة: ندوّر عليها بنفس الرمز
        ip, _ = _pc_find(pc['token'])
        send(ip)
        cfg = load_cfg()
        cfg['shop_pc'] = {'ip': ip, 'token': pc['token']}
        save_cfg(cfg)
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
    if a == 'shop_new':
        return json.dumps(shop_new_customer(), ensure_ascii=False)
    if a == 'shop_end':
        return shop_end()
    if a == 'shop_set_password':
        return json.dumps(shop_set_password(body.get('password')), ensure_ascii=False)
    if a == 'shop_guest':
        return json.dumps(shop_guest(), ensure_ascii=False)
    if a == 'shop_pc_pair':
        return shop_pc_pair(body.get('code'))
    if a == 'shop_pc_push':
        return shop_pc_push()
    if a == 'shop_forget':
        cfg = load_cfg()
        for k in ('shop', 'shop_pc', 'shop_client', 'login_block', 'shop_since', 'shop_ended', 'guest_write'):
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


