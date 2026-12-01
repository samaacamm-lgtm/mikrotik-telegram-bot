# -*- coding: utf-8 -*-
"""MikroTik Telegram Bot - kendalikan MikroTik lewat Telegram (RouterOS API)."""
import html, ipaddress, json, os, queue, re, secrets, shlex, sys, textwrap, threading, time
import requests
import routeros_api

BASE = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
CFG_FILE = os.environ.get("MIKROTIK_BOT_CONFIG") or os.path.join(BASE, "config.json")
DEFAULT_CFG = {"token": "", "admins": "", "host": "192.168.88.1", "port": "8728",
               "user": "admin", "password": "", "ssl": False}


def load_cfg():
    try:
        with open(CFG_FILE, encoding="utf-8") as f:
            return {**DEFAULT_CFG, **json.load(f)}
    except Exception:
        return dict(DEFAULT_CFG)


def save_cfg(cfg):
    with open(CFG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    try:  # berisi token dan password: hanya pemilik file yang boleh membaca (Linux/macOS)
        os.chmod(CFG_FILE, 0o600)
    except OSError:
        pass


# ------------------------------------------------------------------ MikroTik
class Router:
    def __init__(self, cfg):
        self.cfg, self.pool = cfg, None

    def api(self):
        if not self.pool:
            c = self.cfg
            self.pool = routeros_api.RouterOsApiPool(
                c["host"], username=c["user"], password=c["password"], port=int(c["port"]),
                use_ssl=bool(c["ssl"]), ssl_verify=False, ssl_verify_hostname=False,
                plaintext_login=True)
        return self.pool.get_api()

    def reset(self):
        try:
            self.pool.disconnect()
        except Exception:
            pass
        self.pool = None

    def res(self, path):
        return self.api().get_resource(path)


R = Router(load_cfg())
HOST_RE = re.compile(r"^[\w.\-:]{1,100}$")


def scrub(e):
    """Sembunyikan password/token dari pesan error (library menyertakan perintah login)."""
    s = str(e)
    for secret in (R.cfg.get("password"), R.cfg.get("token")):
        if secret:
            s = s.replace(str(secret), "***")
    return s


def esc(s): return html.escape(str(s))
def cell(r, k): return str(r.get(k, "-"))


def table(rows, keys, title):
    if not rows:
        return f"{title}\n(kosong)"
    return title + "\n" + "\n".join(
        f"{i}. " + " | ".join(cell(r, k) for k in keys) for i, r in enumerate(rows))


def find(res, ident, key="name"):
    """Cari .id berdasarkan *id, nomor urut, atau nama/alamat."""
    if ident.startswith("*"):
        return ident
    rows = res.get()
    if ident.isdigit() and int(ident) < len(rows):
        return rows[int(ident)]["id"]
    for r in rows:
        if ident in (r.get(key), r.get("address"), r.get("name")):
            return r["id"]
    raise ValueError(f'"{ident}" tidak ditemukan')


def generic(path, a, keys, title, key="name"):
    """list / del / on / off standar. Return None bila sub-command bukan itu."""
    res = R.res(path)
    if not a:
        return table(res.get(), keys, title)
    sub = a[0].lower()
    if len(a) > 1 and sub in ("del", "rm", "hapus"):
        res.remove(id=find(res, a[1], key))
        return "✅ Dihapus: " + a[1]
    if len(a) > 1 and sub in ("on", "off"):
        res.set(id=find(res, a[1], key), disabled="false" if sub == "on" else "true")
        return f"✅ {a[1]} -> {sub}"
    return None


def lister(path, keys, title, key="name"):
    return lambda a: generic(path, a, keys, title, key) or "Format tidak dikenal. Ketik .help"


def ping(host, n=4):
    if not HOST_RE.match(host):
        raise ValueError("host tidak valid")
    rows = R.api().get_binary_resource("/").call(
        "ping", {"address": host.encode(), "count": str(n).encode()})
    if not rows:
        return f"Ping {host}: tidak ada balasan"
    d = lambda k: rows[-1].get(k, b"-").decode()
    return (f"Ping {host}: kirim={d('sent')} terima={d('received')} "
            f"loss={d('packet-loss')}% avg={d('avg-rtt')}")


# ------------------------------------------------------------------ Commands
HELP = """📖 PERINTAH (awali dengan titik)

UMUM
.info (.status)   .clock   .identity [nama]
.log [n] [kata]   .backup  .reboot confirm
.script | .script run <nama>
.cmd <terminal MikroTik>
   .cmd /ip address print
   .cmd /interface print detail
   .cmd /ip route print where dst-address=0.0.0.0/0
   .cmd /interface print show=name,running
.id               ID Telegram kamu
.prompt [router]  teks panduan untuk AI
Kirim beberapa perintah sekaligus (satu per
baris): bot tampilkan daftar, lalu .ya / .batal

IP & JARINGAN
.ip | .ip add <ip/mask> <iface> | .ip del <no>
.iface [on|off <nama>]  .bridge  .neighbor
.dhcp .arp .route .queue
   (+ del|on|off <no/nama>)
.static <ip>       lease DHCP jadi static
.route add <dst> <gateway>
.queue add <nama> <ip> <up/down>
.dns | .dns set 8.8.8.8,1.1.1.1
.traffic [iface]   kecepatan realtime
.service [on|off <nama>]
⚠️ .iface off di port yang dipakai PC/bot
   akan memutus koneksi bot

CEK & BLOKIR
.cek <ip/mac>      ping + ARP + DHCP + hotspot
.ping <host>
.block <ip> | .unblock <ip>

FIREWALL
.fw                daftar rule filter
.fw add <chain> <action> [kunci=nilai ...]
   contoh: .fw add forward drop src-address=192.168.88.50
.fw del|on|off <no>
.fw move <no> <no-tujuan>   atur urutan
.fw comment <no> <teks>
.fw stat           hitungan paket tiap rule
.blockport <tcp|udp> <port> [src-ip]
.blockmac <mac> | .unblockmac <mac>
.blocksite <domain> | .unblocksite <domain>
.blocksite         daftar situs diblokir

NAT
.nat | .nat del|on|off <no>
.nat add <chain> <action> [kunci=nilai ...]
.nat masq <iface-keluar>   internet sharing
.forward <port> <ip[:port]> [tcp|udp] [wan=<iface>]
.forward           daftar port forward

HOTSPOT
.hotspot           user aktif
.hotspot user|profile
.hotspot add <user> <pass> [profile] [limit]
.hotspot del|on|off <user>
.hotspot kick <user/ip>
.voucher <jumlah> [profile] [limit-uptime]
.voucher clear     hapus yang belum terpakai
.bypass | .bypass add <mac> [ket] | .bypass del <no>

WIFI (RouterOS 6)
.wifi              client terhubung
.wifi list | .wifi on|off <iface>
.wifi ssid <iface> <nama baru>
.wifi pass <security-profile> <password>

PPPoE
.pppoe | .pppoe kick <user>
.ppp | .ppp add <user> <pass> [profile]
.ppp del|on|off <user>"""



def c_info(a):
    api = R.api()
    name = api.get_resource("/system/identity").get()[0]["name"]
    r = api.get_resource("/system/resource").get()[0]
    total, free = int(r["total-memory"]), int(r["free-memory"])
    return (f"Identity : {name}\nModel    : {r.get('board-name')}\nROS      : {r.get('version')}\n"
            f"Uptime   : {r.get('uptime')}\nCPU      : {r.get('cpu-load')}%\n"
            f"RAM      : {(total - free) // 1048576}/{total // 1048576} MB")


def c_ip(a):
    r = generic("/ip/address", a, ["address", "interface", "disabled"], "📍 IP Address", "address")
    if r:
        return r
    if a[0] == "add" and len(a) >= 3:
        R.res("/ip/address").add(address=a[1], interface=a[2])
        return f"✅ {a[1]} ditambahkan ke {a[2]}"
    return "Format: .ip | .ip add <ip/mask> <iface> | .ip del <no>"


def c_hotspot(a):
    users = "/ip/hotspot/user"
    if not a:
        rows = R.res("/ip/hotspot/active").get()
        return table(rows, ["user", "address", "mac-address", "uptime"], f"🌐 Hotspot aktif ({len(rows)})")
    sub = a[0].lower()
    if sub in ("user", "users"):
        return table(R.res(users).get(),
                     ["name", "profile", "uptime", "limit-uptime", "disabled"], "👥 Hotspot user")
    if sub == "profile":
        return table(R.res("/ip/hotspot/user/profile").get(),
                     ["name", "rate-limit", "shared-users"], "Hotspot profile")
    if sub == "add" and len(a) >= 3:
        kw = {"name": a[1], "password": a[2]}
        if len(a) > 3:
            kw["profile"] = a[3]
        if len(a) > 4:
            kw["limit-uptime"] = a[4]
        R.res(users).add(**kw)
        return f"✅ User {a[1]} dibuat"
    if sub == "kick" and len(a) > 1:
        act = R.res("/ip/hotspot/active")
        act.remove(id=find(act, a[1], "user"))
        return f"✅ {a[1]} di-kick"
    return generic(users, a, [], "", "name") or "Format: ketik .help"


MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")


def c_cek(a):
    if not a:
        return "Format: .cek <ip/host/mac>"
    target = a[0]
    is_mac = bool(MAC_RE.match(target))
    out = [] if is_mac else [ping(target)]
    field, value = ("mac-address", target.upper()) if is_mac else ("address", target)
    for path, label, keys in (
            ("/ip/arp", "ARP", ["address", "mac-address", "interface"]),
            ("/ip/dhcp-server/lease", "DHCP", ["address", "mac-address", "host-name", "status"]),
            ("/ip/hotspot/active", "Hotspot", ["user", "address", "uptime"])):
        for r in R.res(path).get(**{field: value}):
            out.append(f"{label}: " + " | ".join(cell(r, k) for k in keys))
    return "\n".join(out) or "MAC tidak ditemukan di ARP/DHCP/hotspot"


def c_route(a):
    r = generic("/ip/route", a, ["dst-address", "gateway", "distance", "disabled"], "🧭 Route", "dst-address")
    if r:
        return r
    if a[0] == "add" and len(a) >= 3:
        R.res("/ip/route").add(**{"dst-address": a[1], "gateway": a[2]})
        return "✅ Route ditambahkan"
    return "Format: .route add <dst> <gateway>"


def c_queue(a):
    r = generic("/queue/simple", a, ["name", "target", "max-limit", "disabled"], "📊 Simple Queue")
    if r:
        return r
    if a[0] == "add" and len(a) >= 4:
        R.res("/queue/simple").add(name=a[1], target=a[2], **{"max-limit": a[3]})
        return f"✅ Queue {a[1]} dibuat"
    return "Format: .queue add <nama> <ip/mask> <up/down>  (contoh: 2M/5M)"


def c_block(a):
    al = R.res("/ip/firewall/address-list")
    if not a:
        return table(al.get(list="bot-blocked"), ["address", "comment"], "⛔ Daftar blokir")
    al.add(list="bot-blocked", address=a[0], comment="telegram-bot")
    fw = R.res("/ip/firewall/filter")
    rules = fw.get()
    if not any(r.get("src-address-list") == "bot-blocked" for r in rules):
        kw = {"chain": "forward", "src-address-list": "bot-blocked",
              "action": "drop", "comment": "telegram-bot"}
        top = first_static(rules)
        if top:
            kw["place-before"] = top["id"]
        fw.add(**kw)
    return f"⛔ {a[0]} diblokir"


def c_unblock(a):
    if not a:
        return "Format: .unblock <ip>"
    al = R.res("/ip/firewall/address-list")
    rows = al.get(list="bot-blocked", address=a[0])
    for r in rows:
        al.remove(id=r["id"])
    return f"✅ {a[0]} dibuka" if rows else "IP tidak ada di daftar blokir"


def c_dns(a):
    res = R.res("/ip/dns")
    if len(a) >= 2 and a[0] == "set":
        res.set(servers=a[1])
        return "✅ DNS diubah"
    d = res.get()[0]
    return f"DNS   : {d.get('servers', '-')}\nCache : {d.get('cache-used', '-')} KB"


def c_log(a):
    n = next((min(int(x), 50) for x in a if x.isdigit()), 15)
    kw = next((x.lower() for x in a if not x.isdigit()), "")
    rows = [r for r in R.res("/log").get()
            if kw in f"{r.get('topics')} {r.get('message')}".lower()]
    return "\n".join(f"{r.get('time')} [{r.get('topics')}] {r.get('message')}"
                     for r in rows[-n:]) or "(log kosong)"


def c_backup(a):
    name = "bot-" + time.strftime("%Y%m%d-%H%M%S")
    R.api().get_binary_resource("/").call("system/backup/save", {"name": name.encode()})
    return f"✅ Backup dibuat di router: {name}.backup"


def c_reboot(a):
    if a[:1] != ["confirm"]:
        return "⚠️ Ketik .reboot confirm untuk reboot router"
    try:
        R.api().get_binary_resource("/").call("system/reboot")
    except Exception:
        pass
    R.reset()
    return "🔄 Router sedang reboot..."


def fmt_bps(b):
    if b >= 1e6:
        return f"{b / 1e6:.2f} Mbps"
    return f"{b / 1e3:.1f} Kbps" if b >= 1e3 else f"{b:.0f} bps"


def c_traffic(a):
    res = R.res("/interface")

    def snap():
        return {r["name"]: (int(r.get("rx-byte", 0)), int(r.get("tx-byte", 0))) for r in res.get()}
    s1 = snap()
    time.sleep(2)
    s2 = snap()
    if a and a[0] not in s2:
        return f'Interface "{a[0]}" tidak ditemukan'
    out = []
    for n in ([a[0]] if a else list(s2)):
        p = s1.get(n, s2[n])
        rx, tx = (s2[n][0] - p[0]) * 4, (s2[n][1] - p[1]) * 4  # byte/2 detik -> bit/detik
        if a or rx or tx:
            out.append(f"{n:<12} ↓ {fmt_bps(rx)}  ↑ {fmt_bps(tx)}")
    return "📈 Trafik (rata-rata 2 detik)\n" + ("\n".join(out) or "(tidak ada trafik)")


def c_voucher(a):
    users = R.res("/ip/hotspot/user")
    if a[:1] == ["clear"]:
        rows = [r for r in users.get(comment="vc-telegram") if r.get("uptime", "0s") in ("0s", "")]
        for r in rows:
            users.remove(id=r["id"])
        return f"🗑 {len(rows)} voucher belum terpakai dihapus"
    if not a or not a[0].isdigit() or not 1 <= int(a[0]) <= 50:
        return ("Format: .voucher <jumlah 1-50> [profile] [limit-uptime]\n"
                "Contoh : .voucher 5 default 1h\nHapus yang belum terpakai: .voucher clear")
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    codes = []
    for _ in range(int(a[0])):
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        kw = {"name": code, "password": code, "comment": "vc-telegram"}
        if len(a) > 1:
            kw["profile"] = a[1]
        if len(a) > 2:
            kw["limit-uptime"] = a[2]
        users.add(**kw)
        codes.append(code)
    return "🎟 Voucher dibuat (user = password):\n" + "\n".join(codes)


WL = "/interface/wireless"


def c_wifi(a):
    if not a:
        try:
            rows = R.res(WL + "/registration-table").get()
        except routeros_api.exceptions.RouterOsApiCommunicationError:
            rows = R.res("/interface/wifi/registration-table").get()  # RouterOS 7
        return table(rows, ["mac-address", "interface", "signal-strength", "uptime"], "📶 Client WiFi")
    sub = a[0].lower()
    if sub == "list":
        return table(R.res(WL).get(), ["name", "ssid", "frequency", "disabled"], "📡 Interface WiFi")
    if sub == "ssid" and len(a) >= 3:
        res = R.res(WL)
        res.set(id=find(res, a[1]), ssid=" ".join(a[2:]))
        return f"✅ SSID {a[1]} -> {' '.join(a[2:])}"
    if sub == "pass" and len(a) >= 3:
        if len(a[2]) < 8:
            return "Password WiFi minimal 8 karakter"
        res = R.res(WL + "/security-profiles")
        res.set(id=find(res, a[1]), **{"wpa2-pre-shared-key": a[2]})
        return f"✅ Password WiFi profile {a[1]} diubah"
    return generic(WL, a, ["name", "ssid", "disabled"], "", "name") or "Format: ketik .help"


def c_ppp(a):
    if not a:
        return table(R.res("/ppp/secret").get(), ["name", "service", "profile", "disabled"], "🔑 PPP Secret")
    if a[0].lower() == "add" and len(a) >= 3:
        kw = {"name": a[1], "password": a[2], "service": "pppoe"}
        if len(a) > 3:
            kw["profile"] = a[3]
        R.res("/ppp/secret").add(**kw)
        return f"✅ PPP user {a[1]} dibuat"
    return generic("/ppp/secret", a, [], "", "name") or "Format: .ppp add <user> <pass> [profile]"


def c_pppoe(a):
    act = R.res("/ppp/active")
    if not a:
        return table(act.get(), ["name", "address", "uptime", "caller-id"], "🔌 PPPoE aktif")
    if a[0].lower() == "kick" and len(a) > 1:
        act.remove(id=find(act, a[1]))
        return f"✅ {a[1]} di-kick"
    return "Format: .pppoe | .pppoe kick <user>"


def c_static(a):
    if not a:
        return "Format: .static <ip>  (ubah lease DHCP jadi static)"
    rows = R.res("/ip/dhcp-server/lease").get(address=a[0])
    if not rows:
        return "Lease DHCP untuk IP itu tidak ditemukan"
    R.api().get_binary_resource("/").call(
        "ip/dhcp-server/lease/make-static", {"numbers": rows[0]["id"].encode()})
    return f"✅ {a[0]} dijadikan static"


def c_bypass(a):
    path = "/ip/hotspot/ip-binding"
    if len(a) >= 2 and a[0].lower() == "add":
        if not MAC_RE.match(a[1]):
            return "MAC tidak valid. Contoh: AA:BB:CC:DD:EE:FF"
        kw = {"mac-address": a[1].upper(), "type": "bypassed"}
        if len(a) > 2:
            kw["comment"] = " ".join(a[2:])
        R.res(path).add(**kw)
        return f"🔓 {a[1].upper()} di-bypass hotspot"
    return (generic(path, a, ["mac-address", "address", "type", "comment"], "🔓 IP Binding", "mac-address")
            or "Format: .bypass | .bypass add <mac> [ket] | .bypass del <no>")


def c_service(a):
    if len(a) > 1 and a[0].lower() in ("off", "del", "rm", "hapus"):
        res = R.res("/ip/service")
        rid = find(res, a[1])
        if rid in [r["id"] for r in res.get() if r.get("name") == "api"]:
            return "⛔ Service api tidak boleh dimatikan dari bot (koneksi bot akan putus)."
    return (generic("/ip/service", a, ["name", "port", "address", "disabled"], "🛠 Service")
            or "Format: .service [on|off <nama>]")


def c_clock(a):
    res = R.res("/system/clock")
    if len(a) >= 2 and a[0].lower() == "tz":
        res.set(**{"time-zone-name": a[1]})
        return f"✅ Zona waktu -> {a[1]}"
    d = res.get()[0]
    return f"{d.get('date')} {d.get('time')}  ({d.get('time-zone-name', '-')})\nUbah zona: .clock tz Asia/Jakarta"


def c_identity(a):
    res = R.res("/system/identity")
    if a:
        res.set(name=" ".join(a))
        return f"✅ Identity -> {' '.join(a)}"
    return "Identity: " + res.get()[0]["name"]


def c_script(a):
    if a[:1] == ["run"] and len(a) > 1:
        R.api().get_binary_resource("/").call("system/script/run", {"number": a[1].encode()})
        return f"▶️ Script {a[1]} dijalankan"
    if a:
        return "Format: .script (daftar) | .script run <nama>"
    return table(R.res("/system/script").get(), ["name", "last-started", "run-count"], "📜 Script")


FW, NAT = "/ip/firewall/filter", "/ip/firewall/nat"
SAFE_EXTRA = {"chain", "action", "comment", "place-before", "disabled", "log", "log-prefix"}
FW_USAGE = ("Format: .fw | .fw add <chain> <action> [kunci=nilai ...] | .fw del|on|off <no>\n"
            "        .fw move <no> <no-tujuan> | .fw comment <no> <teks> | .fw stat")


def first_static(rules):
    return next((r for r in rules if r.get("dynamic") != "true"), None)


def add_top(path, **kw):
    """Tambah rule di posisi paling atas (sebelum rule statis pertama)."""
    res = R.res(path)
    top = first_static(res.get())
    if top:
        kw["place-before"] = top["id"]
    res.add(**kw)


def rule_line(i, r):
    parts = [str(r.get("chain", "")), str(r.get("action", ""))]
    for k, lab in (("protocol", ""), ("src-address", "src="), ("dst-address", "dst="),
                   ("src-address-list", "srclist="), ("dst-address-list", "dstlist="),
                   ("src-mac-address", "mac="), ("in-interface", "in="), ("out-interface", "out="),
                   ("dst-port", "port="), ("to-addresses", "to="), ("to-ports", "toport=")):
        if r.get(k):
            parts.append(f"{lab}{r[k]}")
    flag = " [OFF]" if r.get("disabled") == "true" else ""
    note = f" # {r['comment']}" if r.get("comment") else ""
    return f"{i}. " + " ".join(parts) + flag + note


def c_rule(path, a, title):
    """list / add / move / comment / stat / del / on / off untuk filter dan NAT. None bila tidak dikenal."""
    res = R.res(path)
    if not a:
        rows = res.get()
        return title + "\n" + ("\n".join(rule_line(i, r) for i, r in enumerate(rows)) or "(kosong)")
    sub = a[0].lower()
    if sub == "stat":
        rows = res.get()
        return title + " (counter)\n" + ("\n".join(
            f"{i}. {r.get('chain')} {r.get('action')} | {r.get('packets', '0')} pkt | "
            f"{int(r.get('bytes', 0)) // 1024} KB | {r.get('comment', '')}"
            for i, r in enumerate(rows)) or "(kosong)")
    if sub == "add" and len(a) >= 3:
        kw = {"chain": a[1], "action": a[2].lower()}
        for t in a[3:]:
            if "=" not in t:
                return f'Argumen "{t}" harus berbentuk kunci=nilai, contoh: src-address=192.168.88.50'
            k, v = t.split("=", 1)
            kw[k] = v
        if path == FW and kw["action"] in ("drop", "reject"):
            if not set(kw) - SAFE_EXTRA:
                return "⛔ Rule drop/reject tanpa kondisi akan memblokir semua trafik. Tambahkan kondisi, mis. src-address=..."
            if kw["chain"] == "input" and str(R.cfg.get("port", "8728")) in re.split(r"[,\-]", kw.get("dst-port", "")):
                return "⛔ Rule ini akan memblokir port API yang dipakai bot."
        kw.setdefault("comment", "telegram-bot")
        res.add(**kw)
        return "✅ Rule ditambahkan di posisi paling bawah. Atur urutan: move <no> <no-tujuan>"
    if sub == "move" and len(a) >= 3:
        rid, dest = find(res, a[1], "comment"), find(res, a[2], "comment")
        R.api().get_binary_resource("/").call(
            path.strip("/") + "/move", {"numbers": rid.encode(), "destination": dest.encode()})
        return f"✅ Rule {a[1]} dipindah ke sebelum rule {a[2]}"
    if sub == "comment" and len(a) >= 3:
        res.set(id=find(res, a[1], "comment"), comment=" ".join(a[2:]))
        return "✅ Komentar diubah"
    if sub in ("del", "rm", "hapus", "on", "off") and len(a) > 1:
        return generic(path, a, [], "", "comment")
    return None


def c_fw(a):
    return c_rule(FW, a, "🔥 Firewall filter") or FW_USAGE


def c_nat(a):
    r = c_rule(NAT, a, "🔁 NAT")
    if r:
        return r
    if a[0].lower() == "masq" and len(a) >= 2:
        if a[1] not in [i["name"] for i in R.res("/interface").get()]:
            return f'Interface "{a[1]}" tidak ditemukan'
        res = R.res(NAT)
        if any(x.get("action") == "masquerade" and x.get("out-interface") == a[1] for x in res.get()):
            return "Rule masquerade untuk interface itu sudah ada"
        res.add(chain="srcnat", action="masquerade", comment="telegram-bot masq", **{"out-interface": a[1]})
        return f"✅ Masquerade lewat {a[1]} (internet sharing)"
    return ("Format: .nat | .nat add <chain> <action> [kunci=nilai ...] | .nat del|on|off <no>\n"
            "        .nat masq <iface-keluar> | .nat move/comment/stat")


def wan_iface():
    """Tebak interface WAN dari default route."""
    for r in R.res("/ip/route").get(**{"dst-address": "0.0.0.0/0"}):
        m = re.search(r"via\s+(\S+)\s*$", str(r.get("gateway-status", "")))
        if m:
            return m.group(1)
    return None


def c_forward(a):
    res = R.res(NAT)
    if not a:
        rows = [(i, r) for i, r in enumerate(res.get()) if r.get("chain") == "dstnat"]
        return ("↪️ Port forward (nomor = nomor di .nat, hapus: .forward del <no>)\n"
                + ("\n".join(rule_line(i, r) for i, r in rows) or "(kosong)"))
    if a[0].lower() in ("del", "on", "off"):
        return generic(NAT, a, [], "", "comment") or "Format: .forward del|on|off <no>"
    usage = ("Format: .forward <port-luar> <ip[:port]> [tcp|udp] [wan=<iface>]\n"
             "Contoh: .forward 8080 192.168.88.20:80\n        .forward 3389 192.168.88.30 tcp wan=ether1")
    if len(a) < 2 or not re.fullmatch(r"\d{1,5}", a[0]):
        return usage
    ip, _, tport = a[1].partition(":")
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return "IP tujuan tidak valid.\n" + usage
    proto, wan = "tcp", None
    for t in a[2:]:
        if t.lower() in ("tcp", "udp"):
            proto = t.lower()
        elif t.lower().startswith("wan="):
            wan = t[4:]
    wan = wan or wan_iface()
    kw = {"chain": "dstnat", "action": "dst-nat", "protocol": proto, "dst-port": a[0],
          "to-addresses": ip, "to-ports": tport or a[0], "comment": f"telegram-bot fwd {a[0]}->{a[1]}"}
    if wan:
        kw["in-interface"] = wan
    res.add(**kw)
    note = f"masuk lewat {wan}" if wan else "⚠️ tanpa in-interface, trafik LAN ke port ini ikut dialihkan (isi wan=<iface>)"
    return (f"✅ Forward {proto.upper()} {a[0]} -> {ip}:{tport or a[0]} ({note})\n"
            "Pastikan chain forward tidak memblokir trafik ini.")


def c_blockport(a):
    if len(a) < 2 or a[0].lower() not in ("tcp", "udp") or not re.fullmatch(r"\d{1,5}([\-,]\d{1,5})*", a[1]):
        return ("Format: .blockport <tcp|udp> <port> [src-ip]\n"
                "Contoh: .blockport tcp 23\n        .blockport udp 53 192.168.88.50")
    kw = {"chain": "forward", "action": "drop", "protocol": a[0].lower(), "dst-port": a[1],
          "comment": "telegram-bot blockport"}
    if len(a) > 2:
        kw["src-address"] = a[2]
    add_top(FW, **kw)
    return f"⛔ {a[0].upper()} port {a[1]} diblokir" + (f" untuk {a[2]}" if len(a) > 2 else " (semua klien)")


def c_blockmac(a):
    if not a or not MAC_RE.match(a[0]):
        return "Format: .blockmac <AA:BB:CC:DD:EE:FF>"
    add_top(FW, chain="forward", action="drop", comment="telegram-bot blockmac",
            **{"src-mac-address": a[0].upper()})
    return f"⛔ MAC {a[0].upper()} diblokir"


def c_unblockmac(a):
    if not a or not MAC_RE.match(a[0]):
        return "Format: .unblockmac <AA:BB:CC:DD:EE:FF>"
    fw = R.res(FW)
    rows = [r for r in fw.get(**{"src-mac-address": a[0].upper()})
            if str(r.get("comment", "")).startswith("telegram-bot")]
    for r in rows:
        fw.remove(id=r["id"])
    return f"✅ {a[0].upper()} dibuka" if rows else "Tidak ada blokir bot untuk MAC itu"


def c_blocksite(a):
    al = R.res("/ip/firewall/address-list")
    if not a:
        return table(al.get(list="bot-blocksite"), ["address", "comment"], "🚫 Situs diblokir")
    dom = a[0].lower()
    if not HOST_RE.match(dom) or "." not in dom:
        return "Domain tidak valid. Contoh: .blocksite facebook.com"
    al.add(list="bot-blocksite", address=dom, comment="telegram-bot")
    if not any(r.get("dst-address-list") == "bot-blocksite" for r in R.res(FW).get()):
        add_top(FW, chain="forward", action="drop", comment="telegram-bot blocksite",
                **{"dst-address-list": "bot-blocksite"})
    dns = "DNS static ✅"
    try:
        R.res("/ip/dns/static").add(regexp=".*" + re.escape(dom), address="127.0.0.1",
                                    comment="telegram-bot blocksite")
    except routeros_api.exceptions.RouterOsApiCommunicationError as e:
        dns = f"DNS static ⚠️ ({scrub(e)[:60]})"
    return f"🚫 {dom} diblokir (firewall ✅, {dns})"


def c_unblocksite(a):
    if not a:
        return "Format: .unblocksite <domain>"
    dom = a[0].lower()
    al = R.res("/ip/firewall/address-list")
    rows = al.get(list="bot-blocksite", address=dom)
    for r in rows:
        al.remove(id=r["id"])
    dns = R.res("/ip/dns/static")
    rx = ".*" + re.escape(dom)
    for r in dns.get():
        if r.get("comment") == "telegram-bot blocksite" and r.get("regexp") == rx:
            dns.remove(id=r["id"])
    return f"✅ {dom} dibuka" if rows else "Domain tidak ada di daftar blokir situs"


VERBS = {"print", "add", "remove", "set", "enable", "disable"}


# ---- tampilan ala terminal MikroTik untuk .cmd ... print ----------------------------
FLAGS_STD = [("disabled", "X", "disabled"), ("invalid", "I", "invalid"), ("dynamic", "D", "dynamic")]
FLAGS_IF = [("dynamic", "D", "dynamic"), ("disabled", "X", "disabled"), ("running", "R", "running"), ("slave", "S", "slave")]
FLAGS_RT = [("disabled", "X", "disabled"), ("active", "A", "active"), ("dynamic", "D", "dynamic"),
            ("connect", "C", "connect"), ("static", "S", "static")]
FLAGS = {"/interface": FLAGS_IF, "/interface/wireless": FLAGS_IF, "/interface/ethernet": FLAGS_IF,
         "/interface/bridge": FLAGS_IF, "/interface/vlan": FLAGS_IF, "/ip/route": FLAGS_RT}
# kolom ringkas supaya muat di layar HP (pakai show=a,b,c atau "detail" untuk lebih lengkap)
COLS = {
    "/interface": ["name", "type", "mac-address"],
    "/interface/wireless": ["name", "ssid", "frequency"],
    "/interface/wireless/registration-table": ["mac-address", "interface", "signal-strength"],
    "/interface/bridge": ["name", "protocol-mode"],
    "/interface/bridge/port": ["interface", "bridge"],
    "/interface/vlan": ["name", "vlan-id", "interface"],
    "/ip/address": ["address", "network", "interface"],
    "/ip/route": ["dst-address", "gateway", "distance"],
    "/ip/arp": ["address", "mac-address", "interface"],
    "/ip/dhcp-server": ["name", "interface", "address-pool"],
    "/ip/dhcp-server/lease": ["address", "mac-address", "host-name"],
    "/ip/pool": ["name", "ranges"],
    "/ip/service": ["name", "port", "address"],
    "/ip/neighbor": ["address", "identity", "interface"],
    "/ip/dns/static": ["name", "address"],
    "/ip/firewall/address-list": ["list", "address", "timeout"],
    "/ip/hotspot": ["name", "interface", "profile"],
    "/ip/hotspot/active": ["user", "address", "uptime"],
    "/ip/hotspot/user": ["name", "profile", "uptime"],
    "/ip/hotspot/user/profile": ["name", "rate-limit", "shared-users"],
    "/ip/hotspot/ip-binding": ["mac-address", "address", "type"],
    "/ppp/secret": ["name", "service", "profile"],
    "/ppp/active": ["name", "address", "uptime"],
    "/queue/simple": ["name", "target", "max-limit"],
    "/user": ["name", "group", "address"],
    "/system/script": ["name", "run-count"],
    "/system/scheduler": ["name", "interval", "run-count"],
    "/system/package": ["name", "version"],
    "/file": ["name", "type", "size"],
}
PRIORITY = ["name", "list", "user", "address", "dst-address", "src-address", "interface",
            "mac-address", "type", "gateway", "status", "comment"]
RULE_MENUS = ("filter", "nat", "mangle", "raw")
COUNTERS = re.compile(r"^(fp-)?(rx|tx)-|link-downs|queue-drop")


def prop(k, v):
    return f'{k}="{v}"' if (v == "" or " " in v) else f"{k}={v}"


def term_flags(rows, fmap):
    return ["".join(f for k, f, _ in fmap if r.get(k) == "true") for r in rows]


def term_legend(fmap):
    return "Flags: " + ", ".join(f"{f} - {n}" for _, f, n in fmap)


def term_table(rows, cols, fmap):
    flags = term_flags(rows, fmap)
    fw, iw = max(len(f) for f in flags), len(str(len(rows) - 1))
    cells = [[str(r.get(c, "")) for c in cols] for r in rows]
    w = [max([len(c)] + [len(x[i]) for x in cells]) for i, c in enumerate(cols)]

    def line(pref, vals):
        return pref + "  ".join(v.ljust(w[i]) for i, v in enumerate(vals)).rstrip()
    out = [term_legend(fmap), line(" " + "#".rjust(iw) + " " + " " * fw + " ", [c.upper() for c in cols])]
    for i, x in enumerate(cells):
        out.append(line(f" {str(i).rjust(iw)} {flags[i].ljust(fw)} ", x))
    return "\n".join(out)


def term_detail(rows, fmap, hide=()):
    flags = term_flags(rows, fmap)
    fw, iw = max(len(f) for f in flags), len(str(len(rows) - 1))
    skip = {"id", "comment"} | {k for k, _, _ in fmap} | set(hide)
    out = [term_legend(fmap)]
    for i, r in enumerate(rows):
        pref = f" {str(i).rjust(iw)} {flags[i].ljust(fw)} "
        if r.get("comment"):
            out.append(pref + ";;; " + r["comment"])
            pref = " " * len(pref)
        first = [k for k in ("name", "chain", "action") if k in r]
        keys = first + [k for k in r if k not in skip and k not in first]
        props = " ".join(prop(k, str(r[k])) for k in keys
                         if k not in skip and r[k] != "" and not COUNTERS.search(k)
                         and not (k in ("log", "log-prefix") and r.get("log") != "true"))
        out.append(textwrap.fill(props, width=46, initial_indent=pref,
                                 subsequent_indent=" " * len(pref), break_long_words=False,
                                 break_on_hyphens=False))
    return "\n".join(out)


def term_print(path, rows, detail=False, count=False, show=None):
    if count:
        return str(len(rows))
    if not rows:
        return "(kosong)"
    if path == "/log":
        return "\n".join(f"{r.get('time', '')} {r.get('topics', '')} {r.get('message', '')}" for r in rows[-30:])
    if len(rows) == 1 and "id" not in rows[0]:  # menu tunggal, mis. /system resource
        items = list(rows[0].items())
        w = max(len(k) for k, _ in items)
        return "\n".join(f"{k:>{w}}: {v}" for k, v in items)
    fmap = FLAGS.get(path, FLAGS_STD)
    if path.startswith("/ip/firewall/") and path.rsplit("/", 1)[-1] in RULE_MENUS:
        return term_detail(rows, fmap, hide=("bytes", "packets"))
    if detail:
        return term_detail(rows, fmap)
    cols = show or [c for c in COLS.get(path, []) if any(c in r for r in rows)]
    if not cols:
        skip = {k for fm in (FLAGS_STD, FLAGS_IF, FLAGS_RT) for k, _, _ in fm} | {"id"}
        cols = [k for k in PRIORITY if any(r.get(k) for r in rows)][:4]
        cols += [k for k in rows[0] if k not in skip and k not in cols][:max(0, 4 - len(cols))]
    return term_table(rows, cols, fmap)


def clean_err(e):
    """Pesan error ala terminal: 'failure: ...' tanpa kode dan perintah mentah."""
    resp = e.args[1] if len(e.args) > 1 and isinstance(e.args[1], (bytes, str)) else None
    if resp:
        msg = resp.decode(errors="replace") if isinstance(resp, bytes) else resp
        return scrub(re.sub(r"\s*\(\d+\)$", "", msg))
    return scrub(e)


def _cmd(a):
    """Terjemahkan sintaks terminal MikroTik ke panggilan API."""
    path, kv, pos, verb = [], {}, [], None
    for t in a:
        if verb is None and t.lower() in VERBS:
            verb = t.lower()
        elif verb is None:
            parts = [p for p in t.split("/") if p]
            if parts and parts[-1].lower() in VERBS:
                verb = parts.pop().lower()
            path += parts
        elif "=" in t:
            k, v = t.split("=", 1)
            kv[k] = v
        else:
            pos.append(t)
    if not verb or not path:
        return ("Contoh:\n.cmd /ip address print\n.cmd /interface print detail\n"
                ".cmd /ip route print where dst-address=0.0.0.0/0\n.cmd /interface print show=name,running\n"
                ".cmd /ip hotspot user add name=a password=b\n"
                "Verb didukung: " + ", ".join(sorted(VERBS)))
    full = "/" + "/".join(path)
    res = R.res(full)
    if verb == "print":
        show = kv.pop("show", None)
        rows = res.get(**kv)
        return term_print(full, rows, "detail" in pos, "count-only" in pos, show.split(",") if show else None)
    if verb == "add":
        res.add(**kv)
        return "✅ add OK"
    ident = pos[0] if pos else kv.pop("numbers", None)
    if verb == "set" and not ident:
        res.set(**kv)
        return "✅ set OK"
    if not ident:
        return "Sebutkan nomor/nama, contoh: .cmd /ip address remove 0"
    rid = find(res, ident)
    if verb == "remove":
        res.remove(id=rid)
    elif verb == "set":
        res.set(id=rid, **kv)
    else:
        res.set(id=rid, disabled="true" if verb == "disable" else "false")
    return f"✅ {verb} OK"


def c_cmd(a):
    try:
        return _cmd(a)
    except routeros_api.exceptions.RouterOsApiCommunicationError as e:
        return "failure: " + clean_err(e)


# ---- batch (paste banyak perintah) & panduan untuk AI -------------------------------
AI_PROMPT = """Kamu asisten konfigurasi MikroTik (RouterOS 6). Aku mengontrol router lewat bot Telegram yang hanya mengerti perintah di DAFTAR PERINTAH di bawah.

ATURAN JAWABAN:
- Jawab HANYA dengan perintah, satu per baris, diawali titik. Tanpa penjelasan, tanpa nomor urut, tanpa tanda kutip kode.
- Pakai hanya perintah dari daftar. Kalau tidak ada yang cocok, pakai .cmd diikuti sintaks terminal MikroTik (verb: print, add, remove, set, enable, disable).
- Untuk del/on/off/move pakai nama, alamat, atau komentar rule, jangan nomor (kamu tidak tahu nomornya).
- Jangan pernah membuat .reboot atau menghapus sesuatu kalau aku tidak memintanya dengan jelas.
- Kalau informasi kurang (nama interface, IP, dll), balas satu pertanyaan singkat, bukan perintah.

DAFTAR PERINTAH:
{help}

INFO ROUTER:
{snapshot}

PERMINTAANKU:
"""
FAIL_PREFIX = ("❌", "failure:", "⛔", "Format", "Perintah tidak dikenal", "Argumen", "Sebutkan", "Contoh:",
               'Interface "', "IP tujuan", "MAC tidak", "Domain tidak", "Password WiFi minimal", "Lease DHCP untuk")


def is_fail(res):
    return str(res).startswith(FAIL_PREFIX)


def clean_line(line):
    """Buang sisa format dari jawaban AI: backtick, bullet, nomor urut, '$'."""
    line = line.strip().strip("`").strip()
    return re.sub(r"^(?:[-*•>]\s+|\d+[.)]\s+|\$\s*)", "", line)


def normalize(line):
    """Baris '/ip address add ...' (sintaks RouterOS mentah) dijalankan lewat .cmd."""
    if line.startswith("/"):
        parts = line.split()
        name = parts[0].lstrip("/").split("@")[0].lower()
        if len(parts) == 1 and (name in CMDS):
            return "." + name
        return ".cmd " + line
    return line


def snapshot():
    ifs = ", ".join(f"{r['name']}({r.get('type', '')})" for r in R.res("/interface").get())
    addrs = ", ".join(f"{r['address']}@{r['interface']}" for r in R.res("/ip/address").get())
    prof = ", ".join(r["name"] for r in R.res("/ip/hotspot/user/profile").get())
    return f"Interface: {ifs}\nIP address: {addrs}\nProfil hotspot: {prof or '-'}"


def c_prompt(a):
    snap = snapshot() if a[:1] == ["router"] else "(tidak disertakan; tulis nama interface/IP sendiri di permintaanmu)"
    return AI_PROMPT.replace("{help}", HELP).replace("{snapshot}", snap)


CMDS = {
    "help": lambda a: HELP, "menu": lambda a: HELP, "start": lambda a: HELP,
    "info": c_info, "ip": c_ip, "hotspot": c_hotspot, "hs": c_hotspot,
    "cek": c_cek, "cekip": c_cek,
    "ping": lambda a: ping(a[0]) if a else "Format: .ping <host>",
    "dhcp": lister("/ip/dhcp-server/lease", ["address", "mac-address", "host-name", "status"], "📡 DHCP Lease", "address"),
    "arp": lister("/ip/arp", ["address", "mac-address", "interface"], "ARP", "address"),
    "iface": lister("/interface", ["name", "type", "running", "disabled"], "🔌 Interface"),
    "nat": c_nat, "fw": c_fw, "forward": c_forward, "fwd": c_forward,
    "blockport": c_blockport, "blockmac": c_blockmac, "unblockmac": c_unblockmac,
    "blocksite": c_blocksite, "unblocksite": c_unblocksite,
    "route": c_route, "queue": c_queue, "block": c_block, "unblock": c_unblock,
    "dns": c_dns, "log": c_log, "backup": c_backup, "reboot": c_reboot, "cmd": c_cmd,
    "status": c_info, "traffic": c_traffic, "bw": c_traffic, "voucher": c_voucher, "vc": c_voucher,
    "wifi": c_wifi, "ppp": c_ppp, "pppoe": c_pppoe, "static": c_static, "bypass": c_bypass,
    "neighbor": lambda a: table(R.res("/ip/neighbor").get(),
                                ["address", "mac-address", "identity", "interface", "platform"], "🛰 Neighbor"),
    "service": c_service, "clock": c_clock, "identity": c_identity, "script": c_script,
    "prompt": c_prompt,
    "bridge": lister("/interface/bridge/port", ["interface", "bridge", "disabled"], "🌉 Bridge port", "interface"),
}


def execute(text):
    try:
        a = shlex.split(text.strip())
    except ValueError:
        a = text.split()
    name = a[0].lstrip("./").split("@")[0].lower()
    fn = CMDS.get(name)
    if not fn:
        return "Perintah tidak dikenal. Ketik .help"
    for attempt in (0, 1):
        try:
            return fn(a[1:]) or "OK"
        except (OSError, routeros_api.exceptions.RouterOsApiConnectionError) as e:
            R.reset()
            if attempt:
                return f"❌ Tidak bisa terhubung ke MikroTik: {scrub(e)}"
        except Exception as e:
            return f"❌ {clean_err(e)}"


# ------------------------------------------------------------------ Telegram
def chunks(text, n=3900):
    """Pecah pesan panjang per baris supaya tabel tidak terpotong di tengah baris."""
    out, cur = [], ""
    for line in text.split("\n"):
        while len(line) > n:
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:n])
            line = line[n:]
        if len(cur) + len(line) + 1 > n and cur:
            out.append(cur)
            cur = ""
        cur += ("\n" if cur else "") + line
    return out + [cur] if cur else out or [""]


class Bot(threading.Thread):
    def __init__(self, cfg, log):
        super().__init__(daemon=True)
        self.log, self.stop_ev = log, threading.Event()
        self.token = str(cfg["token"])
        self.pending = {}
        self.admins = {x.strip() for x in str(cfg["admins"]).split(",") if x.strip()}
        self.url = f"https://api.telegram.org/bot{cfg['token']}/"

    def err(self, e):  # sembunyikan token dari pesan error (URL berisi token)
        return scrub(str(e).replace(self.token, "***"))

    def send(self, chat, text):
        for part in chunks(text):
            requests.post(self.url + "sendMessage", timeout=20, json={
                "chat_id": chat, "parse_mode": "HTML", "text": "<pre>" + esc(part) + "</pre>"})

    def run(self):
        offset = 0
        try:  # lewati pesan lama agar perintah basi tidak dieksekusi
            old = requests.get(self.url + "getUpdates", params={"offset": -1}, timeout=15).json()
            if old.get("ok") and old["result"]:
                offset = old["result"][-1]["update_id"] + 1
            elif not old.get("ok"):
                self.log(f"Telegram error: {old.get('description')}")
                return
        except Exception as e:
            self.log(f"Gagal konek Telegram: {self.err(e)}")
            return
        self.log("Bot berjalan. Kirim .help di Telegram.")
        while not self.stop_ev.is_set():
            try:
                r = requests.get(self.url + "getUpdates", timeout=35,
                                 params={"timeout": 25, "offset": offset}).json()
                if not r.get("ok"):
                    self.log(f"Telegram error: {r.get('description')}")
                    time.sleep(5)
                    continue
                for u in r["result"]:
                    offset = u["update_id"] + 1
                    self.handle(u.get("message") or {})
            except Exception as e:
                self.log(f"Koneksi Telegram: {self.err(e)}")
                time.sleep(5)
        self.log("Bot berhenti.")

    def handle(self, m):
        lines = [normalize(clean_line(x)) for x in (m.get("text") or "").split("\n")]
        lines = [x for x in lines if len(x) > 1 and x.startswith(".")]
        if not lines:
            return
        uid, chat = str(m["from"]["id"]), m["chat"]["id"]
        cmd = lines[0][1:].split()[0].lower()
        if cmd == "id" and len(lines) == 1:
            return self.send(chat, f"ID kamu: {uid}")
        if uid not in self.admins:
            self.log(f"DITOLAK {uid}: .{cmd}")
            return self.send(chat, f"⛔ Tidak diizinkan. ID kamu: {uid}")
        if len(lines) > 1:
            return self.queue_batch(uid, chat, lines)
        if cmd in ("ya", "yes"):
            return self.run_batch(uid, chat)
        if cmd in ("batal", "cancel"):
            self.pending.pop(uid, None)
            return self.send(chat, "Dibatalkan.")
        self.log(f"{uid}: .{cmd}")  # argumen tidak dilog (bisa berisi password)
        out = execute(lines[0])
        if out:
            self.send(chat, out)

    def queue_batch(self, uid, chat, lines):
        if len(lines) > 25:
            return self.send(chat, "⛔ Maksimal 25 perintah sekali kirim.")
        if any(x[1:].split()[0].lower() == "reboot" for x in lines):
            return self.send(chat, "⛔ .reboot tidak boleh ada di dalam batch. Kirim terpisah.")
        self.pending[uid] = (time.time(), lines)
        self.log(f"{uid}: batch {len(lines)} perintah menunggu konfirmasi")
        self.send(chat, f"📋 {len(lines)} perintah akan dijalankan berurutan (berhenti jika ada yang gagal):\n"
                  + "\n".join(f"{i}. {x[:70]}" for i, x in enumerate(lines, 1))
                  + "\n\nBalas .ya untuk menjalankan atau .batal untuk membatalkan (berlaku 5 menit).")

    def run_batch(self, uid, chat):
        ts, lines = self.pending.pop(uid, (0, []))
        if not lines or time.time() - ts > 300:
            return self.send(chat, "Tidak ada batch yang menunggu (atau sudah kedaluwarsa).")
        self.log(f"{uid}: menjalankan batch {len(lines)} perintah")
        out = []
        for i, x in enumerate(lines, 1):
            res = execute(x) or "OK"
            out.append(f"▶ {i}. {x[:70]}\n{res}")
            if is_fail(res):
                out.append(f"⏹ Berhenti di perintah {i}. {len(lines) - i} perintah sisanya tidak dijalankan.")
                break
        else:
            out.append(f"✅ Selesai, {len(lines)} perintah dijalankan.")
        self.send(chat, "\n\n".join(out))


# ------------------------------------------------------------------ GUI
# Logo (PNG, base64) supaya jendela punya ikon tanpa file tambahan. Sumber: assets/logo.svg
LOGO_64 = (
    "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"
    "xJd2xlPjfwyClWSoFN0sAAAAAElFTkSuQmCC"
)
LOGO_44 = (
    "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"
)


def main():
    import ctypes
    import tkinter as tk
    from tkinter import messagebox, ttk

    # Palet: hitam keunguan, ungu gelap, satu aksen violet
    BG, FIELD, RAISED, LINE = "#09060F", "#1A1030", "#2A1750", "#2B1D4A"
    VIOLET, VIOLET_HI, ORCHID = "#7C3AED", "#8B5CF6", "#A78BFA"
    TEXT, MUTED, OK, BAD, WARN = "#E9E3FA", "#8E82AD", "#4ADE80", "#F87171", "#FBBF24"
    UI, UI_B, UI_S = ("Segoe UI", 10), ("Segoe UI Semibold", 10), ("Segoe UI", 9)

    cfg = load_cfg()
    R.cfg = cfg
    root = tk.Tk()
    root.title("MikroTik Telegram Bot")
    root.configure(bg=BG)
    root.icon_img, root.logo_img = tk.PhotoImage(data=LOGO_64), tk.PhotoImage(data=LOGO_44)  # simpan referensi
    try:
        root.iconphoto(True, root.icon_img)
    except tk.TclError:
        pass
    w, h = 680, 700
    root.geometry(f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{max(0, (root.winfo_screenheight() - h) // 2 - 20)}")
    try:  # title bar gelap (Windows 10/11)
        root.update()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(ctypes.c_int(1)), 4)
        root.update()
    except Exception:
        pass

    st = ttk.Style()
    st.theme_use("clam")
    st.configure("Vertical.TScrollbar", background=RAISED, troughcolor="#0D0818", bordercolor="#0D0818",
                 arrowcolor=ORCHID, lightcolor=RAISED, darkcolor=RAISED, relief="flat")
    st.map("Vertical.TScrollbar", background=[("active", VIOLET)])
    st.configure("V.TCheckbutton", background=BG, foreground=TEXT, font=UI, focuscolor=BG,
                 indicatorbackground=FIELD, indicatorforeground="#FFFFFF",
                 upperbordercolor="#5B4A8A", lowerbordercolor="#5B4A8A")
    st.map("V.TCheckbutton", background=[("active", BG)],
           indicatorbackground=[("selected", VIOLET), ("!selected", FIELD)])

    logq, bot, fields = queue.Queue(), {"t": None, "state": None}, {}

    def log(msg, tag=None):
        if tag is None:
            if msg.startswith("✔"):
                tag = "ok"
            elif msg.startswith(("✘", "Gagal", "Telegram error", "Koneksi Telegram")):
                tag = "bad"
            elif msg.startswith("DITOLAK"):
                tag = "warn"
            elif msg.startswith("Bot "):
                tag = "info"
        logq.put((time.strftime("%H:%M:%S"), msg, tag))

    # ---- header: satu-satunya elemen yang dibuat mencolok
    head = tk.Canvas(root, height=80, bg=BG, highlightthickness=0)
    head.pack(fill="x")
    head.create_image(24, 40, anchor="w", image=root.logo_img)
    head.create_text(80, 30, anchor="w", text="MikroTik Telegram Bot", fill="#FFFFFF", font=("Segoe UI Semibold", 18))
    head.create_text(81, 56, anchor="w", text="Atur router MikroTik dari chat Telegram", fill="#C4B5FD", font=UI)
    head.create_rectangle(0, 78, 4000, 80, fill=VIOLET, outline=VIOLET)
    dot = head.create_oval(0, 0, 0, 0, fill=MUTED, outline="")
    stxt = head.create_text(0, 0, anchor="e", text="Bot mati", fill=TEXT, font=UI_B)

    def layout_status():
        head.coords(stxt, head.winfo_width() - 26, 30)
        x0 = head.bbox(stxt)[0]
        head.coords(dot, x0 - 18, 25, x0 - 8, 35)

    def set_status(text, color):
        head.itemconfig(stxt, text=text)
        head.itemconfig(dot, fill=color)
        layout_status()

    def paint(_=None):
        head.delete("g")
        wd, a, b = max(head.winfo_width(), 1), (9, 6, 15), (40, 18, 86)
        for x in range(0, wd, 3):
            c = "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * x / wd) for i in range(3))
            head.create_rectangle(x, 0, x + 3, 78, fill=c, outline=c, tags="g")
        head.tag_lower("g")
        layout_status()
    head.bind("<Configure>", paint)

    # ---- footer (dipasang dulu supaya selalu di dasar jendela)
    foot = tk.Frame(root, bg=BG)
    foot.pack(side="bottom", fill="x")
    tk.Frame(foot, bg=LINE, height=1).pack(fill="x")
    cr = tk.Frame(foot, bg=BG)
    cr.pack(pady=8)
    tk.Label(cr, text="Credit by ", bg=BG, fg=MUTED, font=UI_S).pack(side="left")
    tk.Label(cr, text="Fardan", bg=BG, fg=ORCHID, font=("Segoe UI Semibold", 9)).pack(side="left")

    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True, padx=26, pady=(8, 0))

    def section(title, action=None, extra=None):
        f = tk.Frame(body, bg=BG)
        f.pack(fill="x", pady=(8, 0))
        row = tk.Frame(f, bg=BG)
        row.pack(fill="x")
        tk.Label(row, text=title, bg=BG, fg=ORCHID, font=("Segoe UI Semibold", 12)).pack(side="left")
        if action:
            lb = tk.Label(row, text=action[0], bg=BG, fg=MUTED, font=UI_S, cursor="hand2")
            lb.pack(side="right")
            lb.bind("<Button-1>", lambda e: action[1]())
            lb.bind("<Enter>", lambda e: lb.config(fg=ORCHID))
            lb.bind("<Leave>", lambda e: lb.config(fg=MUTED))
        if extra:
            extra(row)
        tk.Frame(row, bg=LINE, height=1).pack(side="left", fill="x", expand=True, padx=(12, 12), pady=(3, 0))
        return f

    def cell(parent, label, key, show="", hint=None):
        c = tk.Frame(parent, bg=BG)
        top = tk.Frame(c, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text=label, bg=BG, fg=MUTED, font=UI_S).pack(side="left")
        if hint:
            tk.Label(top, text=hint, bg=BG, fg="#6B5E8C", font=("Segoe UI", 8)).pack(side="right")
        v = tk.StringVar(value=str(cfg[key]))
        fields[key] = v
        e = tk.Entry(c, textvariable=v, show=show, bg=FIELD, fg=TEXT, insertbackground=ORCHID,
                     selectbackground=VIOLET, selectforeground="#FFFFFF", relief="flat", bd=0,
                     highlightthickness=1, highlightbackground=LINE, highlightcolor=VIOLET, font=UI)
        e.pack(fill="x", ipady=5, pady=(3, 0))
        if show:
            t = tk.Label(c, text="Lihat", bg=FIELD, fg=ORCHID, font=("Segoe UI", 8), cursor="hand2")
            t.place(in_=e, relx=1, x=-10, rely=0.5, anchor="e")

            def flip(_=None, e=e, t=t):
                hidden = e.cget("show") != ""
                e.config(show="" if hidden else "•")
                t.config(text="Sembunyikan" if hidden else "Lihat")
            t.bind("<Button-1>", flip)
        return c

    s1 = section("Telegram")
    cell(s1, "Bot token", "token", "•", "dibuat lewat @BotFather").pack(fill="x", pady=(6, 0))
    cell(s1, "ID Telegram admin", "admins", hint="kirim .id ke bot untuk melihat ID, pisah koma").pack(fill="x", pady=(8, 0))

    ssl_v = tk.BooleanVar(value=bool(cfg["ssl"]))
    s2 = section("MikroTik", extra=lambda r: ttk.Checkbutton(
        r, text="Pakai API-SSL (port 8729)", variable=ssl_v, style="V.TCheckbutton").pack(side="right"))
    g = tk.Frame(s2, bg=BG)
    g.pack(fill="x", pady=(6, 0))
    g.columnconfigure((0, 1), weight=1, uniform="c")
    cell(g, "IP router", "host").grid(row=0, column=0, sticky="new", padx=(0, 8))
    cell(g, "Port API (bawaan 8728)", "port").grid(row=0, column=1, sticky="new", padx=(8, 0))
    cell(g, "Username", "user").grid(row=1, column=0, sticky="new", padx=(0, 8), pady=(8, 0))
    cell(g, "Password", "password", "•").grid(row=1, column=1, sticky="new", padx=(8, 0), pady=(8, 0))

    # ---- aksi
    def apply():
        c = {k: v.get().strip() for k, v in fields.items()}
        c["ssl"] = ssl_v.get()
        save_cfg(c)
        R.cfg = c
        R.reset()
        return c

    def start():
        c = apply()
        if not c["token"] or not c["admins"]:
            return messagebox.showwarning("Data belum lengkap", "Isi Bot token dan ID Telegram admin dulu.")
        if bot["t"] and bot["t"].is_alive():
            return log("Bot masih berjalan atau sedang berhenti, tunggu sebentar.", "warn")
        bot["t"] = Bot(c, log)
        bot["t"].start()

    def stop():
        if bot["t"]:
            bot["t"].stop_ev.set()

    def save():
        apply()
        log("Pengaturan disimpan.", "dim")

    def test():
        apply()

        def job():
            try:
                log("✔ Terhubung ke MikroTik: " + c_info([]).splitlines()[0])
            except Exception as e:
                msg = f"✘ Gagal konek MikroTik: {scrub(e)}"
                if any(c in str(e) for c in ("10051", "10060", "10061")):
                    msg += "\n   PC belum satu jaringan dengan router. Atur IP PC ke 192.168.88.x dan cek kabel."
                elif "invalid user name or password" in str(e):
                    msg += "\n   Username atau password tidak cocok dengan user di MikroTik (cek: /user print)."
                elif "WRONG_VERSION_NUMBER" in str(e):
                    msg += "\n   Matikan centang API-SSL, atau pakai port 8729."
                log(msg)
        threading.Thread(target=job, daemon=True).start()

    bar = tk.Frame(body, bg=BG)
    bar.pack(fill="x", pady=(14, 0))

    def btn(text, cmd, kind="ghost"):
        base, hover, fg, edge = {
            "primary": (VIOLET, VIOLET_HI, "#FFFFFF", VIOLET),
            "ghost": (BG, RAISED, TEXT, LINE),
            "danger": (BG, "#2A0F1E", BAD, "#4A1B33")}[kind]
        b = tk.Button(bar, text=text, command=cmd, bg=base, fg=fg, activebackground=hover, activeforeground=fg,
                      relief="flat", bd=0, padx=18, pady=8, font=UI_B, cursor="hand2",
                      highlightthickness=1, highlightbackground=edge, highlightcolor=edge)
        b.bind("<Enter>", lambda e: b.config(bg=hover))
        b.bind("<Leave>", lambda e: b.config(bg=base))
        return b
    btn("Tes koneksi", test).pack(side="left")
    btn("Simpan", save).pack(side="left", padx=8)
    btn("Mulai bot", start, "primary").pack(side="right")
    btn("Berhenti", stop, "danger").pack(side="right", padx=8)

    # ---- log
    def clear():
        box.config(state="normal")
        box.delete("1.0", "end")
        box.config(state="disabled")

    s3 = section("Log", ("Bersihkan", clear))
    s3.pack_configure(fill="both", expand=True)
    lf = tk.Frame(s3, bg="#0D0818", highlightthickness=1, highlightbackground=LINE)
    lf.pack(fill="both", expand=True, pady=(6, 8))
    box = tk.Text(lf, bg="#0D0818", fg=TEXT, font=("Consolas", 9), relief="flat", bd=0, padx=12, pady=10,
                  wrap="word", state="disabled", height=7, highlightthickness=0, insertbackground=TEXT, selectbackground=VIOLET, cursor="arrow")
    sb = ttk.Scrollbar(lf, orient="vertical", command=box.yview)
    box.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    box.pack(side="left", fill="both", expand=True)
    for tag, color in (("ok", OK), ("bad", BAD), ("warn", WARN), ("info", ORCHID), ("dim", MUTED)):
        box.tag_config(tag, foreground=color)

    def pump():
        while not logq.empty():
            ts, msg, tag = logq.get()
            box.config(state="normal")
            box.insert("end", ts + "  ", "dim")
            box.insert("end", msg + "\n", (tag,) if tag else ())
            box.see("end")
            box.config(state="disabled")
        t = bot["t"]
        state = "off" if not (t and t.is_alive()) else ("stopping" if t.stop_ev.is_set() else "on")
        if state != bot["state"]:
            bot["state"] = state
            set_status(*{"on": ("Bot berjalan", OK), "stopping": ("Menghentikan...", WARN), "off": ("Bot mati", MUTED)}[state])
        root.after(300, pump)

    root.update_idletasks()
    need = max(root.winfo_reqheight(), 560)
    root.minsize(620, need)
    root.geometry(f"{w}x{need}+{(root.winfo_screenwidth() - w) // 2}+{max(0, (root.winfo_screenheight() - need) // 2 - 20)}")
    root.log = log
    log("Siap. Isi data, klik Tes koneksi, lalu Mulai bot.", "dim")
    root.protocol("WM_DELETE_WINDOW", lambda: (stop(), root.destroy()))
    pump()
    root.mainloop()


# ------------------------------------------------------------------ CLI / mode tanpa GUI
def setup_cli():
    """Isi config.json lewat terminal (untuk server tanpa layar)."""
    import getpass
    cfg = load_cfg()
    print(f"Pengaturan disimpan di: {CFG_FILE}\nTekan Enter untuk mempertahankan nilai di dalam [ ].\n")

    def ask(label, key, secret=False):
        cur = str(cfg.get(key, ""))
        shown = "tersimpan" if secret and cur else cur
        val = (getpass.getpass if secret else input)(f"{label} [{shown}]: ").strip()
        if val:
            cfg[key] = val
    ask("Bot token", "token", True)
    ask("ID Telegram admin (pisah koma)", "admins")
    ask("IP router", "host")
    ask("Port API", "port")
    ask("Username router", "user")
    ask("Password router", "password", True)
    ans = input(f"Pakai API-SSL? y/n [{'y' if cfg.get('ssl') else 'n'}]: ").strip().lower()
    if ans:
        cfg["ssl"] = ans in ("y", "ya", "yes")
    save_cfg(cfg)
    print("\nTersimpan. Tes dengan: --test   |   Jalankan dengan: --nogui")


def test_cli():
    cfg = load_cfg()
    R.cfg = cfg
    R.reset()
    try:
        print("✔ MikroTik :", c_info([]).splitlines()[0])
    except Exception as e:
        print("✘ MikroTik :", scrub(e))
    try:
        r = requests.get(f"https://api.telegram.org/bot{cfg['token']}/getMe", timeout=15).json()
        print("✔ Telegram : @" + r["result"]["username"] if r.get("ok") else "✘ Telegram : " + str(r.get("description")))
    except Exception as e:
        print("✘ Telegram :", str(e).replace(str(cfg["token"]), "***"))


def run_headless():
    import signal
    cfg = load_cfg()
    R.cfg = cfg
    R.reset()
    if not cfg["token"] or not str(cfg["admins"]).strip():
        sys.exit(f"Config belum lengkap. Isi token dan admins di {CFG_FILE} atau jalankan: --setup")

    def log(msg):
        print(time.strftime("%Y-%m-%d %H:%M:%S  ") + msg, flush=True)
    bot, done = Bot(cfg, log), threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: done.set())
    log(f"Mode tanpa GUI. Config: {CFG_FILE}")
    try:
        log("✔ Terhubung ke MikroTik: " + c_info([]).splitlines()[0])
    except Exception as e:
        log(f"✘ MikroTik belum terjangkau: {scrub(e)} (bot tetap jalan dan mencoba lagi saat ada perintah)")
    bot.start()
    while not done.is_set() and bot.is_alive():
        done.wait(0.5)
    bot.stop_ev.set()
    if not done.is_set():  # bot berhenti sendiri (mis. token salah / Telegram tidak terjangkau)
        sys.exit(1)
    log("Dihentikan.")


def cli():
    import argparse
    global CFG_FILE
    ap = argparse.ArgumentParser(prog="mikrotik_bot", description="MikroTik Telegram Bot")
    ap.add_argument("--nogui", "--headless", action="store_true", help="jalan tanpa jendela (server, Raspberry Pi, service)")
    ap.add_argument("--setup", action="store_true", help="isi config.json lewat terminal")
    ap.add_argument("--test", action="store_true", help="tes koneksi ke MikroTik dan Telegram, lalu keluar")
    ap.add_argument("--config", metavar="FILE", help="lokasi config.json (bawaan: di samping program)")
    a = ap.parse_args()
    if a.config:
        CFG_FILE = os.path.abspath(a.config)
    if a.setup:
        return setup_cli()
    if a.test:
        return test_cli()
    if a.nogui:
        return run_headless()
    main()


if __name__ == "__main__":
    cli()
