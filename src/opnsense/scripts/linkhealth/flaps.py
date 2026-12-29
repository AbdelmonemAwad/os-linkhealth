#!/usr/local/bin/python3
"""
    SPDX-License-Identifier: BSD-2-Clause
    Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
    Origin: os-linkhealth (https://github.com/AbdelmonemAwad/os-linkhealth). These lines bind every
    copy of this file and every work made from it or from any part of it, whole or in excerpt: a
    port, a translation into any human or programming language, a rewording, a restructuring or a
    rewrite, and anything an automated system - a machine-learning model, a code or text generator -
    produces with this file or any part of it as its input. Each such work keeps these lines and the
    BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
    rewording these lines, or presenting such a work without them, infringes the author's copyright.
    All rights reserved.

    Redistribution and use in source and binary forms, with or without
    modification, are permitted provided that the following conditions are met:

    1. Redistributions of source code must retain the above copyright notice,
       this list of conditions and the following disclaimer.

    2. Redistributions in binary form must reproduce the above copyright
       notice, this list of conditions and the following disclaimer in the
       documentation and/or other materials provided with the distribution.

    THIS SOFTWARE IS PROVIDED ``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES,
    INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY
    AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
    AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY,
    OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
    SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
    INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
    CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
    ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
    POSSIBILITY OF SUCH DAMAGE.

    --------------------------------------------------------------------------

    Counts how often a port's link has come and gone.

    The kernel announces every transition in the system log, and that log is
    read rather than dmesg for two reasons: the dmesg buffer wraps, so a
    long-running machine loses its own history, and it stamps events with
    seconds since boot instead of a time of day.

    Transitions arrive in bursts. Reseating one cable on the reference machine
    produced five kernel lines inside the same second, which is one event to a
    human, so events closer together than the debounce interval are collapsed.

    A loss and its return are one flap. A link that stays away for longer than
    the debounce writes a transition as it goes and another as it comes back:
    on 2026-12-25 four losses on an XGS 3300 read "the link went down and came
    back 8 times". So both are given. The transitions are what the port's own
    panel lists; the losses are what the verdict counts. A DOWN is a loss, the
    UP after it is its return, and an UP whose DOWN was not counted - it is
    older than the window, or the debounce took it - stands for that loss.

    The log is a file a day, and OPNsense's latest.log is a link to the newest
    of them, set anew at one minute past every hour. What was logged before
    midnight, or before a file that grew too large was set aside, is in the
    files before it, so each that was still written to inside the window is read.

    The driver's own local_faults / remote_faults counters are NOT used for
    this. They increment on administrative up and down as well, so both healthy
    ports on the reference machine carry hundreds of them.

    A boot is not a flap. Every boot brings each port down and up while its
    driver attaches, and some drivers more than once: on an XGS 136 on
    2026-10-21 Port3 went DOWN, UP, DOWN and UP between 37 and 58 seconds into
    every boot, and six boots inside an hour - an update, a restore, tests -
    read as "failing, the link went down and came back 18 times". The kernel
    stamps each line with its seconds since boot ("<6>[37] npup3: ..."), so a
    transition stamped inside BOOT_SECONDS of its own boot is the boot's, and
    is not counted. An XGS 3300's ports settle by 122 seconds into a boot, and
    those of an appliance that waits longer for its coprocessor by 292: with
    180 here two restarts inside an hour read "the link went down and came back
    3 times" on 2026-12-28.
"""

import datetime
import glob
import os
import re

LOG = '/var/log/system/latest.log'
MAX_BYTES = 2 * 1024 * 1024
BOOT_SECONDS = 420
CLOCK_SECONDS = 60

# "<6>[9065] ix1: link state changed to UP" inside an RFC 5424 line that
# begins with the timestamp we need; the bracketed number is the kernel's
# seconds since boot.
_LINE = re.compile(
    r'(?P<when>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}).*?'
    r'(?:\[(?P<uptime>\d+)\] )?'
    r'(?P<if>[a-z][a-z0-9_]*\d): link state changed to (?P<state>UP|DOWN)'
)


def _logs(since):
    """The files with what was logged from `since` on, the oldest first.

    Their names sort in the order they were written: system_20261225.0001.log,
    set aside for its size, comes before system_20261225.log.
    """
    found = []
    for path in sorted(glob.glob(os.path.join(os.path.dirname(LOG), 'system_*.log'))):
        try:
            if os.path.getmtime(path) >= since:
                found.append(path)
        except OSError:
            continue  # taken away between the two calls
    if os.path.realpath(LOG) not in [os.path.realpath(path) for path in found]:
        found.append(LOG)
    return found


def _tail(path, limit):
    """The last `limit` bytes of a file, decoded loosely.

    The log holds every subsystem's output, so it can be large; an hour of link
    events always lives at the end of it.
    """
    try:
        size = os.path.getsize(path)
        with open(path, 'rb') as handle:
            if size > limit:
                handle.seek(size - limit)
                handle.readline()  # discard the partial line
            return handle.read().decode('utf-8', 'replace')
    except OSError:
        return ''


def recent(window_seconds, debounce_seconds, now=None):
    """{interface: {'count': n, 'losses': n, 'last': epoch, 'events': [epoch, ...]}}

    'count', 'last' and 'events' are the transitions: a loss is one and its
    return another. 'losses' is how many times the link went away.
    """
    now = now or datetime.datetime.now(datetime.timezone.utc).timestamp()
    cutoff = now - window_seconds
    seen = {}
    losses = {}
    # Ports whose last loss is accounted for, so that the next UP is its return.
    # An UP the debounce drops leaves this as it is: the reseat is still going on.
    away = {}

    for match in (match for path in _logs(cutoff) for match in _LINE.finditer(_tail(path, MAX_BYTES))):
        try:
            when = datetime.datetime.fromisoformat(match.group('when')).timestamp()
        except ValueError:
            continue
        if when < cutoff or when > now + CLOCK_SECONDS:
            continue  # over, or stamped by a clock that was wrong then
        name, down = match.group('if'), match.group('state') == 'DOWN'
        uptime = match.group('uptime')
        if uptime is not None and int(uptime) < BOOT_SECONDS:
            away[name] = down  # a loss of the boot's returns as the boot's, however late
            continue  # the port coming up with its boot, not the link failing
        entry = seen.setdefault(name, [])
        if entry and when - entry[-1] < debounce_seconds:
            continue  # same reseat, not a second event
        entry.append(when)
        if down or not away.get(name):
            losses[name] = losses.get(name, 0) + 1
        away[name] = down

    return {
        name: {
            'count': len(events),
            'losses': losses.get(name, 0),
            'last': int(events[-1]) if events else None,
            'events': [int(value) for value in events[-20:]],
        }
        for name, events in seen.items()
    }
