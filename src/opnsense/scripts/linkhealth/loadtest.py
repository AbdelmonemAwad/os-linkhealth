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

    Asks a quiet port a direct question.

    A port carrying no traffic produces no errors, so passive watching can
    never clear it or condemn it. This pushes a known number of frames at the
    host on the other end and counts how many came back damaged - the method
    that both proved a fibre fault and, after the cable was fixed, proved it
    gone, on the machine this plugin was written for.

    Two honesty rules are baked in:

      * Packet loss alone is never a verdict. A switch answering a flood of
        pings dropped 0.6% of them with zero damaged frames, because its CPU
        was protecting itself. The damaged-frame count is what is judged; the
        loss figure is shown beside it as context.
      * The test saturates the link while it runs, so it is never automatic,
        never scheduled, and only ever one at a time.
"""

import fcntl
import os
import re
import subprocess
import time

import collector
import state
import verdict as verdicts

LOCK = '/var/run/linkhealth-test.lock'

# How long a test that was asked for may take to begin, before "running" with nobody at it is not believed.
STARTING_SECONDS = 60

# How long to wait after the flood before reading the counters again. Measured on the
# reference appliance: ix refreshes its interface counters about every 500 ms.
COUNTER_SETTLE_SECONDS = 1.0

# The frames of an XGS's front port are counted at the port, and os-xgs-npu reads them every five minutes. A test
# has them read before its flood and after it: this asks the coprocessor, over its console on the XGS 3300, and
# waits for that while another plugin has it.
READ_NOW = ['/usr/local/sbin/configctl', 'xgs', 'portstats', 'collect']
READ_SECONDS = 120


def result_path(interface):
    return os.path.join(state.STATE_DIR, 'test-%s.json' % re.sub(r'[^a-z0-9]', '', interface))


def neighbours(interface):
    """Addresses seen behind this port, nearest thing to "who is plugged in"."""
    snapshot = collector.collect()
    for port in snapshot['ports']:
        if port['if'] == interface:
            return port.get('reached') or port.get('serves') or []
    return []


def at_hand(interface, port, target):
    """Whether an address somebody named is at the end of this port's own cable.

    One that was seen behind the port is. So is one that is sent out of this port with no router between, which is
    how a provider's machine is named for a port that leads out. Behind a bridge nobody knows the port of a machine
    that has been quiet, so it is asked for one frame first.
    """
    if target in (port.get('reached') or port.get('serves') or []):
        return True
    route = collector._run(['/sbin/route', '-n', 'get', '-inet6' if ':' in target else '-inet', target])
    out = re.search(r'^\s*interface: (\S+)', route, re.M)
    if not out or re.search(r'^\s*gateway: ', route, re.M):
        return False
    interfaces = collector.parse_ifconfig(collector._run(['/sbin/ifconfig', '-a']))
    if collector.cable_of(out.group(1), interfaces) == interface:
        return True
    collector._run(['/sbin/ping', '-q', '-c', '1', '-t', '2', target])
    return target in neighbours(interface)


def _read_now():
    """Have the front ports of an XGS read, and say whether that could be asked for."""
    try:
        return subprocess.run(READ_NOW, capture_output=True, text=True, timeout=READ_SECONDS).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _counters(interface):
    """Everything countable about one port, right now."""
    snapshot = collector.collect()
    for port in snapshot['ports']:
        if port['if'] == interface:
            values = dict(port['counters'])
            totals = port.get('totals') or {}
            front = port.get('front')
            values['totals_rx_frames'] = front['frames'] if front else totals.get('rx_frames', 0)
            values['totals_rx_errors'] = totals.get('rx_errors', 0)
            return values, port
    return None, None


def _gave_up(interface, started, message):
    """Record a test that never ran, in the file the page is already watching.

    start_detached() writes "running" into the port's result file before the
    worker is even launched, and nothing else ever rewrites it. A worker that
    gave up without replacing that line would leave the GUI waiting out its
    whole deadline for a test that is not happening, and would leave the port's
    last_test saying "running" in every sweep from then on. So every way out of
    run() that is not a measurement comes through here.

    The timestamps are what let the page tell this answer from the one before
    it: it ignores any result stamped earlier than the moment it asked.
    """
    result = {'status': 'error', 'interface': interface, 'message': message,
              'started': started, 'finished': int(time.time())}
    state.write(result_path(interface), result)
    return result


def run(interface, target=None, count=None, payload=None, thresholds=None):
    """Load the link and measure. Returns the result and also stores it."""
    thresholds = thresholds or collector.load_json('thresholds.json')
    defaults = thresholds['load_test']
    count = int(count or defaults['count'])
    started = int(time.time())

    lock = open(LOCK, 'w')
    try:
        # The worker holds the lock, not whoever asked for the test: a lock
        # held by the starter dies with it, and a second test could then begin
        # while the first is still flooding the link.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return _gave_up(interface, started, 'another test is already running')

    try:
        before, port = _counters(interface)
        if port is None:
            return _gave_up(interface, started, 'no such port: %s' % interface)
        if port['link']['state'] != 'active':
            return _gave_up(interface, started, 'the link is down, there is nothing to test')
        if not port.get('counted', True):
            return _gave_up(interface, started, 'broken frames are not counted on this port, so a test '
                            'would say nothing about its cable')
        if target and not at_hand(interface, port, target):
            return _gave_up(interface, started, '%s is not at the end of this port\'s cable, so nothing was sent to it' % target)
        reading = port.get('front')
        if reading or port.get('awaited'):
            # what came in since the last reading is not this test's, and right after a start there is none yet
            _read_now()
            before, port = _counters(interface)
            if port is None or not port.get('front') or port['front']['at'] < started:
                return _gave_up(interface, started, 'the counters of this port could not be read now')
            reading = port['front']

        if not target:
            found = port.get('serves') or []
            if not found:
                return _gave_up(interface, started,
                                'nothing is visible behind this port to test against - '
                                'set a neighbour address in the settings')
            target = found[0]

        if payload is None:
            payload = defaults['payload'] if port.get('mtu', 1500) >= 9000 else defaults['payload_small']

        ping = subprocess.run(
            ['/sbin/ping', '-q', '-f', '-s', str(payload), '-c', str(count), target],
            capture_output=True, text=True, timeout=defaults['timeout_seconds'])
        loss = 0.0
        match = re.search(r'([\d.]+)% packet loss', ping.stdout)
        if match:
            loss = float(match.group(1))

        # The interface counters are refreshed by the driver's admin task, not per packet
        # - twice a second on ix. Reading them the instant ping returns loses the tail of
        # the flood, which is the part most likely to carry the errors this test exists to
        # find. Wait past one refresh; a second is nothing next to the minute already
        # spent, and it is the difference between a measured rate and one short by an
        # unknown amount.
        time.sleep(COUNTER_SETTLE_SECONDS)
        if reading:
            _read_now()
        after, port = _counters(interface)
        if port is None:
            return _gave_up(interface, started, 'no such port: %s' % interface)
        if reading and (port.get('front') or reading)['at'] <= reading['at']:
            return _gave_up(interface, started, 'the counters of this port could not be read now')
        deltas = {name: after[name] - before.get(name, 0)
                  for name in after if after[name] >= before.get(name, 0)}

        # A flood is more than some hosts can take, and the frames they miss are in the driver's total:
        # only what a cable does to a frame is counted against the cable, as in the verdict.
        frames = deltas.get('totals_rx_frames', 0)
        errors, named = verdicts.wire_errors(port, deltas)
        if ping.returncode and not errors:
            # ping answers 0 once anything came back. The frames that are counted here are the answers,
            # so a flood without any has measured nothing, and no cable is clean by it.
            return _gave_up(interface, started, 'nothing came back from %s, so nothing was measured' % target)

        ppm = int(round(errors * 1000000.0 / frames)) if frames else 0
        verdict = 'clean' if errors == 0 else (
            'failing' if ppm >= thresholds['error_ppm']['fail'] else 'degraded')

        result = {
            'status': 'done',
            'interface': interface,
            'label': port['label'],
            'target': target,
            'started': started,
            'finished': int(time.time()),
            'sent': count,
            'payload': payload,
            'frames': frames,
            'errors': errors,
            'error_ppm': ppm,
            'causes': named,
            'loss_pct': loss,
            'verdict': verdict,
            'note': 'packet loss on its own is not a fault - a busy device may rate-limit pings',
        }
        state.write(result_path(interface), result)
        return result
    except subprocess.TimeoutExpired:
        return _gave_up(interface, started, 'the test did not finish in time')
    except Exception as failure:
        return _gave_up(interface, started, str(failure))
    finally:
        try:
            fcntl.flock(lock, fcntl.LOCK_UN)
            lock.close()
        except OSError:
            pass


def _busy():
    """Whether a test is under way: its worker holds the lock, and the kernel lets go of it with the worker."""
    if not os.path.exists(LOCK):
        return False
    try:
        with open(LOCK, 'w') as probe:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    return False


def start_detached(interface, target=None, count=None):
    """Launch the test and return at once.

    configd waits for whatever it starts, and the GUI cannot sit on an open
    request for two minutes, so the work is handed to a session of its own and
    the browser polls for the file it leaves behind.
    """
    if _busy():
        return {'status': 'busy', 'message': 'another test is already running'}

    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'linkhealth.py')
    command = ['/usr/local/bin/python3', script, 'runtest', interface]
    if target:
        command.append(target)
    if count:
        command.append(str(count))

    state.write(result_path(interface), {'status': 'running', 'interface': interface,
                                         'started': int(time.time())})
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return {'status': 'started', 'interface': interface}


def last_result(interface):
    """What is known of the last test of this port.

    A worker that was killed, or was at work when the appliance went down, leaves its "running" behind.
    Nobody is at such a test any more, so it is given as one that did not finish.
    """
    result = state.read(result_path(interface), {'status': 'none'})
    if (result.get('status') == 'running' and
            not 0 <= time.time() - result.get('started', 0) < STARTING_SECONDS and not _busy()):
        return dict(result, status='error')
    return result
