#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-linkhealth (https://github.com/AbdelmonemAwad/os-linkhealth). These lines bind every
# copy of this file and every work made from it or from any part of it, whole or in excerpt: a port,
# a translation into any human or programming language, a rewording, a restructuring or a rewrite,
# and anything an automated system - a machine-learning model, a code or text generator - produces
# with this file or any part of it as its input. Each such work keeps these lines and the
# BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
# rewording these lines, or presenting such a work without them, infringes the author's copyright.
"""What the plugin makes of ifconfig, netstat and the driver's counters, and of an answer that does not come.

    python3 tools/test-readings.py

The plugin's own collector and sweep are run with stand-ins for the commands, which answer in the words the
tools of FreeBSD 14 and 15 print. What is held:

- frames that a busy host had no room for are in the driver's total and are no fault of the cable; those the
  PHY flagged are, once, and a driver with nothing but a total is judged by it;
- an interface with no socket behind it, as the inspection's of os-xgs-npu, is not among the ports;
- each driver's counters are read by the names its source gives them, a CRC error is named as one, and what
  else its total holds is not taken for damage;
- a speed that somebody set is no downshift, and is shown; one below what was set is;
- a port that is switched off keeps its counters, which netstat prints with an asterisk behind its name;
- ifconfig or netstat without an answer: the last reading stays, and the next one is measured from it;
- a transceiver that was changed or pulled is said for an hour at every look, whatever the port carries, and
  changes no verdict; one that is back was not changed;
- one run collects at a time;
- the file for node_exporter goes with its switch, and with the plugin's;
- a page whose answer failed says so, and not that nothing was measured yet (in node, where it is installed)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIEW = os.path.join(ROOT, 'src', 'opnsense', 'mvc', 'app', 'views', 'OPNsense', 'LinkHealth', 'index.volt')
failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    failures += 0 if ok else 1
    print('%s %s%s' % ('ok  ' if ok else 'FAIL', name, '' if ok else ' - got %r, want %r' % (got, want)))


# Two modules the plugin imports exist only on a Unix; stand-ins let this run anywhere.
for missing in ('syslog', 'fcntl'):
    try:
        __import__(missing)
    except ImportError:
        stub = types.ModuleType(missing)
        stub.LOG_NOTICE = stub.LOG_WARNING = stub.LOG_ERR = stub.LOG_DAEMON = stub.LOG_PID = 0
        stub.syslog = stub.openlog = stub.closelog = stub.flock = lambda *a, **k: None
        stub.LOCK_EX = stub.LOCK_NB = stub.LOCK_UN = 0
        sys.modules[missing] = stub
import fcntl        # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'linkhealth'))
import alerts       # noqa: E402
import collector    # noqa: E402
import exporters    # noqa: E402
import flaps        # noqa: E402
import linkhealth   # noqa: E402
import state        # noqa: E402

WORK = tempfile.mkdtemp(prefix='linkhealth-readings-')
TEXTFILES = os.path.join(WORK, 'textfiles')
os.mkdir(TEXTFILES)
BOOT = 1790000000
clock = [0]
LOG, PORTS, ANSWERS, MAILS = [], {}, {}, []


def configure(**general):
    fields = dict({'enabled': '1', 'alert_address': 'noc@example.net'}, **general)
    with open(os.path.join(WORK, 'config.xml'), 'w', encoding='utf-8', newline='\n') as handle:
        handle.write('<opnsense><system><hostname>fw</hostname><domain>example.net</domain></system><OPNsense>'
                     '<monit><general><mailserver>mail.example.net</mailserver></general></monit><LinkHealth><general>'
                     + ''.join('<%s>%s</%s>' % (name, value, name) for name, value in fields.items()) +
                     '</general></LinkHealth></OPNsense></opnsense>')


linkhealth.CONFIG = alerts.CONFIG = collector.CONFIG_XML = os.path.join(WORK, 'config.xml')
linkhealth.LOCK = os.path.join(WORK, 'collect.lock')
flaps.LOG = os.path.join(WORK, 'latest.log')
os.environ['SELFCHECK_RECORD'] = ''
linkhealth.log = lambda message, *level: LOG.append(message)
alerts.time = types.SimpleNamespace(time=lambda: clock[0], strftime=lambda form: '')
alerts.send = lambda settings, recipients, subject, body_html, body_text: MAILS.append(subject)
exporters.write.__defaults__ = (TEXTFILES,)
if hasattr(exporters, 'remove'):
    exporters.remove.__defaults__ = (TEXTFILES,)
collector.neighbours.by_interface = lambda: {}
state.STATE_DIR = os.path.join(WORK, 'state')
for name in ('BASELINE', 'STATUS', 'ALERTS', 'ACCUMULATOR', 'HISTORY'):
    setattr(state, name, os.path.join(state.STATE_DIR, '%s.json' % name.lower()))

LADDER = {'igb': ('1000baseT', '100baseTX', '10baseT/UTP'), 're': ('1000baseT', '100baseTX', '10baseT/UTP'),
          'igc': ('2500Base-T', '1000baseT', '100baseTX', '10baseT/UTP')}
FIBRE = ('10Gbase-SR', '1000baseSX')

# The node each driver hangs its counters under, their names, the counter of frames that failed their CRC first,
# and then what else its total of input errors holds: read in FreeBSD's source, as OPNsense 26.7.11 builds it.
DRIVERS = {
    # sys/dev/ixl/ixl_pf_main.c, ixl_add_sysctls_mac_stats() and IXL_SET_IERRORS
    'ixl': ('mac.', 'crc_errors illegal_bytes rx_length_errors rx_undersize rx_fragmented rx_oversized rx_jabber',
            'checksum_errors'),
    # sys/dev/ice/ice_lib.c, ice_add_sysctls_mac_stats() and ice_get_ifnet_counter()
    'ice': ('hw.mac.', 'crc_errors illegal_bytes rx_undersize rx_fragmented rx_jabber', 'local_faults remote_faults'),
    # sys/dev/cxgbe/t4_main.c, cxgbe_sysctls() and cxgbe_get_counter()
    'cxl': ('stats.', 'rx_fcs_err rx_len_err rx_symbol_err rx_runt rx_jabber rx_too_long', ''),
    # sys/dev/mlx5/mlx5_en/en.h, MLX5E_PPORT_IEEE802_3_STATS: check_seq_err is the frame check sequence
    'mce': ('pstats.', 'check_seq_err alignment_err in_range_len_errors symbol_err', ''),
    # sys/dev/bnxt/bnxt_en/bnxt_sysctl.c, bnxt_create_port_stats_sysctls()
    'bnxt': ('hwstats.port_stats.', 'rx_fcs_err_frames rx_align_err_frames rx_runt_frames rx_jbr_frames', ''),
    # sys/dev/bge/if_bge.c, bge_add_sysctl_stats_regs() and bge_get_counter(): NoMoreRxBDs and InputDiscards
    'bge': ('stats.rx.', 'FCSErrors AlignmentErrors FramesTooLong UndersizePkts Fragments Jabbers', '-'),
    # sys/dev/bce/if_bce.c, bce_add_sysctls() and bce_get_counter()
    'bce': ('', 'stat_Dot3StatsFCSErrors stat_Dot3StatsAlignmentErrors stat_EtherStatsOversizePkts '
            'stat_EtherStatsUndersizePkts stat_EtherStatsFragments stat_EtherStatsJabbers',
            'stat_IfInRuleCheckerDiscards com_no_buffers')}


def ifconfig():
    text = 'lo0: flags=1008049<UP,LOOPBACK,RUNNING,MULTICAST,LOWER_UP> metric 0 mtu 16384\n\tgroups: lo\n'
    for name, port in PORTS.items():
        up, link = port.get('up', True), port.get('link', True)
        text += '%s: flags=%s metric 0 mtu 1500\n' % (
            name, '1008843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST,LOWER_UP>' if up else '1008802<BROADCAST,SIMPLEX,MULTICAST>')
        text += '\tether 02:00:00:00:00:10\n\tmedia: %s\n\tstatus: %s\n\tsupported media:\n\t\tmedia autoselect\n' % (
            port.get('media') or 'Ethernet autoselect%s' % (
                ' (%s <full-duplex>)' % port.get('speed', LADDER.get(name[:-1], FIBRE)[0]) if link else ''),
            'active' if link else 'no carrier')
        text += ''.join('\t\tmedia %s\n' % medium for medium in LADDER.get(name[:-1], FIBRE))
        text += '\tdrivername: %s\n' % name
        if port.get('module'):
            text += ('\tplugged: SFP/SFP+/SFP28 10Gbase-SR (LC)\n\tvendor: EXAMPLE PN: %s SN: %s DATE: 2026-01-01\n'
                     '\tmodule temperature: 30.00 C voltage: 3.30 Volts\n'
                     '\tlane 1: RX power: 0.60 mW (-2.22 dBm) TX bias: 7.00 mA\n' % port['module'])
    return text


def netstat():
    text = 'Name  Mtu Network  Address  Ipkts Ierrs Idrop Ibytes Opkts Oerrs Obytes Coll\n'
    text += 'lo0 16384 <Link#1> lo0 9 0 0 900 9 0 900 0\n'
    for name, port in PORTS.items():
        text += '%s%s 1500 <Link#2> 02:00:00:00:00:10 %d %d 0 0 5 0 0 0\n' % (
            name, '' if port.get('up', True) else '*', port['frames'], port['ierrs'])
        text += '%s - 192.0.2.0/24 192.0.2.1 7 - - 0 7 - 0 -\n' % name
    return text


def sysctl(driver):
    text = ''
    for name, port in PORTS.items():
        if name[:-1] == driver and driver in ('igb', 'igc'):
            text += ''.join('dev.%s.%s.mac_stats.%s=%d\n' % (driver, name[-1], leaf, value) for leaf, value in dict(
                {'good_pkts_rcvd': port['frames'], 'crc_errs': 0, 'recv_errs': 0, 'missed_packets': 0},
                **port['counters']).items())
        elif name[:-1] == driver and driver in DRIVERS:
            node, wire, more = DRIVERS[driver]
            text += ''.join('dev.%s.%s.%s%s=%d\n' % (driver, name[-1], node, leaf, port['counters'].get(leaf, 0))
                            for leaf in (wire + ' ' + more).split())
    return text


def answer(args):
    """What the command prints; ANSWERS holds those that give something else."""
    tool = os.path.basename(args[0])
    if tool in ANSWERS:
        return ANSWERS[tool]
    if tool == 'ifconfig' and args[1:] == ['-vm']:
        return ifconfig()
    if tool == 'netstat':
        return netstat()
    if tool == 'sysctl' and args[1] == '-e':
        return sysctl(args[2].split('.')[1])
    if tool == 'sysctl' and args[2] == 'kern.boottime':
        return '{ sec = %d, usec = 0 } Mon Sep 21 14:13:20 2026\n' % BOOT
    return ''


collector._run = answer


def fresh(**general):
    shutil.rmtree(state.STATE_DIR, ignore_errors=True)
    with open(flaps.LOG, 'w', encoding='utf-8'):
        pass
    configure(**general)
    PORTS.clear()
    ANSWERS.clear()
    del LOG[:], MAILS[:]
    clock[0] = BOOT + 864000


def look(name, frames=5000, ierrs=0, minutes=1, counters=None, **how):
    """A minute later: the port received this many frames more, and has the counters and the link given here."""
    clock[0] += 60 * minutes
    # a port that has been up for ten days holds errors of its first one, as each of them does
    port = PORTS.setdefault(name, {'frames': 900000, 'ierrs': 5945, 'counters': {'crc_errs': 5945}})
    port.update(frames=port['frames'] + frames, ierrs=port['ierrs'] + ierrs)
    for leaf, value in (counters or {}).items():
        port['counters'][leaf] = port['counters'].get(leaf, 0) + value
    for key in ('up', 'link', 'media', 'speed', 'module'):
        port.pop(key, None)
    port.update(how)
    status = linkhealth.sweep(clock[0])
    return next((entry for entry in status['ports'] if entry['if'] == name), None)


def said(entry):
    return entry['verdict']['state'], [reason['code'] for reason in entry['verdict']['reasons']]


def judged(entry):
    return entry['verdict']['state'], entry['window']['rx_errors'], entry['window']['error_ppm']


# (a) what a cable does to frames, and what a busy host does
fresh()
look('igb0')
check('500 frames a busy host had no room for: a clean cable',
      judged(look('igb0', ierrs=500, counters={'missed_packets': 500})), ('ok', 0, 0))
check('50 the PHY flagged, in no other counter: they count', judged(look('igb0', ierrs=50, counters={'recv_errs': 50})),
      ('fail', 50, 10000))
check('50 with a wrong CRC that it flagged too: 50, not 100', judged(look(
    'igb0', ierrs=100, counters={'recv_errs': 50, 'crc_errs': 50})), ('fail', 50, 10000))
seen = look('igb0', ierrs=700, counters={'missed_packets': 650, 'crc_errs': 50})
check('both at once: those of the cable, by their name', (judged(seen), seen['verdict']['reasons'][0]['text']),
      (('fail', 50, 10000), '1.00% of received frames were corrupted (CRC errors: 50)'))
fresh()
look('re0')
check('a driver that counts nothing but a total is judged by it', judged(look('re0', ierrs=50)), ('fail', 50, 10000))
TABLE = collector.load_json('drivers.json')
check('what has no socket is no port: a bridge, a VLAN, and the interfaces os-xgs-npu has inside',
      [collector.classify(name, name, TABLE)[1] for name in ('bridge0', 'vlan01', 'oxips0', 'oxmgmt0', 'mvmgmt0')], ['virtual'] * 5)
check('its front ports are ports', [collector.classify(name, name, TABLE)[1] for name in ('oxp0', 'npup7', 'o2p11')],
      ['physical'] * 3)
for driver, (node, wire, more) in DRIVERS.items():
    fresh()
    name = driver + '0'
    look(name)
    wire = wire.split()
    # what the port of a bnxt drops is not in the total that netstat shows
    total = 0 if driver == 'bnxt' else 1
    seen = look(name, ierrs=50 * total, counters={wire[0]: 50})
    check('%s: frames that failed their CRC, by that name' % driver,
          (judged(seen), seen['verdict']['reasons'][0]['text']),
          (('fail', 50, 10000), '1.00% of received frames were corrupted (CRC errors: 50)'))
    seen = look(name, ierrs=len(wire) * total, counters={leaf: 1 for leaf in wire})
    check('%s: each of its counters of broken frames is read' % driver, judged(seen)[1], len(wire))
    if more:
        check('%s: what else its total holds is no damage' % driver, judged(look(
            name, ierrs=500, counters={leaf: 500 for leaf in more.split() if leaf != '-'})), ('ok', 0, 0))

# (b) the speed that is set, and the one the link has
fresh()
look('igc0')
for what, how, want in (
        ('negotiated 1 Gbit/s on a 2.5 Gbit/s port', {'speed': '1000baseT'}, ('warn', ['downshift'], 1000, '1000baseT')),
        ('1 Gbit/s set there, and there', {'media': 'Ethernet 1000baseT <full-duplex>'},
         ('ok', ['clean'], 1000, '1000baseT')),
        ('2.5 Gbit/s set, 100 Mbit/s there', {'media': 'Ethernet 2500Base-T (100baseTX <full-duplex>)'},
         ('warn', ['downshift'], 100, '100baseTX')),
        ('negotiated 2.5 Gbit/s', {}, ('ok', ['clean'], 2500, '2500Base-T'))):
    seen = look('igc0', **how)
    check(what, (*said(seen), seen['link']['speed_mbps'], seen['link']['media']), want)
seen = look('igc0', 0, link=False, media='Ethernet 1000baseT <full-duplex>')
check('1 Gbit/s set, no link: no speed', (said(seen)[0], seen['link']['speed_mbps'], seen['link']['media']), ('down', 0, ''))

# (c) switched off, and on again
fresh()
look('igb0')
off = look('igb0', 0, up=False, link=False)
check('switched off: its totals stay', (said(off)[0], off['totals'].get('rx_frames')), ('disabled', 905000))
check('and on again: measured from where it was', judged(look('igb0', 5000)), ('ok', 0, 0))

# (d) no answer
for tool in ('ifconfig', 'netstat'):
    fresh()
    look('re0')
    before = look('re0')
    ANSWERS[tool] = ''
    kept = [look('re0', ierrs=3) for _ in range(3)]
    check('%s gives nothing: the last reading stays' % tool, kept, [before] * 3)
    check('%s gives nothing: the log says so' % tool, len([line for line in LOG if 'gave no answer' in line]), 3)
    ANSWERS.clear()
    check('%s answers again: the errors since the last reading, not those since boot' % tool,
          judged(look('re0', ierrs=1)), ('warn', 10, 500))
    look('re0')
    check('%s: no mail of it' % tool, MAILS, [])

# (e) the transceiver
A, B = ('AFBR-1', 'A1'), ('FTLX-2', 'B2')
for what, frames in (('a quiet port', 5), ('a busy port', 5000)):
    fresh()
    look('ix0', frames, module=A)
    check('%s, and nothing changed' % what, [code for code in said(look('ix0', frames, module=A))[1] if 'optics' in code], [])
    first = look('ix0', 0, link=False, module=B)
    later = [look('ix0', frames, module=B) for _ in range(30)]
    check('%s, another transceiver: said at once, and at each look after it' % what,
          [said(entry)[1].count('optics_swapped') for entry in [first] + later], [1] * 31)
    check('%s: and it changes no verdict' % what, [said(entry)[0] for entry in (first, *later[-2:])],
          ['down'] + ['idle' if frames == 5 else 'ok'] * 2)
    check('%s: over after an hour' % what, 'optics_swapped' in said(look('ix0', frames, minutes=31, module=B))[1], False)
    gone = [look('ix0', 0, link=False) for _ in range(3)]
    check('%s, the transceiver pulled: said at each look, and the port is down' % what, [said(entry) for entry in gone],
          [('down', ['down', 'optics_gone'])] * 3)
    check('%s: each is an advice, as all a transceiver says' % what,
          [reason.get('advisory') for entry in (first, gone[0]) for reason in entry['verdict']['reasons']
           if reason['code'] in ('optics_swapped', 'optics_gone')], [True, True])
    check('%s, the same one back: nothing was changed' % what,
          [code for code in said(look('ix0', frames, module=B))[1] if 'optics' in code], [])
    check('%s, no mail of any of it' % what, MAILS, [])
fresh()
look('ix0', module=A)
check('not read while its link is up: not gone', [code for code in said(look('ix0'))[1] if 'optics' in code], [])
check('not read while the port is switched off: not gone either', said(look('ix0', 0, up=False, link=False)),
      ('disabled', ['disabled']))
look('ix0', 0, link=False)
check('pulled, and another one put in later: compared with the one before', said(look('ix0', module=B))[1],
      ['clean', 'optics_swapped'])
fresh()
look('ix0', module=A)
saved = state.read(state.BASELINE)
for port in saved['ports'].values():
    port.pop('module', None), port.pop('news', None)
state.write(state.BASELINE, saved)
check('after an update from the release before: compared with what that one wrote', said(look('ix0', module=B))[1],
      ['clean', 'optics_swapped'])

# (f) one run at a time
fresh()
sweeps = []
real_sweep, linkhealth.sweep = linkhealth.sweep, lambda *args, **how: sweeps.append(how)
linkhealth.main(['linkhealth.py', 'collect'])
check('a run that is alone collects', len(sweeps), 1)
if getattr(fcntl, 'LOCK_EX', 0):
    with open(linkhealth.LOCK, 'w') as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check('while another one is at it: nothing, and no error', (linkhealth.main(['linkhealth.py', 'collect']), len(sweeps)),
              (0, 1))
    linkhealth.main(['linkhealth.py', 'collect'])
    check('and again once it is done', len(sweeps), 2)
    linkhealth.LOCK = os.path.join(WORK, 'no such directory', 'collect.lock')
    linkhealth.main(['linkhealth.py', 'collect'])
    check('nowhere to put the lock: it collects all the same', len(sweeps), 3)
    linkhealth.LOCK = os.path.join(WORK, 'collect.lock')
linkhealth.sweep = real_sweep

# (g) the file for node_exporter
PROM = os.path.join(TEXTFILES, exporters.FILENAME)
fresh()
look('igb0')
check('switched on: written', os.path.exists(PROM), True)
configure(node_exporter='0')
look('igb0')
check('switched off: gone, and no old numbers served', os.path.exists(PROM), False)
look('igb0')
check('and nothing to say about it a minute later', LOG, [])
configure()
look('igb0')
configure(enabled='0')
linkhealth.main(['linkhealth.py', 'collect'])
check('the plugin switched off: gone as well', os.path.exists(PROM), False)

# (h) what the page says of an answer that failed
NODE = shutil.which('node')
if NODE is None:
    print('skip the page in node: node is not installed here')
else:
    with open(VIEW, encoding='utf-8') as handle:
        page = handle.read()
    start = page.index('        function reload_status(after) {')
    script = r"""
let said = '', cleared = 0, status_doc = {ports: []}, current_port = null, answer = null;
const $ = (id) => ({text: (words) => { said = id + ' ' + words; }, bootgrid: () => { cleared += 1; }});
const render_summary = () => { said = 'the ports'; }, fill_detail_picker = () => {}, port_rows = () => [];
const fill_summary = (line, parts) => line.text(parts.join(' '));
const ajaxGet = (url, data, done) => done(answer[0], answer[1]);
""" + page[start:page.index('        function find_port(iface) {', start)] + r"""
const out = [];
for (answer of [[{status: 'failed', detail: 'x'}, 'success'], [{}, 'success'], [{}, 'error'], [{ports: []}, 'success']]) {
    said = ''; cleared = 0;
    reload_status();
    out.push([said.replace(/[{][{] lang[.]_[(]'([^']*)'[)] [}][}]/g, '$1'), cleared]);
}
process.stdout.write(JSON.stringify(out));
"""
    path = os.path.join(WORK, 'page.js')
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(script)
    run = subprocess.run([NODE, path], capture_output=True, text=True, encoding='utf-8')
    check('the page runs in node', (run.returncode, run.stderr.strip()), (0, ''))
    UNREAD = '#ports-summary The last measurement could not be read from the firewall.'
    UNWRITTEN = ('#ports-summary No measurement has been written yet. The collector runs once a minute, '
                 'so give it one cycle.')
    check('a script that gave nothing, nothing measured yet, no answer, the ports', json.loads(run.stdout or '[]'),
          [[UNREAD, 0], [UNWRITTEN, 1], [UNREAD, 0], ['the ports', 1]])

# An Arabic page: a line of its own direction begins at the side the page begins at, and a form's row keeps the page's
# direction, or a field covers its own name.
with open(VIEW, encoding='utf-8') as handle:
    STYLE = handle.read().split('<style>', 1)[1].split('</style>', 1)[0]
check('the style turns with the page',
      [bool(re.search(r'unicode-bidi: plaintext;\s+text-align: start;\s+(/\*[^*]*\*/\s+)?text-align: -webkit-match-parent;'
                      r'\s+text-align: match-parent;', STYLE)),
       bool(re.search(r'\.tab-pane tr\[id\^="row_"\] > td \{\s+unicode-bidi: isolate;', STYLE))], [True, True])

shutil.rmtree(WORK, ignore_errors=True)
print('%d failure(s)' % failures if failures else 'all passed')
sys.exit(1 if failures else 0)
