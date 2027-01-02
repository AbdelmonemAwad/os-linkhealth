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
"""When a port is mailed about, when its end is, and what becomes of a mail that did not go out.

    python3 tools/test-alerts.py

The plugin's own sweep is run look by look, a minute apart, with stand-ins for what it reads. The mail goes
through Python's own smtplib to a mail server that is a script at the other end of a socket pair: nothing
listens on the network, and nothing leaves the test. What is held:

- a failing cable on a port that carries 300 frames a minute is mailed once, and its end once, after the cable
  was replaced; the looks between two rates, which know of no broken frame, are no end of it; it is mailed again
  where it gets worse, and collisions are found there as well;
- a stray frame in a thousand is no failing cable, also twice in a row, nor is what a link leaves behind each
  time it goes and comes, also after a look at fault for its losses, nor one such rate before hours of silence
  and one after them;
- a fault that comes and goes is a fault, its end, the fault again, and from there one mail every cooldown;
- a port that goes quiet or loses its cable is not called clean: its last mail gives the reason, and it is not
  over while the link still comes and goes between the looks;
- a speed that was mailed about is not over because the port has gone quiet;
- a mail the server refused, or that found no server, is sent once the server takes it, after 5, 10, 20, 40 and
  then every 60 minutes, and is not sent once its fault is over; a clock that was ahead does not hold it up, nor
  the reminder of a mail that went out by it;
- one the server may have taken is not sent twice: it cut the line after its yes, or fell silent after the text,
  or the run was stopped in the middle of it;
- who the server refused is said, and is not counted as mailed;
- a memory written by the release before this one is read."""
import datetime
import email
import email.policy
import json
import os
import shutil
import smtplib
import socket
import sys
import tempfile
import threading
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
import state        # noqa: E402

WORK = tempfile.mkdtemp(prefix='linkhealth-alerts-')
CONFIG = '''<opnsense>
  <system><hostname>fw</hostname><domain>example.net</domain><language>en_US</language></system>
  <OPNsense>
    <monit><general><mailserver>mail.example.net</mailserver><port>25</port></general></monit>
    <LinkHealth>
      <general><enabled>1</enabled><alert_address>noc@example.net, desk@example.net</alert_address></general>
    </LinkHealth>
  </OPNsense>
</opnsense>
'''
BOOT = 1790000000
clock = [0]
MAILS, BODIES, LOG, TOTALS = [], [], [], {}
STATE = os.path.join(WORK, 'state')

linkhealth.CONFIG = alerts.CONFIG = os.path.join(WORK, 'config.xml')
with open(linkhealth.CONFIG, 'w', encoding='utf-8', newline='\n') as handle:
    handle.write(CONFIG)
flaps.LOG = os.path.join(WORK, 'latest.log')
os.environ['SELFCHECK_RECORD'] = ''     # no self-check that has switched the mail off
linkhealth.log = lambda message, *level: LOG.append(message)
exporters.write = lambda status: None
collector.boottime = lambda: BOOT
alerts.time = types.SimpleNamespace(time=lambda: clock[0], strftime=time.strftime)
THRESHOLDS = json.dumps(collector.load_json('thresholds.json'))
collector.load_json = lambda name: json.loads(THRESHOLDS)
state.STATE_DIR = STATE
for name in ('BASELINE', 'STATUS', 'ALERTS', 'ACCUMULATOR', 'HISTORY'):
    setattr(state, name, os.path.join(STATE, '%s.json' % name.lower()))
real_send = alerts.send


def kept(settings, recipients, subject, body_html, body_text):
    MAILS.append((clock[0], subject.split('] ', 1)[1], body_text.strip().splitlines()[-1]))
    BODIES.append(body_html)


def fresh():
    """An appliance up for ten days, nothing in its log and nothing remembered, and a mail server that works."""
    shutil.rmtree(STATE, ignore_errors=True)
    with open(flaps.LOG, 'w', encoding='utf-8'):
        pass
    TOTALS.clear()
    del MAILS[:], LOG[:]
    clock[0] = BOOT + 864000
    alerts.send = kept


def link_is(word, ago=0):
    """The kernel's line about the port's link, stamped this many seconds before the last look."""
    when = clock[0] - ago
    stamp = datetime.datetime.fromtimestamp(when, datetime.timezone.utc).isoformat()
    with open(flaps.LOG, 'a', encoding='utf-8', newline='\n') as log:
        log.write('<13>1 %s fw.example.net kernel - - [meta sequenceId="1"] <6>[%d] igb0: link state changed to %s\n'
                  % (stamp, when - BOOT, word))


def look(frames=300, bad=0, link='active', speed=1000, up=True, collided=0):
    """A minute later: one sweep over a gigabit port that received this many frames, `bad` of them broken."""
    clock[0] += 60
    for name, more in (('frames', frames), ('bad', bad), ('collided', collided)):
        TOTALS[name] = TOTALS.get(name, 0) + more
    active = link == 'active'
    port = {
        'if': 'igb0', 'label': 'Port1', 'labelled': True, 'name': 'LAN', 'confkey': 'lan', 'bay': '', 'bay_note': '',
        'driver': 'igb', 'chip': '', 'kind': 'physical', 'caps': ['LINK', 'NETSTAT', 'COUNTERS'], 'mtu': 1500,
        'serves': [], 'counter_meta': {'crc_errs': {'class': 'cable', 'label': 'CRC errors'},
                                       'late_coll': {'class': 'duplex', 'label': 'late collisions'}},
        'link': {'state': link, 'admin_up': up, 'media': '', 'duplex': 'full', 'speed_mbps': speed if active else 0,
                 'max_speed_mbps': 1000, 'downshift': active and speed < 1000},
        'totals': {'rx_frames': TOTALS['frames'], 'rx_errors': TOTALS['bad'], 'tx_errors': 0},
        'counters': {'_rx_frames': TOTALS['frames'], 'crc_errs': TOTALS['bad'], 'late_coll': TOTALS['collided']},
        'optics': {'present': False}}
    collector.collect = lambda: {'chassis': {}, 'ports': [port], 'modules': {}}
    return linkhealth.sweep(clock[0])['ports'][0]['verdict']['state']


def mailed(since):
    """The mails from here on, each with the minutes since then."""
    return [((at - since) // 60, subject) for at, subject, _ in MAILS if at > since]


# (a) one broken frame in a hundred, on a port with 300 frames a minute
fresh()
look()
began = clock[0]
states = [look(bad=3) for _ in range(12 * 60)]
FAILING = 'Port1: 1% of received frames were corrupted (CRC errors: 12)'
check('300 frames a minute: a rate in every fourth look', states[:8], ['idle', 'idle', 'idle', 'fail'] * 2)
check('a failing cable, half a day: one mail, at the second rate', mailed(began), [(8, FAILING)])
replaced = clock[0]
link_is('DOWN')
[look(0, link='down') for _ in range(3)]
link_is('UP')
[look() for _ in range(60)]
check('the cable replaced: one mail that says so, at the second rate without a broken frame', mailed(replaced),
      [(11, 'Port1 is clean again')])

fresh()
look()
began = clock[0]
[look(bad=n % 4 == 0) for n in range(40)]
[look(bad=3) for _ in range(12)]
check('one broken frame in every rate, then three in every look: a warning, and a second mail when it is worse',
      mailed(began), [(20, 'Port1: 833 corrupted frames per million (CRC errors: 1)'), (48, FAILING)])
fresh()
look()
began = clock[0]
[look(collided=3) for _ in range(60)]
check('collisions on a full-duplex link with 300 frames a minute: one mail', mailed(began),
      [(8, 'Port1: collisions on a full-duplex link (12) - the two ends disagree about duplex')])

# (b) what is no failing cable
fresh()
look()
began = clock[0]
states = [look(bad=1 if n in (1, 5) else 0) for n in range(12)]
check('one stray frame in a thousand, twice in a row: at fault to look at, and no mail',
      (states[3::4], mailed(began)), (['warn', 'warn', 'ok'], []))
fresh()
look()
began = clock[0]
states = []
for turn in range(48):      # a PC that sleeps and wakes every half an hour, and five broken frames each time
    link_is('DOWN', -20)
    link_is('UP', -23)
    states += [look(100, bad=5)] + [look(100) for _ in range(29)]
check('a link that goes and comes, and leaves broken frames each time: no mail in a day',
      (sorted(set(states)), mailed(began)), (['fail', 'idle', 'ok'], []))
fresh()
[look(100) for _ in range(9)]
for ago in (3510, 1800, -20):
    link_is('DOWN', ago)
    link_is('UP', ago - 5)
began = clock[0]
states = [look(100, bad=6), look(200)]
check('a look at fault for three losses, and then one for the frames broken by them: not twice the same fault',
      (states, mailed(began)), (['warn', 'fail'], []))
fresh()
look(20)
began = clock[0]
states = []
for turn in range(3):       # a PC on a port that is hardly used is restarted every hour, and its link goes twice
    for minute in range(60):
        moved = {0: 'DOWN', 1: 'UP', 3: 'DOWN', 4: 'UP'}.get(minute)
        if moved:
            link_is(moved, -20)
        states.append(look(20, bad=bool(moved) or minute == 30))
check('broken frames in the four looks in which its link went and came, and one stray frame: no mail',
      ('fail' in states, mailed(began)), (True, []))
fresh()
look(600)
began = clock[0]
link_is('UP', -20)
[look(600, bad=6) for _ in range(8)]
check('a failing cable that was plugged in just now: that look is not held against the others',
      [minutes for minutes, _ in mailed(began)], [4])

fresh()
look()
began = clock[0]
[look(bad=3) for _ in range(4)] + [look(1) for _ in range(125)] + [look(bad=3) for _ in range(4)]
check('one rate with broken frames, two hours of nothing, and one more: not two in a row', mailed(began), [])
[look(bad=3) for _ in range(4)]
check('and the next one is the second', len(mailed(began)), 1)

# (c) a rate on a port that carries enough for one a minute, in three looks of every ten
fresh()
look(5000)
began = clock[0]
for turn in range(24 * 6):
    [look(5000, bad=50) for _ in range(3)] + [look(5000) for _ in range(7)]
BROKEN = 'Port1: 1% of received frames were corrupted (CRC errors: 50)'
check('comes and goes all day: a fault, its end, the fault again, and then one mail every six hours',
      mailed(began), [(2, BROKEN), (5, 'Port1 is clean again'), (12, BROKEN), (372, BROKEN), (732, BROKEN),
                      (1092, BROKEN)])
last = clock[0] - 7 * 60
[look(5000) for _ in range(173)]
[look(300, bad=n % 90 == 1) for n in range(300)]
check('and one end, a whole cooldown after the last of it: a stray frame now and then does not put it off',
      mailed(last), [(360, 'Port1 is clean again')])

# (d) the cable is pulled, the port is switched off, or it goes quiet: nothing was found clean
for what, how, word, reason in (
        ('pulled', {'link': 'down'}, 'down', 'no cable, or nothing answering at the other end'),
        ('switched off', {'link': 'disabled', 'up': False}, 'disabled', 'port is switched off in the configuration')):
    fresh()
    look(5000)
    [look(5000, bad=50) for _ in range(3)]
    began = clock[0]
    link_is('DOWN')
    states = {look(0, **how) for _ in range(180)}
    check('a failing cable, then the port %s: one last mail, with the reason' % what,
          ([subject for _, subject in mailed(began)], len(states)), (['Port1: ' + reason], 1))
    check('and "%s" is not written in green there' % word, '<b style="color:#888">%s</b>' % word in BODIES[-1], True)
fresh()
look()
[look(bad=3) for _ in range(12)]
began = clock[0]
[look(2) for _ in range(180)]
check('a failing cable, then a port that is hardly used: the same',
      [subject.replace('122', '120') for _, subject in mailed(began)],
      ['Port1: only 120 frames in this window - not enough traffic to judge'])

fresh()
look(5000)
[look(5000, bad=50) for _ in range(3)]
began = clock[0]
states = [look(300 if n % 3 else 20000, bad=not n % 3) for n in range(60)]
check('a failing cable, then one broken frame in 20,000: better, and not called clean',
      (states[:6], mailed(began)), (['watch', 'idle', 'idle'] * 2, []))
fresh()
look(20)
for ago in (2400, 1200, -20):
    link_is('DOWN', ago)
    link_is('UP', ago - 5)
began = clock[0]
[look(20) for _ in range(2)]
for minute in range(180):   # from here on it is there for some seconds every quarter of an hour, between two looks
    if minute % 15 == 14:
        link_is('UP', -10)
        link_is('DOWN', -40)
    look(0, link='down')
FLAPS = 'Port1: the link went down and came back 3 times in the last hour'
check('a link that is out at every look and still comes and goes: it is not over', mailed(began), [(2, FLAPS)])
began = clock[0]
[look(0, link='down') for _ in range(180)]
check('and once it stays out, one last mail with the reason', [subject for _, subject in mailed(began)],
      ['Port1: no cable, or nothing answering at the other end'])

# (e) 100 Mbit/s on a gigabit port: mailed by day, and as slow at night, when it warns of nothing
fresh()
look(5000, speed=100)
began = clock[0]
[look(5000, speed=100) for _ in range(5)]
[look(20, speed=100) for _ in range(600)]
SLOW = 'Port1: negotiated 100 Mbit/s where the port supports 1 Gbit/s - usually a broken pair in the cable'
check('as slow and quiet for ten hours: not called clean', mailed(began), [(2, SLOW)])
began = clock[0]
[look(20) for _ in range(5)]
check('1 Gbit/s again: clean', [subject for _, subject in mailed(began)], ['Port1 is clean again'])

# (f) a memory from the release before: a port mailed about four hours ago, for losses that are over
fresh()
look(5000)
state.save_alerts({'updated': clock[0], 'ports': {'igb0': {
    'state': 'warn', 'streak': 200, 'spell': 200, 'last_seen': clock[0],
    'alerted_state': 'warn', 'alerted_at': clock[0] - 4 * 3600}}})
began = clock[0]
[look(5000) for _ in range(3)]
check('the memory of the release before is read', mailed(began), [(2, 'Port1 is clean again')])


# ---------------------------------------------------------------------------------------- the mail itself

class Peer:
    """A mail server's side of the conversation, at the other end of a socket pair. It takes the message, but
    for what `how` says: 'away' - nobody there; or the step it fails at, and how."""

    def __init__(self, how=''):
        self.how, self.taken, self.calls = how, [], 0

    def socket(self, host, port, timeout):
        self.calls += 1
        if self.how == 'away':
            raise ConnectionRefusedError(61, 'Connection refused')
        ours, theirs = socket.socketpair()
        ours.settimeout(0.5)
        threading.Thread(target=self.talk, args=(theirs,), daemon=True).start()
        return ours

    def talk(self, line):
        with line, line.makefile('rb') as heard:
            line.sendall(b'220 mail.example.net\r\n')
            for raw in heard:
                word = raw.decode().strip().upper()
                if word.startswith('RCPT') and 'DESK@' in word and self.how == 'one unknown':
                    line.sendall(b'550 no such mailbox\r\n')
                elif word == 'DATA':
                    line.sendall(b'354 go on\r\n')
                    text = []
                    while not text or text[-1] != b'.\r\n':
                        text.append(heard.readline())
                    if self.how == 'too busy':
                        line.sendall(b'451 try again later\r\n')
                        continue
                    self.taken.append(b''.join(text).decode())
                    if self.how == 'silent':
                        time.sleep(1.5)
                        return
                    line.sendall(b'250 taken\r\n')
                elif word == 'QUIT':
                    if self.how != 'cuts the line':
                        line.sendall(b'221 goodbye\r\n' if self.how != 'odd goodbye' else b'500 what\r\n')
                    return
                else:
                    line.sendall(b'250 mail.example.net\r\n')


def server(how=''):
    peer = Peer(how)
    smtplib.SMTP._get_socket = lambda self, host, port, timeout: peer.socket(host, port, timeout)
    alerts.send = real_send
    return peer


def failing_port():
    """A port found at fault, one look before its mail is due."""
    fresh()
    look(5000)
    look(5000, bad=50)


def said(word):
    return [line for line in LOG if word in line]


def subjects(peer):
    return [str(email.message_from_string(text, policy=email.policy.default)['Subject']).split('] ', 1)[1]
            for text in peer.taken]


failing_port()
peer = server()
look(5000, bad=50)
check('a server that takes it: one mail, to both',
      (peer.calls, len(peer.taken), said('mailed')),
      (1, 1, ['mailed 1 fault(s) and 0 recovery(ies) to noc@example.net, desk@example.net']))
[look(5000, bad=50) for _ in range(10)]
check('and no second one', (peer.calls, said('could not')), (1, []))

for how, what in (('away', 'nobody at the port'), ('too busy', 'a server that refuses the message for now')):
    failing_port()
    peer = server(how)
    began, tries = clock[0], []
    for minute in range(1, 200):
        before = peer.calls
        look(5000, bad=50)
        tries += [minute] if peer.calls > before else []
    check('%s: tried again after 5, 10, 20, 40 and then every 60 minutes' % what, tries, [1, 6, 16, 36, 76, 136, 196])
    check('%s: each time the log says when' % what, [line.rsplit('; ', 1)[-1] for line in said('could not send mail')],
          ['it is tried again in %d minute(s)' % n for n in (5, 10, 20, 40, 60, 60, 60)])
    peer = server()
    [look(5000, bad=50) for _ in range(70)]
    check('%s, then it is back: one mail' % what, (peer.calls, len(peer.taken)), (1, 1))
    check('%s: the wait is forgotten' % what, state.load_alerts().get('mail'), None)

failing_port()
server('away')
look(5000, bad=50)
[look(5000) for _ in range(3)]
peer = server()
[look(5000) for _ in range(30)]
check('the fault is over before the server is back: no mail of it, nor of its end', peer.calls, 0)

failing_port()
look(5000, bad=50)
server('away')
[look(5000) for _ in range(2)]
peer = server()
[look(5000) for _ in range(10)]
check('an end that did not go out is sent as well', subjects(peer), ['Port1 is clean again'])
fresh()
look()
[look(bad=3) for _ in range(8)]
server('away')
[look(1) for _ in range(63)]
peer = server()
[look(1) for _ in range(120)]
check('an end for want of frames that did not go out: it does not become a clean one', subjects(peer),
      ['Port1: only 60 frames in this window - not enough traffic to judge'])

failing_port()
server('away')
clock[0] += 4 * 3600        # the clock of the appliance is four hours ahead at its boot
state.save_baseline(BOOT, state.load_baseline(BOOT)['ports'], clock[0])
look(5000, bad=50)
clock[0] -= 4 * 3600
peer = server()
state.save_baseline(BOOT, state.load_baseline(BOOT)['ports'], clock[0])
[look(5000, bad=50) for _ in range(3)]
check('a clock that was four hours ahead does not hold the mail up', len(peer.taken), 1)

fresh()
look(5000)
[look(5000, bad=50) for _ in range(3)]
clock[0] -= 4 * 3600        # it was set right again after the mail
state.save_baseline(BOOT, state.load_baseline(BOOT)['ports'], clock[0])
del MAILS[:]
began = clock[0]
[look(5000, bad=50) for _ in range(8 * 60)]
check('nor does it hold up the reminder', mailed(began), [(1, BROKEN), (361, BROKEN)])


def stopped(*args):
    MAILS.append((clock[0], 'x] cut', ''))
    raise KeyboardInterrupt


failing_port()
alerts.send = stopped
try:
    look(5000, bad=50)
except KeyboardInterrupt:
    pass
alerts.send = kept
[look(5000, bad=50) for _ in range(90)]
check('a run that is stopped while it mails: not mailed again at the next look', len(MAILS), 1)

for how, what in (('cuts the line', 'cuts the line instead of a goodbye'), ('odd goodbye', 'answers the goodbye oddly'),
                  ('silent', 'has the text, and says nothing for longer than the timeout')):
    failing_port()
    peer = server(how)
    [look(5000, bad=50) for _ in range(90)]
    check('a server that %s: not sent again' % what, (len(peer.taken), said('could not')), (1, []))
check('and the log says of the silent one that nobody knows', len(said('did not say whether it took the mail')), 1)

failing_port()
peer = server('one unknown')
look(5000, bad=50)
check('a recipient the server does not know: said, and the other one is mailed',
      (len(peer.taken), said('mailed'), said('refused')),
      (1, ['mailed 1 fault(s) and 0 recovery(ies) to noc@example.net'], ['the mail server refused desk@example.net']))

check('what was broken is named in the language of the mail, the largest first, and by its own name where nobody has one',
      alerts._causes(str.upper, {'rx_fcs_error': 2, 'rx_runt': 1, 'rx_over': 1200},
                     {'counter_meta': {'rx_fcs_error': {'label': 'CRC errors'}, 'rx_over': {'label': 'too long'}}}),
      'TOO LONG: 1,200 \u00b7 CRC ERRORS: 2 \u00b7 RX_RUNT: 1')

shutil.rmtree(WORK, ignore_errors=True)
print('%d failure(s)' % failures if failures else 'all passed')
sys.exit(1 if failures else 0)
