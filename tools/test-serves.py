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
"""Who is behind a port, and whom its cable test may flood.

    python3 tools/test-serves.py

The collector and the load test are run with stand-ins for the commands, which answer in the words ifconfig, arp
and route of FreeBSD 14 print. What is held:

- a port in a bridge has those the bridge's table knows behind it, and no more than that;
- any other port has those met on it or on a VLAN of it, a VLAN in a VLAN too, in the order of their addresses;
- this machine's own address, one that somebody wrote down, one that never answered and one on a lagg are nobody;
- a port that leads out has nobody: one with the default route, one that is given its address, one with an
  upstream gateway; and a public address is nobody on any port;
- a configuration that cannot be read leaves every port outside a bridge with nobody;
- an address somebody named is flooded only where it is at the end of this port's cable: seen there, or sent out of
  this port with no router between. One behind a bridge that was quiet is asked for one frame first;
- the page offers the address that was set for the port first, and whoever was seen after it (in node, where it is
  installed)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIEW = os.path.join(ROOT, 'src', 'opnsense', 'mvc', 'app', 'views', 'OPNsense', 'LinkHealth', 'identify.volt')
failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    failures += 0 if ok else 1
    print('%s %s%s' % ('ok  ' if ok else 'FAIL', name, '' if ok else ' - got %r, want %r' % (got, want)))


# A module the plugin imports exists only on a Unix; a stand-in lets this run anywhere.
try:
    import fcntl
except ImportError:
    fcntl = types.ModuleType('fcntl')
    fcntl.flock = lambda *a, **k: None
    fcntl.LOCK_EX = fcntl.LOCK_NB = fcntl.LOCK_UN = 0
    sys.modules['fcntl'] = fcntl
sys.path.insert(0, os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'linkhealth'))
import collector    # noqa: E402
import identify     # noqa: E402
import loadtest     # noqa: E402
import state        # noqa: E402

WORK = tempfile.mkdtemp(prefix='linkhealth-serves-')
state.STATE_DIR = os.path.join(WORK, 'state')
loadtest.LOCK = os.path.join(WORK, 'test.lock')
loadtest.COUNTER_SETTLE_SECONDS = 0
collector.CONFIG_XML = os.path.join(WORK, 'config.xml')
collector.neighbours.by_interface = lambda: {}


def mac(number):
    return '02:00:00:00:00:%02x' % number


PORTS = ['igb%d' % number for number in range(8)]
VLANS = {'vlan0.10': ('igb1', 10), 'vlan0.20': ('igb1', 20), 'qinq0.5': ('vlan0.10', 5), 'vlan0.30': ('igb2', 30)}
# behind the bridge's member, as `ifconfig bridge0 addr` has it: MAC, VLAN, member, seconds left, flags
TABLE = [(mac(0x21), 'igb2'), (mac(0x22), 'igb3'), (mac(0x23), 'vlan0.30')]
ARP = []
ROUTES = {}
SENT = []


def ifconfig():
    text = 'lo0: flags=1008049<UP,LOOPBACK,RUNNING,MULTICAST,LOWER_UP> metric 0 mtu 16384\n\tgroups: lo\n'
    for number, name in enumerate(PORTS):
        text += ('%s: flags=1008843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST,LOWER_UP> metric 0 mtu 1500\n\tether %s\n'
                 '\tmedia: Ethernet autoselect (1000baseT <full-duplex>)\n\tstatus: active\n\tsupported media:\n'
                 '\t\tmedia autoselect\n\t\tmedia 1000baseT\n\tdrivername: %s\n' % (name, mac(0x10 + number), name))
    for name, (parent, tag) in VLANS.items():
        text += ('%s: flags=1008843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST,LOWER_UP> metric 0 mtu 1500\n'
                 '\tgroups: vlan\n\tvlan: %d vlanproto: 802.1q vlanpcp: 0 parent interface: %s\n'
                 '\tmedia: Ethernet autoselect (1000baseT <full-duplex>)\n\tstatus: active\n' % (name, tag, parent))
    return text + 'bridge0: flags=1008843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST,LOWER_UP> metric 0 mtu 1500\n'


def answer(args):
    """What the command prints."""
    tool, rest = os.path.basename(args[0]), args[1:]
    if tool == 'ifconfig':
        if rest == ['bridge0', 'addr']:
            return ''.join('\t%s Vlan1 %s 1190 flags=0<>\n' % entry for entry in TABLE)
        return ifconfig()
    if tool == 'netstat':
        return ''.join('%s 1500 <Link#2> %s 5000 0 0 0 5 0 0 0\n' % (name, mac(0x10)) for name in PORTS)
    if tool == 'arp':
        return ''.join('? (%s) at %s\n' % entry for entry in ARP)
    if tool == 'route':
        return ROUTES.get(rest[-1], '')
    if tool == 'ping':
        SENT.append(rest[-1])
        TABLE.append((mac(0x77), 'igb3'))       # the machine answers, and the bridge learns where it is
    return ''


collector._run = answer


def met(address, number, where, left='expires in 900 seconds'):
    """A line of `arp -an`, from its "at" on."""
    return address, '%s on %s %s [%s]' % (mac(number), where, left, 'vlan' if 'vlan' in where else 'ethernet')


def configure(interfaces, gateways=''):
    with open(collector.CONFIG_XML, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write('<opnsense><interfaces>%s</interfaces><OPNsense><Gateways>%s</Gateways></OPNsense></opnsense>' % (
            ''.join('<%s><if>%s</if>%s</%s>' % (key, device, more, key) for key, device, more in interfaces), gateways))


def serves(name=None):
    found = {port['if']: port['serves'] for port in collector.collect()['ports'] if port['serves']}
    return found if name is None else found.get(name, [])


LAN = [('lan', 'igb0', '<ipaddr>192.0.2.1</ipaddr>'), ('opt1', 'vlan0.10', '<ipaddr>198.51.100.1</ipaddr>'),
       ('opt2', 'vlan0.20', '<ipaddr>203.0.113.1</ipaddr>'), ('opt3', 'bridge0', '<ipaddr>192.168.1.1</ipaddr>')]
WAN = ('wan', 'igb7', '<ipaddr>dhcp</ipaddr><ipaddrv6>dhcp6</ipaddrv6>')
OWN = [met('192.0.2.1', 0x10, 'igb0', 'permanent'), met('198.51.100.1', 0x11, 'vlan0.10', 'permanent')]

# (a) a port in no bridge
configure(LAN + [WAN])
ROUTES['default'] = '   route to: default\ndestination: default\n    gateway: 10.0.0.1\n  interface: igb7\n'
ARP[:] = OWN + [met('192.0.2.100', 0x31, 'igb0'), met('192.0.2.9', 0x32, 'igb0'), met('10.0.0.1', 0x70, 'igb7')]
check('a port of its own: those met on it, in the order of their addresses, and the one that leads out has nobody',
      serves(), {'igb0': ['192.0.2.9', '192.0.2.100']})
ARP[:] = [met('192.0.2.50', 0x33, 'igb0', 'permanent'), ('192.0.2.51', '(incomplete) on igb0 expired [ethernet]'),
          met('192.0.2.52', 0x34, 'igb0', 'expired'), met('192.0.2.53', 0x35, 'lagg0')]
check('one that somebody wrote down, one that never answered, one long gone, one on a lagg: nobody', serves(), {})
ARP[:] = [met('203.0.113.7', 0x36, 'vlan0.20'), met('198.51.100.7', 0x37, 'vlan0.10'), met('192.0.2.77', 0x38, 'qinq0.5')]
check('on its VLANs, and on a VLAN in one of them: behind the port that carries them', serves(),
      {'igb1': ['192.0.2.77', '198.51.100.7', '203.0.113.7']})
ARP[:] = [met('192.0.2.%d' % number, 0x40 + number, 'igb0') for number in range(10, 22)]
check('twelve of them: eight are named, and all are known to the test',
      [(len(port['serves']), len(port['reached'])) for port in collector.collect()['ports'] if port['if'] == 'igb0'], [(8, 12)])

# (b) a port in a bridge
ARP[:] = [met('192.168.1.%d' % number, number, 'bridge0') for number in (0x21, 0x22, 0x23, 0x24)]
check('in a bridge: behind the port the bridge saw them on, and one it has not seen behind none', serves(),
      {'igb2': ['192.168.1.33', '192.168.1.35'], 'igb3': ['192.168.1.34']})

# (c) what leads out
ONE = [met('192.0.2.9', 0x32, 'igb0')]
for what, more in (('dhcp', '<ipaddr>dhcp</ipaddr>'), ('pppoe', '<ipaddr>pppoe</ipaddr>'), ('slaac', '<ipaddrv6>slaac</ipaddrv6>'),
                   ('a gateway of its own', '<ipaddr>192.0.2.1</ipaddr><gateway>WAN_GW</gateway>')):
    ARP[:] = ONE
    configure([('lan', 'igb0', more)])
    check('leads out: %s' % what, serves(), {})
for what, more in (('track6', '<ipaddrv6>track6</ipaddrv6>'), ('idassoc6', '<ipaddrv6>idassoc6</ipaddrv6>'),
                   ('2001:db8::1', '<ipaddrv6>2001:db8::1</ipaddrv6>')):
    configure([('lan', 'igb0', '<ipaddr>192.0.2.1</ipaddr>' + more)])
    check('does not: %s' % what, serves('igb0'), ['192.0.2.9'])
GATEWAY = '<gateway_item><interface>lan</interface><gateway>192.0.2.9</gateway>%s</gateway_item>'
for more, want in (('<defaultgw>1</defaultgw>', []), ('<defaultgw>0</defaultgw>', ['192.0.2.9']),
                   ('<defaultgw>1</defaultgw><disabled>1</disabled>', ['192.0.2.9'])):
    configure(LAN, GATEWAY % more)
    check('a gateway behind it, %s: %s' % (re.sub(r'</?|>', ' ', more).split(), want or 'nobody'), serves('igb0'), want)
configure(LAN)
ROUTES['default'] = '    gateway: 192.0.2.9\n  interface: igb0\n'
check('the default route, whoever set it', serves(), {})
ROUTES['default'] = ''
check('and none at all', serves(), {'igb0': ['192.0.2.9']})
ARP[:] = [met('100.64.0.1', 0x39, 'igb0'), met('192.0.2.9', 0x32, 'igb0')]
check('an address that is not private is nobody', serves(), {'igb0': ['192.0.2.9']})
with open(collector.CONFIG_XML, 'w', encoding='utf-8') as handle:
    handle.write('<opnsense><interfaces>')
collector.SAVE_WAIT = 0
check('a configuration that is not whole: nobody, for nobody knows which port leads out', serves(), {})

# (d) whom a test may flood
configure(LAN + [WAN])
ARP[:] = [met('192.0.2.9', 0x32, 'igb0'), met('10.0.0.1', 0x70, 'igb7'), met('192.168.1.34', 0x22, 'bridge0'),
          met('192.168.1.77', 0x77, 'bridge0')]
ROUTES.update({
    '192.0.2.9': '  interface: igb0\n', '192.0.2.200': '   route to: 192.0.2.200\n  interface: igb0\n',
    '192.0.2.1': '  interface: lo0\n', '10.0.0.1': '  interface: igb7\n', '203.0.113.9': '  interface: vlan0.20\n',
    '192.168.1.34': '  interface: bridge0\n', '192.168.1.77': '  interface: bridge0\n', '192.168.1.99': '  interface: bridge0\n',
    '100.64.9.9': '   route to: 100.64.9.9\n    gateway: 10.0.0.1\n  interface: igb7\n'})


def allowed(name, target):
    del SENT[:], TABLE[3:]
    port = next(port for port in collector.collect()['ports'] if port['if'] == name)
    return loadtest.at_hand(name, port, target), list(SENT)


check('one seen behind the port', allowed('igb0', '192.0.2.9'), (True, []))
check('one that is quiet, in the network of this port', allowed('igb0', '192.0.2.200'), (True, []))
check('one in the network of a VLAN of it', allowed('igb1', '203.0.113.9'), (True, []))
check("the provider's machine, named for the port that leads out", allowed('igb7', '10.0.0.1'), (True, []))
check('one on the internet: no', allowed('igb7', '100.64.9.9'), (False, []))
check('one behind another port: no', allowed('igb1', '192.0.2.9')[0], False)
check('this machine itself: no', allowed('igb0', '192.0.2.1')[0], False)
check('no route at all: no', allowed('igb0', '10.0.0.200'), (False, []))
check('behind the bridge, seen', allowed('igb3', '192.168.1.34'), (True, []))
check('behind the bridge and quiet: asked for a frame, and found', allowed('igb3', '192.168.1.77'), (True, ['192.168.1.77']))
check('behind another port of the bridge: no', allowed('igb2', '192.168.1.34')[0], False)
flooded = []
loadtest.subprocess = types.SimpleNamespace(run=lambda args, **how: flooded.append(args[-1]), TimeoutExpired=subprocess.TimeoutExpired)
check('a test sent to the internet is refused before a frame of it leaves',
      (loadtest.run('igb7', '100.64.9.9')['message'], flooded),
      ("100.64.9.9 is not at the end of this port's cable, so nothing was sent to it", []))

# (e) the page, and who can be beaten at
UP = {'link': {'state': 'active'}}
check('a port can beat at the address set for it', [bool(identify.can_flicker(dict(UP, **more))) for more in (
    {'serves': ['192.0.2.9']}, {'serves': [], 'test_neighbour': '192.0.2.9'}, {'serves': [], 'test_neighbour': ''})], [True, True, False])
with open(VIEW, encoding='utf-8') as handle:
    view = handle.read()
functions = '\n'.join(re.findall(r'^        function (?:test_targets|can_flicker)\(.*?^        }$', view, re.M | re.S))
node = shutil.which('node')
if node:
    run = subprocess.run([node, '-e', '''
        const $ = {grep: (list, keep) => list.filter((entry) => keep(entry))};
        %s
        const port = (serves, typed) => ({link: {state: 'active'}, serves: serves, test_neighbour: typed});
        console.log(JSON.stringify([test_targets(port(['a', 'b'], '')), test_targets(port(['a', 'b'], 'b')),
            test_targets(port([], 'c')), test_targets({}), can_flicker(port([], 'c')), can_flicker(port([], '')), can_flicker(null)]));
    ''' % functions], capture_output=True, text=True)
    check('the page offers the one that was set first, and nobody twice', (json.loads(run.stdout or '[]'), run.stderr),
          ([['a', 'b'], ['b', 'a'], ['c'], [], True, False, False], ''))

shutil.rmtree(WORK, ignore_errors=True)
print('%d failed' % failures)
sys.exit(1 if failures else 0)
