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
"""The front ports of a Sophos XGS: frames that arrive broken and are dropped before the host sees any.

The plugin's own collector and sweep are run with stand-ins for the commands and for the file os-xgs-npu keeps
the port counters in. What is held:

- what the switch or the coprocessor's MAC counted is joined to the port by the label on the metal, and the
  frames it is a rate of are all that arrived there, the broken ones with them;
- a reading without an answer for a counter, a port without a reading, one that is old and a file that is none
  are no reading, and a port without one is said to be not counted: never clean, and without a number;
- the file is read every five minutes and the ports are looked at every minute: the last window stands until the
  next reading, and it is one look and not five, so a single bad reading mails nobody, two in a row mail once,
  a lasting fault is mailed again after the cooldown, and its end is said after two clean ones;
- a loss of the link in the time of a reading is no evidence against the cable;
- a coprocessor that started again, and a change between the port's own count and the host's, is a new beginning
  and not a window full of errors;
- after a start no reading from before it is used, and nothing is said of a port's frames until two came after it;
- a speed below the port's own is a warning and a mail on a port that is not counted too, and so is its end;
- a fault whose port is no longer counted ends after an hour, and the mail says why;
- node_exporter is given no 0 for what nobody counts;
- a load test has the counters read before its flood and after it, and floods no port that cannot be judged."""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
sys.path.insert(0, os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'linkhealth'))
import alerts       # noqa: E402
import collector    # noqa: E402
import exporters    # noqa: E402
import flaps        # noqa: E402
import linkhealth   # noqa: E402
import loadtest     # noqa: E402
import state        # noqa: E402

WORK = tempfile.mkdtemp(prefix='linkhealth-front-')
BOOT = 1790000000
COUNTED = ('in_unicast', 'in_broadcast', 'in_multicast', 'in_undersize', 'in_fragments', 'in_oversize', 'in_jabber',
           'in_rx_err', 'in_fcs_err', 'in_bad_octets', 'in_discards', 'in_filtered', 'collisions', 'late', 'excessive')
OWN_MAC = ('in_frames', 'in_good_octets', 'in_dmac_drop', 'in_fifo_drop', 'in_errors')
clock = [0]
MAILS, HOST, FRONT = [], {}, {}
board, booted = ['3300r1'], [BOOT]

linkhealth.CONFIG = alerts.CONFIG = collector.CONFIG_XML = os.path.join(WORK, 'config.xml')
with open(linkhealth.CONFIG, 'w', encoding='utf-8', newline='\n') as handle:
    handle.write('<opnsense><system><hostname>fw</hostname><domain>example.net</domain></system><OPNsense>'
                 '<monit><general><mailserver>mail.example.net</mailserver></general></monit><LinkHealth><general>'
                 '<enabled>1</enabled><alert_address>noc@example.net</alert_address>'
                 '</general></LinkHealth></OPNsense></opnsense>')
flaps.LOG = os.path.join(WORK, 'latest.log')
collector.XGS_PORT_COUNTERS = os.path.join(WORK, 'portstats.json')
collector.XGS_PORTS = os.path.join(WORK, 'ports.json')
os.environ['SELFCHECK_RECORD'] = ''     # no self-check that has switched the mail off
linkhealth.log = lambda *args: None
exporters.remove = lambda *args: None
collector.neighbours.by_interface = lambda: {}
collector.time = types.SimpleNamespace(time=lambda: clock[0], monotonic=time.monotonic, sleep=time.sleep)
alerts.time = types.SimpleNamespace(time=lambda: clock[0], strftime=time.strftime)
alerts.send = lambda settings, recipients, subject, body_html, body_text: MAILS.append(
    (subject.split('] ', 1)[1], body_text.strip().splitlines()[-1]))


def ifconfig():
    text = 'lo0: flags=1008049<UP,LOOPBACK,RUNNING,MULTICAST,LOWER_UP> metric 0 mtu 16384\n\tgroups: lo\n'
    for name, port in HOST.items():
        speed = port.get('speed', '1000baseT')
        text += ('%s: flags=1008843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST,LOWER_UP> metric 0 mtu 1500\n'
                 '\tether %s\n\tmedia: Ethernet autoselect%s\n\tstatus: %s\n\tsupported media:\n'
                 '\t\tmedia autoselect\n\t\tmedia 1000baseT\n\t\tmedia 100baseTX\n\tdrivername: %s\n' % (
                     name, port.get('mac', '02:00:00:00:00:10'),
                     ' (%s <full-duplex>)' % speed if port.get('link', True) else '',
                     'active' if port.get('link', True) else 'no carrier', name))
    return text


def netstat():
    text = 'Name  Mtu Network  Address  Ipkts Ierrs Idrop Ibytes Opkts Oerrs Obytes Coll\n'
    text += 'lo0 16384 <Link#1> lo0 9 0 0 900 9 0 900 0\n'
    return text + ''.join('%s 1500 <Link#2> 02:00:00:00:00:10 %d 0 0 0 5 0 0 0\n' % (name, port['frames'])
                          for name, port in HOST.items())


def answer(args):
    tool = os.path.basename(args[0])
    if tool == 'ifconfig' and args[1:] == ['-vm']:
        return ifconfig()
    if tool == 'netstat':
        return netstat()
    if tool == 'kenv':
        return ('smbios.planar.maker="Sophos"\nsmbios.planar.product="XGS"\nsmbios.planar.version="%s"\n'
                'smbios.planar.serial="%s"\nsmbios.system.product="XGS"\nsmbios.system.version="%s"\n' % (
                    ('17', 'x', '3300r1') if board[0] == '3300r1' else ('08', 'AMDA0201-0002', '136r1')))
    if tool == 'sysctl' and args[2] == 'kern.boottime':
        return '{ sec = %d, usec = 0 } Mon Sep 21 14:13:20 2026\n' % booted[0]
    if tool == 'arp':       # the machine the test is sent to was met on each port there is
        return ''.join('? (192.0.2.10) at 02:00:00:00:00:77 on %s expires in 900 seconds [ethernet]\n' % name for name in HOST)
    return ''


collector._run = answer


def write_reading(at=None, **doc):
    with open(collector.XGS_PORT_COUNTERS, 'w', encoding='utf-8') as out:
        json.dump(dict({'read_at': clock[0] if at is None else at, 'ports': FRONT}, **doc), out)


def fresh(kind='3300r1'):
    """An appliance up for ten days, and nothing remembered of it."""
    state.STATE_DIR = tempfile.mkdtemp(dir=WORK)
    for name in ('BASELINE', 'STATUS', 'ALERTS', 'ACCUMULATOR', 'HISTORY'):
        setattr(state, name, os.path.join(state.STATE_DIR, '%s.json' % name.lower()))
    with open(flaps.LOG, 'w', encoding='utf-8'):
        pass
    for path in (collector.XGS_PORT_COUNTERS, collector.XGS_PORTS):
        if os.path.exists(path):
            os.unlink(path)
    board[0], booted[0] = kind, BOOT
    HOST.clear()
    FRONT.clear()
    del MAILS[:]
    clock[0] = BOOT + 864000


def arrives(label, frames=0, names=COUNTED, **broken):
    """More frames at a port, and more broken ones, since it was last read."""
    counters = FRONT.setdefault(label, dict.fromkeys(names, 0))
    counters[names[0]] += frames
    for name, value in broken.items():
        counters[name] += value


def look(minutes=1):
    clock[0] += 60 * minutes
    before = len(MAILS)
    for port in HOST.values():
        port['frames'] += port.get('each', 5000)
    status = linkhealth.sweep(clock[0])
    return {entry['if']: entry for entry in status['ports']}, MAILS[before:]


def five(name, label, frames=50000, names=COUNTED, **broken):
    """A reading, and the five looks until the next: what each said of the port, and the mails sent meanwhile."""
    arrives(label, frames, names, **broken)
    clock[0] += 60
    write_reading(clock[0] - 20)
    clock[0] -= 60
    runs = [look() for _ in range(5)]
    return [entries[name] for entries, _ in runs], [(at, mail[0]) for at, (_, mails) in enumerate(runs) for mail in mails]


def said(entry):
    return entry['verdict']['state'], [reason['code'] for reason in entry['verdict']['reasons']]


def window(entry):
    return tuple(entry['window'][key] for key in ('rx_errors', 'rx_frames', 'error_ppm'))


def lose(name, *ago):
    """Losses of 80 seconds, begun this many seconds before now."""
    with open(flaps.LOG, 'a', encoding='utf-8', newline='\n') as log:
        for word, when in [(word, clock[0] - at + late) for at in ago for word, late in (('DOWN', 0), ('UP', 80))]:
            stamp = datetime.datetime.fromtimestamp(when, datetime.timezone.utc).isoformat()
            log.write('<13>1 %s fw.example.net kernel - - [meta sequenceId="1"] <6>[%d] %s: link state changed to %s\n'
                      % (stamp, when - BOOT, name, word))


# (a) the file, and one port of it
SPEC = collector.load_json('drivers.json')['front_ports']
fresh()
arrives('Port3', 1000, in_broadcast=20, in_multicast=3, in_fcs_err=5, in_rx_err=2, in_fragments=1, in_bad_octets=900,
        in_discards=7, in_filtered=4, late=1)
arrives('F1', 36531, OWN_MAC, in_errors=429, in_dmac_drop=33)
write_reading()
when, ports = collector.read_xgs_counters()
three = collector.front_reading(when, ports['Port3'], SPEC)
check('the switch\'s port: good frames of three kinds, and the broken ones with them',
      (three['at'], three['frames'], three['errors']), (clock[0], 1031, 8))
check('what was discarded or turned away is no broken frame, and is kept apart',
      [three['counters'].get(name) for name in ('in_discards', 'in_filtered', 'in_bad_octets', 'late')], [7, None, None, 1])
own = collector.front_reading(when, ports['F1'], SPEC)
check('a cage on the coprocessor\'s own MAC', (own['frames'], own['errors']), (36960, 429))
check('a counter the two reads never agreed on is left out',
      collector.front_reading(1, dict(ports['Port3'], in_fcs_err=None), SPEC)['errors'], 3)
check('without the count of good frames it is no reading',
      (collector.front_reading(1, dict(ports['Port3'], in_unicast=None), SPEC), collector.front_reading(1, None, SPEC)),
      (None, None))
found = []
for at, doc in ((clock[0] - 899, {}), (clock[0] - 900, {}), (clock[0] + 900, {}), (None, {'ports': None})):
    write_reading(at, **doc)
    found.append(len(collector.read_xgs_counters()[1]))
with open(collector.XGS_PORT_COUNTERS, 'w', encoding='utf-8') as handle:
    handle.write('[1, ')
found.append(len(collector.read_xgs_counters()[1]))
with open(collector.XGS_PORT_COUNTERS, 'w', encoding='utf-8') as handle:
    handle.write('[1]')
found.append(len(collector.read_xgs_counters()[1]))
os.unlink(collector.XGS_PORT_COUNTERS)
found.append(len(collector.read_xgs_counters()[1]))
check('fourteen minutes old: read; fifteen, from a clock ahead, without ports, half a file, no such thing, no file',
      found, [2, 0, 0, 0, 0, 0, 0])

# (b) joined by the label on the metal: a switch port, a cage, a module's port, and the host's own NIC beside them
fresh()
HOST.update({'oxp4': {'frames': 10}, 'oxp0': {'frames': 10}, 'oxp12': {'frames': 10, 'mac': '02:00:00:00:00:a4'},
             'oxp13': {'frames': 10, 'mac': '02:00:00:00:00:a5'}, 're0': {'frames': 10}})
with open(collector.XGS_PORTS, 'w', encoding='utf-8') as handle:
    json.dump({'extra': [{'mac': '02:00:00:00:00:a4', 'name': 'A4', 'slot': 'A'}]}, handle)
arrives('Port3', 1000, in_fcs_err=5)
arrives('F1', 36531, OWN_MAC, in_errors=429)
arrives('A4', 70, OWN_MAC, in_errors=1)
write_reading()
taken = {port['if']: port for port in collector.collect()['ports']}
check('each port has the counters of its own socket',
      [(name, taken[name]['label'], (taken[name]['front'] or {}).get('frames'), taken[name]['totals']['rx_errors'])
       for name in sorted(taken)],
      [('oxp0', 'F1', 36960, 429), ('oxp12', 'A4', 71, 1), ('oxp13', 'oxp13', None, 0), ('oxp4', 'Port3', 1005, 5),
       ('re0', 're0', None, 0)])
check('a port of the coprocessor without a reading is not counted, and any other driver\'s is',
      [taken[name]['counted'] for name in sorted(taken)], [True, True, False, True, True])
check('what can be read there: the counters, or not even the total',
      [[cap for cap in taken[name]['caps'] if cap in ('NETSTAT', 'COUNTERS')] for name in sorted(taken)],
      [['NETSTAT', 'COUNTERS'], ['NETSTAT', 'COUNTERS'], [], ['NETSTAT', 'COUNTERS'], ['NETSTAT']])

# (c) a clean port: judged at each reading, and the window stands until the next
fresh()
HOST['oxp4'] = {'frames': 900000}
arrives('Port3', 104702740, in_fcs_err=5945)
write_reading()
first = look()[0]['oxp4']
check('the first look begins to measure', said(first), ('idle', ['baseline']))
between = look()[0]['oxp4']
check('until the next reading nothing is known of it', (said(between), between['window'].get('first')),
      (('idle', ['baseline']), True))
clock[0] += 180
entries, mails = five('oxp4', 'Port3')
check('then it is clean for five looks, with the numbers of the port and its own five minutes',
      [(said(entry)[0], window(entry), entry['window']['held']) for entry in entries],
      [('ok', (0, 50000, 0), False)] + [('ok', (0, 50000, 0), True)] * 4)
check('and the sentence counts its frames', entries[3]['verdict']['reasons'][0]['text'], 'clean - 50,000 frames, no errors')
entries, mails = five('oxp4', 'Port3', frames=61000)
check('the next window is the next reading\'s, and not both', window(entries[4]), (0, 61000, 0))
check('five minutes long by the readings', entries[4]['window']['seconds'], 300)
check('no mail', MAILS, [])

# (d) frames that arrive broken
bad, mails = five('oxp4', 'Port3', in_fcs_err=600, in_rx_err=50)
check('1.28% of them broken: failing at once, and it stands', [(said(entry), window(entry)) for entry in bad],
      [(('fail', ['errors_fail']), (650, 50650, 12833))] * 5)
check('the page can name the causes', (bad[0]['verdict']['reasons'][0]['params']['causes'], bad[0]['window']['counters'],
      bad[0]['counter_meta']['in_fcs_err']['label']),
      ({'in_fcs_err': 600, 'in_rx_err': 50}, {'in_fcs_err': 600, 'in_rx_err': 50}, 'CRC errors'))
check('one reading is one look: nobody is mailed by its five', mails, [])
mails = five('oxp4', 'Port3', in_fcs_err=600)[1]
check('the second in a row: one mail, at once', mails,
      [(0, 'Port3: 1.186% of received frames were corrupted (CRC errors: 600)')])
later = [five('oxp4', 'Port3', in_fcs_err=600)[1] for _ in range(71)]
check('six hours of it: no second mail', [mail for mails in later for mail in mails], [])
again = five('oxp4', 'Port3', in_fcs_err=600)[1] + five('oxp4', 'Port3', in_fcs_err=600)[1]
check('and then it is mailed again, once', len(again), 1)
ends = [five('oxp4', 'Port3')[1] for _ in range(4)]
check('two clean readings end it, with one mail', ends, [[], [(0, 'Port3 is clean again')], [], []])

fresh()
HOST['oxp4'] = {'frames': 900000}
arrives('Port3', 1000)
write_reading()
look()
clock[0] += 240
runs = [five('oxp4', 'Port3', in_fcs_err=count) for count in (0, 300, 0, 0, 300, 0)]
check('single bad readings of a clean port: no mail', ([said(entries[4])[0] for entries, _ in runs], MAILS),
      (['ok', 'fail', 'ok', 'ok', 'fail', 'ok'], []))

# (e) every frame broken: the host sees none at all, and the port is judged all the same
fresh()
HOST['oxp0'] = {'frames': 7, 'each': 0}
arrives('F1', 10, OWN_MAC)
write_reading()
look()
clock[0] += 240
check('nothing but broken frames', [(said(entries[0]), window(entries[0])) for entries, _ in
      [five('oxp0', 'F1', 0, OWN_MAC, in_errors=4000)]], [(('fail', ['errors_fail']), (4000, 4000, 1000000))])

# (f) a loss of the link leaves broken frames on a good cable
fresh()
HOST['oxp4'] = {'frames': 900000}
arrives('Port3', 1000)
write_reading()
look()
clock[0] += 240
runs = []
for _ in range(4):
    lose('oxp4', 200)
    runs.append(five('oxp4', 'Port3', frames=900, in_rx_err=60)[0][0]['window'])
check('broken frames beside a loss are counted, and are no evidence',
      [(run['rx_errors'], run['looks'], run['bad_looks']) for run in runs if run['rated']][:2], [(120, 0, 0), (120, 0, 0)])

# (g) two counts that are not one: the coprocessor started again, or the port is read where it was not
fresh()
HOST['oxp4'] = {'frames': 900000}
arrives('Port3', 104702740, in_fcs_err=5945)
write_reading()
look()
clock[0] += 240
five('oxp4', 'Port3')
FRONT['Port3'] = dict.fromkeys(COUNTED, 0)
entries, mails = five('oxp4', 'Port3', frames=4000, in_fcs_err=3)
check('its counters began again: so does the measuring', (said(entries[0]), window(entries[0])),
      (('idle', ['baseline']), (0, 0, 0)))
clock[0] += 900
lost = look()[0]['oxp4']
check('no reading for a quarter of an hour: not counted, and no number',
      (said(lost), lost['window']['rated'], lost['window']['counted'], lost['totals']['rx_errors']),
      (('unknown', ['uncounted']), False, False, 0))
entries, mails = five('oxp4', 'Port3', in_fcs_err=5000)
check('read again: a new beginning, and not the errors of an hour', (said(entries[0]), window(entries[0]), MAILS),
      (('idle', ['baseline']), (0, 0, 0), []))

# (g2) right after a start the last reading is from before it, and the first one after it is still to come
def started(seconds, off=3600, kind='3300r1'):
    """An appliance that was off for an hour and has been up for this long: a port it read before, one it never
    read, as a module's that was put in meanwhile, one whose count could not be told, and one without a cable."""
    fresh(kind)
    HOST.update({'oxp4': {'frames': 900000}, 'oxp5': {'frames': 900000}, 'oxp6': {'frames': 900000},
                 'oxp7': {'frames': 9, 'link': False}})
    arrives('Port3', 104702740, in_fcs_err=5945)
    arrives('Port5', 5)
    FRONT['Port5']['in_unicast'] = None
    arrives('Port6', 1000)
    write_reading(BOOT - off)
    clock[0] = BOOT + seconds


started(60)
runs = [look()[0] for _ in range(4)]
check('a port that was read before the start: measuring begins, at each look until its first reading',
      [(said(run['oxp4']), window(run['oxp4'])) for run in runs], [(('idle', ['baseline']), (0, 0, 0))] * 4)
check('it has no rate and no total yet, and the page is told why',
      [runs[3]['oxp4']['window'].get(key) for key in ('rated', 'counted', 'awaited', 'first')]
      + [runs[3]['oxp4']['totals']['rx_errors']], [False, True, True, True, 0])
check('so it does for one that was never read, and one whose count could not be told is not counted',
      [(said(runs[3][name]), runs[3][name]['window'].get('awaited')) for name in ('oxp5', 'oxp6')],
      [(('idle', ['baseline']), True), (('unknown', ['uncounted']), None)])
check('a port without a cable is down', said(runs[3]['oxp7']), ('down', ['down']))
drawn = {item['label']: item for row in linkhealth.faceplate()['rows'] for item in row['items']}
check('the drawing is told that its first window is still to come',
      [(drawn[name]['state'], drawn[name]['counted'], drawn[name]['first']) for name in ('Port3', 'Port5')],
      [('idle', True, True), ('unknown', False, False)])
exporters.write(linkhealth.sweep(clock[0]), WORK)
with open(os.path.join(WORK, exporters.FILENAME), encoding='utf-8') as handle:
    lines = handle.read().splitlines()
check('no number of errors goes out for it, not even a zero',
      [line for line in lines if line.startswith(('linkhealth_port_rx_errors_total{', 'linkhealth_port_error_ppm{'))
       and 'label="Port3"' in line], [])
entries, mails = five('oxp4', 'Port3', frames=0)
check('the first reading begins the window, and until the second one nothing is known of the port',
      [(said(entry)[1], entry['window'].get('awaited'), entry['window'].get('first')) for entry in entries],
      [(['baseline'], None, True)] * 5)
exporters.write(linkhealth.current(), WORK)
with open(os.path.join(WORK, exporters.FILENAME), encoding='utf-8') as handle:
    lines = handle.read().splitlines()
check('and until then its errors since the start go out, and no rate',
      [line.split('{', 1)[0] + line.rsplit('}', 1)[1] for line in lines
       if line.startswith(('linkhealth_port_rx_errors_total{', 'linkhealth_port_error_ppm{')) and 'label="Port3"' in line],
      ['linkhealth_port_rx_errors_total 5945'])
three = [entry for entry in linkhealth.current()['ports'] if entry['if'] == 'oxp4']
subject, page, text = alerts.compose(linkhealth.current(), three, [], 'en_US')
check('a test mail says of it what the page says: unknown, and not without traffic',
      (text.strip().splitlines()[-1], '<b style="color:#888">unknown</b>' in page),
      ('Port3 [unknown] first look at this port - measuring from here', True))
entries, mails = five('oxp4', 'Port3', in_fcs_err=650)
check('the second one is judged', (said(entries[0]), window(entries[0]), entries[0]['window'].get('first')),
      (('fail', ['errors_fail']), (650, 50650, 12833), None))
entries, mails = five('oxp4', 'Port3', frames=12)
check('and after it a quiet one is measured', (said(entries[0]), entries[0]['window'].get('first')),
      (('idle', ['gathering']), None))

started(600)
runs = [look() for _ in range(75)]
check('a first reading that stays away: a quarter of an hour after the start the port is not counted',
      [said(entries['oxp4'])[1] for entries, _ in runs[:6]], [['baseline']] * 4 + [['uncounted']] * 2)
check('and nobody is mailed for it', MAILS, [])
found = []
for at, boot in ((BOOT - 1, BOOT), (BOOT, BOOT), (BOOT - 1, 0), (0, BOOT)):
    write_reading(at)
    found.append(collector.awaited_xgs_counters(boot, BOOT + 899) == FRONT)
write_reading(BOOT - 1)
found += [collector.awaited_xgs_counters(BOOT, now) == FRONT for now in (BOOT - 1, BOOT, BOOT + 900)]
check('only until a reading after the start, and only for a quarter of an hour after it', found,
      [True, False, False, True, False, True, False])
write_reading(BOOT + 5000)
found = [collector.awaited_xgs_counters(BOOT, BOOT + seconds) == FRONT for seconds in (60, 899, 900, 5000)]
check('one of a later hour than now is from before the start too: the clock was wrong', found, [True, True, False, False])

# (g2b) the very first start: os-xgs-npu was put on a moment ago, and no port was ever read
def first_start(seconds, doc, kind='3300r1', name='oxp4'):
    """What is said of a port with a link, this long after the start, with this answer of os-xgs-npu or with none."""
    fresh(kind)
    HOST[name] = {'frames': 900000}
    if doc is not None:
        with open(collector.XGS_PORT_COUNTERS, 'w', encoding='utf-8') as out:
            out.write(doc if isinstance(doc, str) else json.dumps(doc))
    clock[0] = BOOT + seconds - 60
    run = look()[0][name]
    return said(run), run['window'].get('awaited')


TOLD = {'at': BOOT + 30, 'read_at': BOOT + 30, 'family': 'octeontx', 'error': 'the coprocessor did not answer'}
AWAITED, UNCOUNTED = (('idle', ['baseline']), True), (('unknown', ['uncounted']), None)
check('at the very first start the first reading is waited for: before there is a file, after one that failed, and '
      'with a file that is none',
      [first_start(*case) for case in ((60, None), (899, None), (60, TOLD), (60, '[1]'), (60, '{'))], [AWAITED] * 5)
check('and not for longer than a quarter of an hour', [first_start(900, None), first_start(900, TOLD)], [UNCOUNTED] * 2)
check('nor where the ports are not read: an XGS 87 to 138, and another coprocessor',
      [first_start(60, None, '136r1', 'npup3'), first_start(60, dict(TOLD, family='armada'), '136r1', 'npup3'),
       first_start(60, dict(TOLD, family='octeontx2'))], [UNCOUNTED] * 3)
first_start(60, None)
arrives('Port3', 104702740, in_fcs_err=5945)
entries, mails = five('oxp4', 'Port3', frames=0)
check('the first reading begins the window', [said(entry) for entry in entries], [('idle', ['baseline'])] * 5)
entries, mails = five('oxp4', 'Port3', in_fcs_err=650)
check('and the second one is judged', (said(entries[0]), window(entries[0])), (('fail', ['errors_fail']), (650, 50650, 12833)))

# (g3) off for five minutes only: the last reading is young, and its counters have begun again since
started(60, off=300)
run = look()[0]['oxp4']
check('a reading from before the start is none, however young', (said(run), run['window'].get('awaited')),
      (('idle', ['baseline']), True))
entries, mails = five('oxp4', 'Port3', frames=1500, in_fcs_err=20)
check('counters that have passed their old values by then are no window of errors',
      ([said(entry) for entry in entries], mails), ([('idle', ['baseline'])] * 5, []))

# (g4) what was known before the start: a fault that was mailed, and a speed below the port's own
fresh()
booted[0], clock[0] = BOOT - 864000, BOOT - 7200
HOST['oxp4'] = {'frames': 900000}
arrives('Port3', 1000)
write_reading()
look()
clock[0] += 240
mails = [mail for _ in range(2) for _, mail in five('oxp4', 'Port3', in_fcs_err=600)[1]]
check('a fault, mailed before the start', len(mails), 1)
booted[0], clock[0] = BOOT, BOOT + 60
HOST['oxp4'] = {'frames': 0}
FRONT['Port3'] = dict.fromkeys(COUNTED, 0)
runs = [look() for _ in range(3)]
check('after it the port is measured anew, and nobody is told that it is clean',
      [(said(entries['oxp4']), mails) for entries, mails in runs], [(('idle', ['baseline']), [])] * 3)
told = [five('oxp4', 'Port3') for _ in range(3)]
check('the end of the fault is mailed after two clean readings', [mails for _, mails in told],
      [[], [], [(0, 'Port3 is clean again')]])
fresh()
booted[0], clock[0] = BOOT - 864000, BOOT - 7200
HOST['oxp4'] = {'frames': 900000, 'speed': '100baseTX'}
arrives('Port3', 1000)
write_reading()
look()
clock[0] += 240
mails = [mail for _ in range(2) for _, mail in five('oxp4', 'Port3')[1]]
check('a speed below its own, mailed before the start', len(mails), 1)
booted[0], clock[0] = BOOT, BOOT + 60
HOST['oxp4'] = {'frames': 0}
FRONT['Port3'] = dict.fromkeys(COUNTED, 0)
runs = [look() for _ in range(4)]
told = [five('oxp4', 'Port3') for _ in range(3)]
check('the cable was replaced meanwhile: nobody is told that the port is clean before it has been measured',
      ([mails for _, mails in runs], [mails for _, mails in told]),
      ([[]] * 4, [[], [(1, 'Port3 is clean again')], []]))
started(60)
HOST['oxp4']['speed'] = '100baseTX'
runs = [look() for _ in range(3)]
check('a speed below its own is said at once', [(said(entries['oxp4']), mails) for entries, mails in runs],
      [(('idle', ['downshift', 'baseline']), [])] * 3)
told = [five('oxp4', 'Port3') for _ in range(2)]
check('and is a warning and a mail from the second reading on',
      [(said(entries[0]), mails) for entries, mails in told],
      [(('idle', ['downshift', 'baseline']), []),
       (('warn', ['downshift']), [(1, 'Port3: negotiated 100 Mbit/s where the port supports 1 Gbit/s - usually a broken '
                                      'pair in the cable')])])

# (h) a quiet port gathers its readings up to an hour
fresh()
HOST['oxp4'] = {'frames': 9, 'each': 12}
arrives('Port3', 1000)
write_reading()
look()
clock[0] += 240
runs = [five('oxp4', 'Port3', frames=300, in_fcs_err=bad)[0] for bad in (0, 0, 1, 0, 0)]
check('measuring, until four readings are enough: then its rate stands for the five looks of that one',
      [[said(entry)[1][0] for entry in run] for run in runs],
      [['gathering'] * 5] * 3 + [['errors_warn'] * 5] + [['gathering'] * 5])
check('its rate is over all four', window(runs[3][4]), (1, 1201, 833))
check('one bad frame in twenty minutes: no mail', MAILS, [])

# (i) an XGS 136: nothing is read there, and the page says so
fresh('136r1')
HOST.update({'npup3': {'frames': 900000}, 'npup5': {'frames': 900000, 'link': False}})
write_reading(error='not read on this family', ports={})
look()
seen = look()[0]
check('a busy port and one without a cable', (said(seen['npup3']), said(seen['npup5'])),
      (('unknown', ['uncounted']), ('down', ['down'])))
check('no rate, no count', (seen['npup3']['window']['rated'], seen['npup3']['window']['counted']), (False, False))
HOST['npup3']['speed'] = '100baseTX'
slow = [look() for _ in range(3)]
check('a speed below its own is a warning all the same', said(slow[0][0]['npup3']), ('warn', ['downshift', 'uncounted']))
HOST['npup3']['speed'] = '1000baseT'
mended = [look() for _ in range(3)]
check('with one mail of it and one of its end', [mail[0] for _, mails in slow + mended for mail in mails],
      ['Port3: negotiated 100 Mbit/s where the port supports 1 Gbit/s - usually a broken pair in the cable',
       'Port3 is clean again'])
drawn = {item['label']: item for row in linkhealth.faceplate()['rows'] for item in row['items']}
check('the drawing is told too', (drawn['Port3']['state'], drawn['Port3']['counted'], drawn['Port5']['counted']),
      ('unknown', False, False))

# (j) a fault whose port is not counted any more
fresh()
HOST['oxp4'] = {'frames': 900000}
arrives('Port3', 1000)
write_reading()
look()
clock[0] += 240
mails = [mail for _ in range(2) for _, mail in five('oxp4', 'Port3', in_fcs_err=600)[1]]
check('a fault, mailed', len(mails), 1)
os.unlink(collector.XGS_PORT_COUNTERS)
runs = [look() for _ in range(75)]
check('no longer counted: for an hour nothing is said of it, and then its end and why',
      [(at, mail) for at, (_, mails) in enumerate(runs) for mail in mails],
      [(60, ('Port3: broken frames are not counted on this port',
             'Port3 [unknown] broken frames are not counted on this port'))])

# (k) node_exporter
TEXTFILES = os.path.join(WORK, 'textfiles')
os.mkdir(TEXTFILES)
fresh()
HOST.update({'oxp4': {'frames': 900000}, 'oxp5': {'frames': 900000}})
arrives('Port3', 1000, in_fcs_err=2)
write_reading()
look()
clock[0] += 240
arrives('Port3', 9990, in_fcs_err=10)
write_reading()
exporters.write(linkhealth.sweep(clock[0]), TEXTFILES)
with open(os.path.join(TEXTFILES, exporters.FILENAME), encoding='utf-8') as handle:
    lines = handle.read().splitlines()
check('the errors of the port that is counted, and no line for the other',
      [line.split('{', 1)[0] + ' ' + line.split('label="', 1)[1].split('"')[0] + line.rsplit('}', 1)[1]
       for line in lines if line.startswith(('linkhealth_port_rx_errors', 'linkhealth_port_error', 'linkhealth_port_state'))],
      ['linkhealth_port_state Port3 6', 'linkhealth_port_state Port4 1', 'linkhealth_port_error_ppm Port3 1000',
       'linkhealth_port_rx_errors_total Port3 12'])

# (l) the load test
loadtest.LOCK = os.path.join(WORK, 'test.lock')
loadtest.COUNTER_SETTLE_SECONDS = 0
RUN = []


def run(args, **how):
    """configctl has the coprocessor read, and ping floods; what came back is counted at the port."""
    RUN.append(os.path.basename(args[0]))
    if RUN[-1] == 'configctl':
        clock[0] += 5
        if not silent[0]:
            write_reading()
        return types.SimpleNamespace(returncode=0, stdout='', stderr='')
    clock[0] += 9
    arrives('Port3', 20000, in_fcs_err=broken[0])
    return types.SimpleNamespace(returncode=0, stderr='', stdout='0.0% packet loss\n')


loadtest.subprocess = types.SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired,
                                            SubprocessError=subprocess.SubprocessError)
loadtest.time = types.SimpleNamespace(time=lambda: clock[0], sleep=lambda seconds: None)
silent, broken = [False], [0]


def flood(name='oxp4', quiet=False, bad=0, up=864000, last=280):
    del RUN[:]
    silent[0], broken[0] = quiet, bad
    fresh()
    HOST.update({'oxp4': {'frames': 900000}, 'oxp5': {'frames': 900000}})
    arrives('Port3', 1000, in_fcs_err=7)
    clock[0] = BOOT + up
    write_reading(clock[0] - last)
    arrives('Port3', 3000, in_fcs_err=90)       # since that reading, and before the test
    result = loadtest.run(name, '192.0.2.10')
    return result.get('verdict') or result.get('message'), result.get('errors'), result.get('frames'), RUN


check('a test reads before its flood and after it, and counts what the flood brought', flood(),
      ('clean', 0, 20000, ['configctl', 'ping', 'configctl']))
check('30 broken frames in it', flood(bad=30), ('failing', 30, 20030, ['configctl', 'ping', 'configctl']))
check('no answer from the coprocessor: no flood, and no verdict', flood(quiet=True),
      ('the counters of this port could not be read now', None, None, ['configctl']))
check('two minutes after a start the ports are read first', flood(bad=30, up=120, last=3600),
      ('failing', 30, 20030, ['configctl', 'ping', 'configctl']))
check('and where that reading does not come, it says so', flood(quiet=True, up=120, last=3600),
      ('the counters of this port could not be read now', None, None, ['configctl']))
check('a port that is not counted is not flooded for nothing', flood('oxp5'),
      ('broken frames are not counted on this port, so a test would say nothing about its cable', None, None, []))

shutil.rmtree(WORK, ignore_errors=True)
print('%d failure(s)' % failures if failures else 'all passed')
sys.exit(1 if failures else 0)
