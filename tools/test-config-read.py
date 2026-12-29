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
"""The readers of config.xml while OPNsense saves it.

OPNsense saves the file in place: Config::save() empties it, builds the new text and then writes it, so a
read in between finds nothing, or a text without its end. Each reader here is asked with a save under way -
the file emptied, a part of the text a moment later, all of it at last - and says what the whole file says.
One that stays without its end, and one that is not there, are answered as files that cannot be read:
by the defaults, with no port named and the mail in English.

    python3 tools/test-config-read.py"""
import json
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'linkhealth')
sys.path.insert(0, SCRIPTS)
import alerts                                                            # noqa: E402
import collector                                                         # noqa: E402
import linkhealth                                                        # noqa: E402

failures = 0
checks = 0


def check(name, got, want):
    global failures, checks
    checks += 1
    ok = got == want
    failures += 0 if ok else 1
    print('%s %s%s' % ('ok  ' if ok else 'FAIL', name, '' if ok else ' - got %r, want %r' % (got, want)))


def write(path, text):
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


def patience(seconds):
    """How long a save is waited for: the seconds the scripts have, but for a file that never gets its end"""
    for module in (collector,):
        module.SAVE_WAIT = seconds


def saving(path, text):
    """A save as OPNsense makes it: the file emptied now, a part of the text later, then all of it."""
    def rest():
        for part in (text[:len(text) // 2], text):
            time.sleep(0.25)
            write(path, part)
    write(path, '')
    thread = threading.Thread(target=rest)
    thread.start()
    return thread


with open(os.path.join(SCRIPTS, 'thresholds.json'), encoding='utf-8') as handle:
    THRESHOLDS = json.load(handle)


def asked():
    """Whether a sweep runs at all, whom it mails, and the ports set apart: without the file, on, nobody, none"""
    values, _ = linkhealth.settings(THRESHOLDS)
    return values['enabled'], values['recipients'], {name: port['watch'] for name, port in values['ports'].items()}


CONFIG = ('<opnsense><system><language>ar_SA</language></system><interfaces><lan><if>igb1</if><descr>Office</descr></lan>'
          '</interfaces><OPNsense><LinkHealth><general><enabled>0</enabled><alert_address>noc@example.org</alert_address>'
          '</general><ports><port><interface>igb1</interface><enabled>0</enabled></port></ports></LinkHealth></OPNsense>'
          '</opnsense>')

# (what reads it, how it is asked, what it answers for a file that cannot be read)
READERS = (
    ('linkhealth.py settings(), what a sweep goes by', asked, (True, '', {})),
    ('collector.py read_descriptions()', collector.read_descriptions, {}),
    ('alerts.py system_language(), the mail\'s', alerts.system_language, 'en_US'),
)


with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, 'config.xml')
    linkhealth.CONFIG = collector.CONFIG_XML = alerts.CONFIG = path
    for name, ask, unread in READERS:
        write(path, CONFIG)
        whole = ask()
        check('%s: the file read' % name, whole != unread, True)
        save = saving(path, CONFIG)
        got = ask()
        save.join()
        check('%s: a save under way waited for' % name, got, whole)
        write(path, CONFIG[:-len('</opnsense>')])
        patience(0.4)
        began = time.monotonic()
        got = ask()
        check('%s: one that stays without its end cannot be read, and is waited for no longer' % name,
              (got, 0.4 <= time.monotonic() - began < 2), (unread, True))
        patience(5.0)
        os.remove(path)
        began = time.monotonic()
        got = ask()
        check('%s: one that is not there cannot be read, and is not waited for' % name,
              (got, time.monotonic() - began < 2), (unread, True))

print('%d of %d checks failed' % (failures, checks) if failures else '%d checks passed' % checks)
sys.exit(1 if failures else 0)
