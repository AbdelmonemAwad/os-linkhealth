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
"""How the losses of a port's link are counted, and what the verdict and the mail say of them.

    python3 tools/test-flaps.py

A loss and its return are one flap (src/opnsense/scripts/linkhealth/flaps.py). Each case writes a system
log of its own, with the kernel's lines as OPNsense's log has them, and reads it:

- the eight lines of four losses measured on an XGS 3300 on 2026-12-25 are eight changes and four losses;
- a reseat of five lines in one second is one loss, and so is a cable whose contacts bounce as it returns;
- a port that goes down and stays down lost its link once, and an UP whose DOWN is older than the window,
  or not in the log, stands for that loss;
- a link that comes and goes every few seconds goes on being counted, whichever lines the debounce takes;
- a boot's lines are no loss, nor is the late return of a link the boot took down;
- a loss before midnight, or before the log was set aside for its size, is in another file than the last one,
  and is counted, once; a file that was not written to since the hour began is not read;
- a line stamped by a clock that was ahead is not counted;
- the verdict and the mail say the losses, and warn and fail at the numbers in thresholds.json."""
import datetime
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'linkhealth'))
import alerts               # noqa: E402
import collector            # noqa: E402
import flaps                # noqa: E402
import verdict as verdicts  # noqa: E402

THRESHOLDS = collector.load_json('thresholds.json')
NOW = datetime.datetime(2026, 12, 25, 22, 0, tzinfo=datetime.timezone.utc)
failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    failures += 0 if ok else 1
    print('%s %s%s' % ('ok  ' if ok else 'FAIL', name, '' if ok else ' - got %r, want %r' % (got, want)))


def lines(*moments, port='oxp7', uptime=90000, day=25):
    """The log's lines for moments written as '21:02:32 DOWN'; `uptime` is the kernel's own stamp on them."""
    return ['<13>1 2026-12-%02dT%s+00:00 fw.example.net kernel - - [meta sequenceId="1"] <6>[%d] %s: '
            'link state changed to %s\n' % (day, moment.split()[0], uptime, port, moment.split()[1])
            for moment in moments]


def read(log):
    """What flaps.recent() makes of those lines at 22:00, over the hour before."""
    with tempfile.TemporaryDirectory() as tmp:
        flaps.LOG = os.path.join(tmp, 'latest.log')
        with open(flaps.LOG, 'w', encoding='utf-8', newline='\n') as handle:
            handle.writelines(log)
        return flaps.recent(THRESHOLDS['flaps']['window_seconds'], THRESHOLDS['flaps']['debounce_seconds'],
                            NOW.timestamp())


def counted(log, port='oxp7'):
    """(changes, losses) of one port."""
    found = read(log).get(port) or {}
    return found.get('count'), found.get('losses')


# (a) a loss and its return
MEASURED = lines('21:02:32 DOWN', '21:03:53 UP', '21:21:12 DOWN', '21:22:33 UP',
                 '21:34:18 DOWN', '21:35:40 UP', '21:52:26 DOWN', '21:52:43 UP')
check('four losses on an XGS 3300: eight changes, four losses', counted(MEASURED), (8, 4))
check('down, and still down', counted(lines('21:50:00 DOWN')), (1, 1))
check('the last of two losses still going on', counted(lines('21:10:00 DOWN', '21:11:00 UP', '21:59:30 DOWN')), (3, 2))
check('a DOWN older than the hour, its UP in it', counted(lines('20:59:00 DOWN', '21:05:00 UP')), (1, 1))
check('a log that begins with an UP', counted(lines('21:05:00 UP', '21:30:00 DOWN', '21:31:00 UP')), (3, 2))
check('a loss that ended before the hour', read(lines('20:50:00 DOWN', '20:51:00 UP')), {})
check('two DOWNs, the UP between them not in the log', counted(lines('21:10:00 DOWN', '21:30:00 DOWN')), (2, 2))

# (b) what the debounce takes is one reseat
check('a reseat of five lines in one second', counted(lines(
    '21:10:00 DOWN', '21:10:00 UP', '21:10:00 DOWN', '21:10:00 UP', '21:10:00 DOWN', '21:10:01 UP')), (1, 1))
check('a cable out for 20 seconds, five lines as it returns', counted(lines(
    '21:10:00 DOWN', '21:10:20 UP', '21:10:20 DOWN', '21:10:20 UP', '21:10:21 DOWN', '21:10:21 UP')), (2, 1))
check('a reseat that takes six seconds', counted(lines(
    '21:10:00 DOWN', '21:10:02 UP', '21:10:04 DOWN', '21:10:06 UP')), (2, 1))
check('back for two seconds, then away for minutes', counted(lines(
    '21:10:00 DOWN', '21:10:20 UP', '21:10:22 DOWN', '21:30:00 UP')), (3, 2))
CHATTER = ['21:10:%02d %s' % (second, word) for start in range(0, 40, 5)
           for second, word in ((start, 'DOWN'), (start + 3, 'UP'))]
check('away for 3 seconds of every 5: each loss', counted(lines(*CHATTER)), (8, 8))
check('the same log begun at an UP: each loss still', counted(lines(*CHATTER[1:])), (8, 8))

# (c) each port its own
found = read(lines('21:10:00 DOWN', port='ix0') + lines('21:10:01 DOWN', port='ix1') +
             lines('21:11:00 UP', port='ix0') + lines('21:40:00 UP', port='ix1') + lines('21:41:00 DOWN', port='ix0'))
check('two ports in one log', {name: (flap['count'], flap.get('losses')) for name, flap in found.items()},
      {'ix0': (3, 2), 'ix1': (2, 1)})

# (d) a boot
check('a boot takes the port down and up twice', read(lines(
    '21:10:37 DOWN', '21:10:41 UP', '21:10:50 DOWN', '21:10:58 UP', uptime=50)), {})
check('the boot takes the link down, it returns after eight minutes', counted(
    lines('21:10:40 DOWN', uptime=40) + lines('21:18:00 UP', uptime=480)), (1, 0))
check('two restarts of an appliance whose ports settle after 292 seconds', read(
    lines('21:10:03 UP', uptime=268) + lines('21:10:04 DOWN', uptime=288) + lines('21:10:07 UP', uptime=292) +
    lines('21:34:53 UP', uptime=269) + lines('21:34:54 DOWN', uptime=289) + lines('21:34:58 UP', uptime=292)), {})
check('a loss eight minutes after a boot', counted(
    lines('21:10:03 UP', uptime=268) + lines('21:14:00 DOWN', '21:14:30 UP', uptime=480)), (2, 1))
check('a loss, a boot, a loss', counted(
    lines('21:05:00 DOWN') + lines('21:10:40 DOWN', '21:10:45 UP', uptime=40) +
    lines('21:40:00 DOWN', '21:41:00 UP', uptime=1800)), (3, 2))


# (e) the files the log is kept in: one a day, and one more each time it grew too large, with latest.log as the
# name of the last of them
def files(now, *written, latest=-1):
    """The losses in the hour before `now`, of files given as (name, last write, lines), and which were opened."""
    opened = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, last, log in written:
            path = os.path.join(tmp, name)
            with open(path, 'w', encoding='utf-8', newline='\n') as handle:
                handle.writelines(log)
            os.utime(path, (last.timestamp(), last.timestamp()))
        flaps.LOG = os.path.join(tmp, 'latest.log')
        if latest is not None:
            os.symlink(os.path.join(tmp, written[latest][0]), flaps.LOG)
        tail = flaps._tail
        flaps._tail = lambda path, limit: opened.append(os.path.basename(os.path.realpath(path))) or tail(path, limit)
        try:
            found = flaps.recent(THRESHOLDS['flaps']['window_seconds'], THRESHOLDS['flaps']['debounce_seconds'],
                                 now.timestamp())
        finally:
            flaps._tail = tail
    flap = found.get('oxp7') or {}
    return (flap.get('count'), flap.get('losses')), opened


def at(day, clock):
    return datetime.datetime.fromisoformat('2026-12-%02dT%s+00:00' % (day, clock))


BEFORE = lines('23:20:00 DOWN', '23:21:00 UP', '23:40:00 DOWN', '23:41:00 UP', '23:59:30 DOWN')
AFTER = lines('00:00:30 UP', '00:05:00 DOWN', '00:06:00 UP', day=26)
OLD = lines('23:30:00 DOWN', '23:31:00 UP', day=24)
DAYS = (('system_20261224.log', at(24, '23:58:00'), OLD), ('system_20261225.log', at(25, '23:59:30'), BEFORE),
        ('system_20261226.log', at(26, '00:06:00'), AFTER))
check('three losses before midnight, one after it, and one over midnight',
      files(at(26, '00:10:00'), *DAYS), ((8, 4), ['system_20261225.log', 'system_20261226.log']))
check('in the first minutes of a day, the name of the last file still at the day before',
      files(at(26, '00:00:40'), DAYS[0], DAYS[1], ('system_20261226.log', at(26, '00:00:30'), AFTER[:1]), latest=1),
      ((6, 3), ['system_20261225.log', 'system_20261226.log']))
check('two hours into the day: the day before is not read again',
      files(at(26, '02:00:00'), *DAYS)[1], ['system_20261226.log'])
check('set aside for its size', files(
    at(25, '22:00:00'), ('system_20261225.0001.log', at(25, '21:20:00'), lines('21:10:00 DOWN', '21:11:00 UP')),
    ('system_20261225.0002.log', at(25, '21:40:00'), lines('21:30:00 DOWN')),
    ('system_20261225.log', at(25, '21:50:00'), lines('21:41:00 UP', '21:50:00 DOWN'))),
    ((5, 3), ['system_20261225.0001.log', 'system_20261225.0002.log', 'system_20261225.log']))
check('no file by its day, latest.log alone', files(at(25, '22:00:00'), ('latest.log', at(25, '21:53:00'), MEASURED),
                                                    latest=None), ((8, 4), ['latest.log']))
check('a clock that was four hours ahead at the boot', counted(
    lines('21:10:00 DOWN', '21:11:00 UP') + lines('01:40:00 DOWN', '01:41:00 UP', day=26)), (2, 1))

# (f) what is said of them: a port with 50,000 clean frames, so that the losses alone decide
RECORD = {'link': {'admin_up': True, 'state': 'active', 'media': '1000baseT', 'duplex': 'full', 'downshift': False},
          'caps': [], 'counter_meta': {}, 'optics': {'present': False}}


def judged(log):
    return verdicts.judge(RECORD, {'_rx_frames': 50000}, True, read(log).get('oxp7'), THRESHOLDS, 60)


SENTENCE = 'the link went down and came back 4 times in the last hour'
reason = judged(MEASURED)['reasons'][0]
check('the verdict on the four losses', (reason['code'], reason['text']), ('flapping_warn', SENTENCE))
check('the number the page puts in its own sentence', reason['params'], {'count': 4})
check('the mail', alerts.reason_text(lambda text: text, reason, RECORD), SENTENCE)
for losses, state in ((0, 'ok'), (2, 'ok'), (3, 'warn'), (9, 'warn'), (10, 'fail')):
    log = [line for n in range(losses) for line in lines('21:%02d:00 DOWN' % (5 * n + 2), '21:%02d:00 UP' % (5 * n + 4))]
    check('%d losses in an hour' % losses, judged(log)['state'], state)

print('%d failure(s)' % failures if failures else 'all passed')
sys.exit(1 if failures else 0)
