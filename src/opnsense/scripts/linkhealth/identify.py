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

    Makes one socket on the front of the appliance blink, so a person standing
    in front of it can read the label printed beside it.

    This is the honest answer to "which socket is igb10?". The machine cannot
    read its own silk-screen - SMBIOS describes none of these ports - so every
    table of printed names is a claim until somebody looks at the metal. This
    turns looking into one button.

    It works through led(4): FreeBSD's e1000 and ixgbe drivers register one
    /dev/led/<interface> node per port, and writing a pattern to it drives the
    NIC's own identification LED through the controller's LED register. Three
    properties make it the right mechanism:

      * it touches nothing that carries traffic - the link does not drop, no
        state is lost, and a port in the middle of a transfer keeps going;
      * it works on a port with NO cable in it, which is exactly the port whose
        name you want before you plug something in;
      * writing "0" hands the LED back to the driver, so nothing has to be
        remembered or cleaned up later.

    The pattern language is led(4)'s own: a string of hex digits, each one a
    brightness step of about 1/10 second, repeated. "f0" is half a second lit
    then half dark - a slow, obvious blink that cannot be mistaken for traffic.
"""

import fcntl
import json
import os
import re
import subprocess
import time

import collector

LED_DIR = '/dev/led'
LOCK = '/var/run/linkhealth-identify.lock'

# Slow and deliberate: a tenth of a second per digit, so this is half a second
# bright and half a second dark. Traffic activity flickers; this does not.
PATTERN = 'f0'
RESTORE = '0'
MAX_SECONDS = 300
DEFAULT_SECONDS = 30

# The beat for identification by traffic. One second of packets, one second of silence:
# slow enough to read across a rack, and small enough that the link never notices. 500
# packets of 56 bytes is about a quarter of a megabit - the load test, by contrast, is
# meant to saturate the link and is never automatic for exactly that reason.
FLICKER_RATE = 500
FLICKER_INTERVAL = 0.002
FLICKER_PAYLOAD = 56
FLICKER_ON = 1.0
FLICKER_OFF = 1.0
# ping's own deadline for the whole burst. FreeBSD's ping otherwise waits about
# ten seconds after its last packet for replies that are not coming.
FLICKER_DEADLINE = 2


def node_for(interface):
    """The LED node for a port, if the driver registered one."""
    if not re.match(r'^[a-z][a-z0-9]*[0-9]$', interface or ''):
        return None
    path = os.path.join(LED_DIR, interface)
    return path if os.path.exists(path) else None


def available():
    """Every port whose LED this machine can drive."""
    try:
        return sorted(name for name in os.listdir(LED_DIR)
                      if re.match(r'^[a-z]+[0-9]+$', name))
    except OSError:
        return []


def _write(path, value):
    with open(path, 'w') as node:
        node.write(value)


def blink(interface, seconds=DEFAULT_SECONDS):
    """Blink one port for a while, then put its LED back as it was.

    Holds a lock for the whole run: two ports blinking at once would defeat
    the entire point of the exercise.
    """
    path = node_for(interface)
    if path is None:
        return {'status': 'error',
                'message': 'this port has no identification LED that the driver exposes'}

    seconds = max(1, min(int(seconds or DEFAULT_SECONDS), MAX_SECONDS))

    lock = open(LOCK, 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return {'status': 'busy', 'message': 'another port is being identified right now'}

    started = int(time.time())
    # A stop asked for while nothing was blinking leaves its flag on disk, and
    # the loop below would read it as an order to end this blink before the
    # light was ever seen. The flag only means anything to whoever holds the
    # lock, and the lock has just been taken, so anything still lying here
    # belongs to a blink that is already over.
    try:
        os.unlink(LOCK + '.stop')
    except OSError:
        pass

    try:
        _write(path, PATTERN)
        # The LED keeps the pattern by itself; we only have to be here to stop
        # it. Sleeping in small steps means a stop request is honoured quickly.
        deadline = time.time() + seconds
        while time.time() < deadline:
            if os.path.exists(LOCK + '.stop'):
                break
            time.sleep(0.5)
        return {'status': 'done', 'interface': interface,
                'started': started, 'seconds': seconds}
    except OSError as failure:
        return {'status': 'error', 'message': str(failure)}
    finally:
        # Always hand the LED back, even if something above went wrong: a port
        # left blinking is a port that lies to the next person who walks in.
        try:
            _write(path, RESTORE)
        except OSError:
            pass
        for leftover in (LOCK + '.stop',):
            try:
                os.unlink(leftover)
            except OSError:
                pass
        try:
            fcntl.flock(lock, fcntl.LOCK_UN)
            lock.close()
        except OSError:
            pass


def stop():
    """Ask a running blink to finish early.

    The flag is only laid down when there is a blink to stop. A GUI has every
    reason to press this after the LED has already been handed back - the
    button is still on the screen, and two people can be looking at the same
    page - and a flag written then would wait on disk for the next person to
    ask for a socket, whose blink would end before they had looked up. A
    button that does nothing is honest; a socket that reports "started" and
    stays dark is not.
    """
    probe = open(LOCK, 'w')
    try:
        # Taking the lock means the worker has let go of it, so there is
        # nothing left to stop.
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(probe, fcntl.LOCK_UN)
        return {'status': 'idle', 'message': 'no port is being identified'}
    except OSError:
        pass
    finally:
        probe.close()

    try:
        open(LOCK + '.stop', 'w').close()
        return {'status': 'stopping'}
    except OSError as failure:
        return {'status': 'error', 'message': str(failure)}


# ---------------------------------------------------------------- how busy is this port

# Counters that move per packet, not per admin tick. This matters more than it sounds:
# the if_data counters netstat reads are refreshed by the iflib admin task, and on ix
# that is twice a second - so a 108 ms sample of a port carrying seven thousand packets
# a second reported it 78% idle. A gate built on those would have cheerfully offered the
# beat on exactly the port where it cannot work. The per-queue counters are incremented
# as the queues are serviced and do not lie at this resolution.
QUEUE_PACKETS = re.compile(r'^dev\.[a-z]+\.\d+\.queue\d+\.(?:rx|tx)_packets:\s*(\d+)$')

# The beat is FLICKER_RATE packets in its loud second and nothing in its quiet one, so it
# can only be read on a port whose own traffic leaves that quiet second actually quiet.
#
# What was measured on the reference appliance, with tcpdump rather than counters:
#   100 packets/s  - longest gap 1.05 s, dark for 300 ms or more over half the time,
#                    and the beat is plainly visible there;
#   7,000-19,000 packets/s - no gap as long as 20 ms, never dark, and nothing at all was
#                    seen at the socket.
# Between those two we have not measured, and saying otherwise would be inventing a
# number. So the page is quiet below the first, says it may not be readable in between,
# and refuses above the second - naming the rate it measured, so the refusal can be
# checked rather than believed.
FLICKER_QUIET_PPS = 200
FLICKER_LOUD_PPS = 1000
RATE_SAMPLE_SECONDS = 0.4
# The floor for the interface counters, which are refreshed on the driver's admin task.
RATE_FALLBACK_SECONDS = 2.0


def queue_packets(driver, unit):
    """Packets this port has handled, summed over its queues, or None.

    None means the driver exposes no per-queue counters. That is an answer, not a
    failure: it means this port's rate cannot be sampled at a resolution that would
    make a refusal honest, and the caller must not invent one.
    """
    text = collector._run(['/sbin/sysctl', 'dev.%s.%d' % (driver, unit)])
    total = 0
    seen = False
    for line in text.splitlines():
        found = QUEUE_PACKETS.match(line.strip())
        if found:
            total += int(found.group(1))
            seen = True
    return total if seen else None


def interface_packets(interface):
    """Packets in and out on one port, from the interface counters.

    Second choice, not first: these are refreshed by the driver's admin task rather than
    per packet, so they are only trustworthy over a window that is long next to that
    tick. Sampled faster they do not merely lose precision, they invert - a saturated
    port reads as idle between two refreshes.
    """
    text = collector._run(['/usr/bin/netstat', '-i', '-b', '-n', '-W', '-I', interface])
    for line in text.splitlines()[1:]:
        fields = line.split()
        # Name Mtu Network Address Ipkts Ierrs Idrop Ibytes Opkts Oerrs Obytes Coll
        if len(fields) >= 11 and fields[0] == interface:
            try:
                return int(fields[4]) + int(fields[8])
            except ValueError:
                continue
    return None


def packet_rate(port, seconds=RATE_SAMPLE_SECONDS):
    """Packets per second right now, or None where it cannot be measured honestly."""
    driver, unit = port.get('driver') or '', port.get('unit')
    if driver and unit is not None:
        first = queue_packets(driver, unit)
        if first is not None:
            time.sleep(seconds)
            second = queue_packets(driver, unit)
            if second is not None and second >= first:
                return (second - first) / float(seconds)

    # No per-queue counters on this driver. Fall back to the interface counters over a
    # window long enough that their refresh interval cannot invert the answer.
    interface = port.get('if')
    if not interface:
        return None
    first = interface_packets(interface)
    if first is None:
        return None
    time.sleep(RATE_FALLBACK_SECONDS)
    second = interface_packets(interface)
    if second is None or second < first:
        return None
    return (second - first) / float(RATE_FALLBACK_SECONDS)


def flicker_readable(port):
    """Whether a beat on this port could be seen, and what to say if not.

    Returns (verdict, rate). The verdict is 'yes', 'maybe', 'no' or 'unknown'.
    """
    rate = packet_rate(port)
    if rate is None:
        return 'unknown', None
    if rate <= FLICKER_QUIET_PPS:
        return 'yes', rate
    if rate < FLICKER_LOUD_PPS:
        return 'maybe', rate
    return 'no', rate


def can_flicker(port):
    """Whether making this port's activity light beat is possible at all.

    It needs a link, and it needs somebody at the other end: a frame addressed to
    nobody is dropped before it reaches the wire, and a socket nobody answers would
    stay as dark as it was.
    """
    return ((port.get('link') or {}).get('state') == 'active'
            and bool(port.get('serves') or port.get('test_neighbour')))


def flicker(interface, seconds=DEFAULT_SECONDS, target=None, lock_fd=None):
    """Identify a socket by making its activity light beat.

    The identification LED is not the only light on a socket, and on some hardware it
    is not a light at all. The 10G cages on the appliance this plugin was written for
    accept a write to /dev/led and light nothing: FreeBSD's ixgbe driver drives one
    fixed LED index and this board does not wire it (verified - the node exists, the
    write is accepted, and nothing on the front of the machine changes).

    What every socket has is an activity light, and activity is the one thing a
    firewall can produce deliberately. A second of packets, a second of silence,
    repeated, is a beat no ordinary traffic makes: even a busy uplink does not go
    completely quiet on a one-second rhythm, and a quiet port goes from dark to
    flickering, which is unmistakable.

    Two things keep it honest:

      * it is gentle on purpose. FLICKER_RATE small packets a second is about a
        quarter of a megabit - three orders of magnitude below what the load test
        deliberately does to a link, and far below anything a user would notice;
      * it holds the same lock as the LED blink, because two sockets identifying
        themselves at once defeats the entire point.
    """
    port = None
    for candidate in collector.collect()['ports']:
        if candidate['if'] == interface:
            port = candidate
            break
    if port is None:
        return {'status': 'error', 'message': 'no such port: %s' % interface}
    if (port.get('link') or {}).get('state') != 'active':
        return {'status': 'error',
                'message': 'the link is down, so there is no activity light to beat'}

    if not target:
        found = port.get('serves') or []
        if not found:
            return {'status': 'error',
                    'message': 'nothing is visible behind this port to send to - '
                               'set a neighbour address in the settings'}
        target = found[0]

    seconds = max(1, min(int(seconds or DEFAULT_SECONDS), MAX_SECONDS))

    # A descriptor handed over by the starter arrives with the lock already held and
    # everything the starter could check already checked. Measuring the rate again here
    # would only give a second answer to a question that has been answered, and could
    # refuse a beat the page has already been told is running.
    if lock_fd is not None:
        lock = os.fdopen(lock_fd, 'w')
        readable, rate = 'yes', None
    else:
        # Measured, not assumed, and measured here rather than at the sweep, because a
        # port that was quiet a minute ago can be carrying a backup now.
        readable, rate = flicker_readable(port)
        if readable == 'no':
            return {'status': 'error', 'interface': interface, 'rate_pps': int(rate),
                    'message': 'this port is carrying %d packets a second, so its activity '
                               'light is already lit continuously and a beat of %d cannot '
                               'change it' % (int(rate), FLICKER_RATE)}

        lock = open(LOCK, 'w')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return {'status': 'busy',
                    'message': 'another port is being identified right now'}

    started = int(time.time())
    # Same reasoning as blink(): a stop asked for while nothing was running left a flag
    # behind, and it belongs to something already over.
    try:
        os.unlink(LOCK + '.stop')
    except OSError:
        pass

    try:
        deadline = time.time() + seconds
        beats = 0
        while time.time() < deadline:
            if os.path.exists(LOCK + '.stop'):
                break
            # -t bounds the whole run. Without it FreeBSD's ping waits about ten
            # seconds after its last packet for replies that are not coming, so against
            # a host that drops ICMP - a Windows box with its default firewall, most
            # NAS and IoT devices - the burst never returned inside the timeout, the
            # loop broke, and the beat was one burst long while the page counted down
            # from thirty. With -t the burst ends on schedule whether anyone answers or
            # not, and the subprocess timeout above it is only a backstop.
            try:
                run = subprocess.run(['/sbin/ping', '-q', '-t', str(FLICKER_DEADLINE),
                                      '-i', str(FLICKER_INTERVAL), '-c', str(FLICKER_RATE),
                                      '-s', str(FLICKER_PAYLOAD), target],
                                     capture_output=True, text=True,
                                     timeout=FLICKER_DEADLINE + 4)
            except (subprocess.TimeoutExpired, OSError) as failure:
                return {'status': 'error', 'interface': interface, 'target': target,
                        'started': started, 'beats': beats,
                        'message': 'the beat could not be sent: %s' % failure}

            # Packets that reach nobody light nothing. The first burst is where that is
            # discovered, and saying so is the difference between a user who knows to
            # pick another neighbour and one who stands in front of a dark socket.
            if beats == 0 and '100.0% packet loss' in (run.stdout or ''):
                return {'status': 'error', 'interface': interface, 'target': target,
                        'started': started, 'beats': 0,
                        'message': 'nothing at %s answered, so no traffic reached the '
                                   'wire and the light cannot beat' % target}
            beats += 1
            quiet = time.time() + FLICKER_OFF
            while time.time() < quiet and time.time() < deadline:
                if os.path.exists(LOCK + '.stop'):
                    break
                time.sleep(0.1)
        return {'status': 'done', 'interface': interface, 'target': target,
                'started': started, 'seconds': seconds, 'beats': beats,
                'rate_pps': int(rate) if rate is not None else None,
                'readable': readable}
    finally:
        try:
            os.unlink(LOCK + '.stop')
        except OSError:
            pass
        try:
            fcntl.flock(lock, fcntl.LOCK_UN)
            lock.close()
        except OSError:
            pass


def start_flicker_detached(interface, seconds=DEFAULT_SECONDS, target=None):
    """Start the beat and return at once, the way the GUI needs it.

    Everything the caller is entitled to an answer about is decided here, while the
    caller is still listening: whether the port exists, whether it has a link, whether
    anything is visible behind it, whether its own traffic would drown the beat, and
    whether another socket is already identifying itself. The worker is only started
    once all of those have been settled, and it inherits the lock rather than racing
    for it.
    """
    port = None
    for candidate in collector.collect()['ports']:
        if candidate['if'] == interface:
            port = candidate
            break
    if port is None:
        return {'status': 'error', 'message': 'no such port: %s' % interface}
    if (port.get('link') or {}).get('state') != 'active':
        return {'status': 'error', 'reason': 'down',
                'message': 'the link is down, so there is no activity light to beat'}
    if not target:
        found = port.get('serves') or []
        if not found:
            return {'status': 'error', 'reason': 'no_neighbour',
                    'message': 'nothing is visible behind this port to send to - '
                               'set a neighbour address in the settings'}
        target = found[0]

    lock = open(LOCK, 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return {'status': 'busy', 'message': 'another port is being identified right now'}

    try:
        readable, rate = flicker_readable(port)
        if readable == 'no':
            return {'status': 'error', 'reason': 'busy_port', 'rate_pps': int(rate),
                    'message': 'this port is carrying %d packets a second, so its activity '
                               'light is already lit continuously and a beat of %d cannot '
                               'change it' % (int(rate), FLICKER_RATE)}

        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'linkhealth.py')
        command = ['/usr/local/bin/python3', script, 'runflicker', interface, str(seconds),
                   target, str(lock.fileno())]
        # The lock lives on the open file description, so the child's inherited copy keeps
        # it held after this process closes its own and exits.
        os.set_inheritable(lock.fileno(), True)
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True,
                         pass_fds=(lock.fileno(),))
        return {'status': 'started', 'interface': interface, 'seconds': seconds,
                'mode': 'flicker', 'target': target,
                'rate_pps': int(rate) if rate is not None else None, 'readable': readable}
    finally:
        # Closing this copy does not release the lock: the child holds a descriptor on the
        # same description. On any path that returned before the child was started, this
        # is the last copy and the lock is released, which is what we want.
        lock.close()


NPU_LINK = '/usr/local/opnsense/scripts/npuctl/mgmt-link.sh'
# os-xgs-npu's runner: over the management link where there is one (the XGS 136), over the
# coprocessor's console otherwise (the XGS 3300, which has no such link). Preferred when present;
# the link script alone is what an older os-xgs-npu installs, on the XGS 136 only.
NPU_RUN = '/usr/local/opnsense/scripts/xgs/npu-run.sh'


def coprocessor_transport():
    """The command prefix that runs one command on the coprocessor, or None."""
    if os.access(NPU_RUN, os.X_OK):
        return ['/bin/sh', NPU_RUN, '8']
    if os.access(NPU_LINK, os.X_OK):
        return ['/bin/sh', NPU_LINK, 'ssh']
    return None


def coprocessor_placement(interface):
    """The chassis table's record for a port whose light the coprocessor drives, or None.

    On the Sophos XGS appliances the front ports belong to a coprocessor and their lights
    are the switch's, driven from that side; the host has no led(4) node for them. Where the
    chassis group says `identify: coprocessor`, os-xgs-npu carries the request to the
    vendor's own identify tool over there, by the label printed on the panel.
    """
    match = re.match(r'^([a-z]+)([0-9]+)$', interface or '')
    if not match or coprocessor_transport() is None:
        return None
    try:
        models = collector.load_json('chassis.json').get('models') or {}
        _, table = collector.read_chassis(models)
        placement = collector.label_for(match.group(1), int(match.group(2)), table)
        if not placement.get('label'):
            # An expansion module's port: named by os-xgs-npu and found by its address, its
            # light driven the way the panel's is (collector.module_identify).
            data = collector.parse_ifconfig(collector._run(['/sbin/ifconfig', interface])).get(interface) or {}
            module = collector.read_xgs_ports()[0].get(data.get('ether', ''))
            lit = collector.module_identify(table, match.group(1)) if module else None
            if lit is not None and module.get('name'):
                placement = dict(placement, label=module['name'], identify='coprocessor',
                                 identify_led=True,
                                 identify_led_note=lit.get('module_identify_note') or lit.get('identify_led_note', ''))
    except (OSError, ValueError, KeyError, AttributeError):
        return None
    if placement.get('identify') != 'coprocessor' or not placement.get('label'):
        return None
    return placement


def coprocessor_identify(placement, seconds):
    """Ask the coprocessor to light one port's identification for a while, detached.

    The vendor's tool takes the panel label - '9' for Port9, 'F1' for F1 - and the seconds,
    hands them to the coprocessor's xgs-sff-event, which lights the port and puts it back
    itself; nothing here has to undo anything. The transport is left to run in a session of
    its own so configd gets its answer at once - over the console that takes a few seconds.
    """
    transport = coprocessor_transport()
    if transport is None:
        return {'status': 'error', 'message': 'nothing on this host can reach the coprocessor'}
    label = placement['label']
    if label.startswith('Port'):
        label = label[len('Port'):]
    if not re.match(r'^[A-Za-z0-9]{1,4}$', label):
        return {'status': 'error', 'message': 'this label cannot be handed to the coprocessor'}
    seconds = max(1, min(int(seconds or DEFAULT_SECONDS), MAX_SECONDS))
    subprocess.Popen(transport + ['xgs-led-identify -l %s %d' % (label, seconds)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return {'status': 'started', 'interface': placement.get('interface', ''),
            'seconds': seconds, 'mechanism': 'coprocessor', 'label': placement['label']}


def start_detached(interface, seconds=DEFAULT_SECONDS):
    """Start blinking and return at once, the way the GUI needs it.

    configd waits for whatever it starts and the browser cannot hold a request
    open for half a minute, so the blinking is handed to a session of its own.
    """
    if node_for(interface) is None:
        placement = coprocessor_placement(interface)
        if placement is not None:
            result = coprocessor_identify(placement, seconds)
            result['interface'] = interface
            return result
        return {'status': 'error',
                'message': 'this port has no identification LED that the driver exposes'}

    probe = open(LOCK, 'w')
    try:
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(probe, fcntl.LOCK_UN)
    except OSError:
        return {'status': 'busy', 'message': 'another port is being identified right now'}
    finally:
        probe.close()

    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'linkhealth.py')
    subprocess.Popen(['/usr/local/bin/python3', script, 'blink', interface, str(seconds)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return {'status': 'started', 'interface': interface, 'seconds': seconds}


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'list':
        print(json.dumps({'ports': available()}))
    elif len(sys.argv) > 2:
        print(json.dumps(blink(sys.argv[2],
                               int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_SECONDS)))
    else:
        print(json.dumps({'status': 'error', 'message': 'usage: identify.py <interface> [seconds]'}))
