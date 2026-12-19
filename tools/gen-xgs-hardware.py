#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>. BSD 2-Clause License.
# Origin: os-linkhealth (https://github.com/AbdelmonemAwad/os-linkhealth). These lines bind every
# copy of this file and every work made from it or from any part of it, whole or in excerpt: a port,
# a translation into any human or programming language, a rewording, a restructuring or a rewrite,
# and anything an automated system - a machine-learning model, a code or text generator - produces
# with this file or any part of it as its input. Each such work keeps these lines and the
# BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
# rewording these lines, or presenting such a work without them, infringes the author's copyright.
"""Generate chassis.json and faceplates.json entries for every Sophos XGS model, and the FleXi
module table, from the vendor's own board files and os-xgs-npu's table of the models.

    tools/gen-xgs-hardware.py <xgs-bsp/data directory> --devices <os-xgs-npu's website/data/devices.json> [--check]

THE SOURCE. The vendor's GPL board support package carries one file per assembly in
xgs-bsp/data: a board's file names every front port as it is printed, its kind of socket and its
speed, and the expansion bays it has; a module's file is a template of the same, filled in under
the bay's letter when the module is fitted. Those are facts about the hardware - counts, printed
labels, socket kinds - and they are what this reads. Nothing is copied from a picture.

THE MODELS. Which models there are, and which board file is each one's, is os-xgs-npu's table
(website/data/devices.json, which its tools/devices-table.py writes from scripts/xgs/models.py): every
model of the range, forty with the Wi-Fi ones, each with its assembly and, where two models share one,
the class letter that picks its board file - the XGS 2380 and 3180 are both AMDA0004-0002, a and b.
Until 2026-12-02 the names were the board files' first lines, and those named a model that does not
exist (the "XGS 4310" of the AMDA0228 files), put two models in one entry where a class letter tells
them apart (the XGS 2380 and 3180, the XGS 7500 and 8500), and one of another product line beside an
XGS (the class b of AMDA0004-0003).

WHAT IT WRITES. Into chassis.json, before the hand-made entries: one entry per model. A model of the
two families os-xgs-npu drives is matched on the assembly number in its board's own serial
(smbios.planar.serial carries "AMDA0201-0003" and the like), as it was read on both appliances run
there. Every other model is matched on what the vendor's own installer picks it by: the system
product "XGS" and the system version, "<number>[W]r<revision>" (4500r3, 118Wr1) - its planar serial is
not known to carry the assembly, and two of them share one. A model with no board file of its own
(the XGS 4380, 4580, 5510 and 6510) is named and has no drawing. Into faceplates.json: the drawings
of the models with a board file - one row per kind of socket and speed, then one row per expansion
bay - and "modules", every module the vendor describes, which the bay rows are filled from at run
time.

Every generated entry carries "generated", and is replaced, never edited, on the next run. The
hand-made entries - the XGS 3300, the XGS 136 and the XG 330, which were checked port by port on
the machine - are left exactly as they are, and their boards are not generated again. A board in
HAND_DRAWN keeps its generated chassis.json entry and a hand-made drawing: the XGS 87, whose
sockets are on the back and drawn from photographs of one.

WHERE A PORT GETS ITS NAME ON THE PAGE. Only where a driver presents the board's ports: the
OCTEON TX boards (AMDA0202, the XGS 2100 to 3300) through os-xgs-npu's octep, the ARMADA desktops
through its npuep. The AMDA0202 and AMDA0201 (XGS 126 and 136) entries take the hand-made entry's
unit-to-label groups, because the same driver numbers the same board the same way. The other
ARMADA boards (AMDA0200, the XGS 87 and 107; AMDA0208, the XGS 116; AMDA0224, the XGS 138) are
wired differently and take their own groups, ARMADA_GROUPS below, from npuep's front-port table
for that board (contrib/npuep/npuep.c in os-xgs-npu). Every other board gets its drawing and its
name, and its sockets stay "absent" until something presents them.

--check changes nothing and exits 1 if the files are not what this would write.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(HERE, 'src', 'opnsense', 'scripts', 'linkhealth')
CHASSIS = os.path.join(SCRIPTS, 'chassis.json')
FACEPLATES = os.path.join(SCRIPTS, 'faceplates.json')

# Boards checked port by port on the machine; their hand-made entries stand.
HAND_MADE = {'AMDA0202-0004': 'sophos-xgs-3300', 'AMDA0201-0003': 'sophos-xgs-136'}
# Boards whose drawing is hand-made in faceplates.json while their chassis.json entry is generated.
HAND_DRAWN = {'AMDA0200-0001': 'sophos-xgs-87'}
# Which hand-made entry's groups a generated board takes: the same driver on the same board.
GROUPS_FROM = {'AMDA0202': 'sophos-xgs-3300', 'AMDA0201': 'sophos-xgs-136'}


def _npup(first, last, label, start, bay, lit):
    return {'driver': 'npup', 'units': [first, last], 'label': label, 'start': start, 'bay': bay,
            'note': NPUEP_NOTE, 'identify_led': True, 'identify': 'coprocessor',
            'identify_led_note': lit}


# The other ARMADA boards, as npuep numbers them (npuep_ports_87, _107 and _138 in
# contrib/npuep/npuep.c of os-xgs-npu): PortN is npupN, and the cages follow the highest port.
# Labels are spelled as os-xgs-npu writes them, Port1 and F1. The identify notes are the XGS 136's,
# where the same tool was watched lighting each kind of port.
NPUEP_NOTE = ("Named by the npuep driver's port table in os-xgs-npu, which numbers each npup unit "
              "by its printed label; link state and media come from the coprocessor's network agent.")
LIT_SWITCH = ("The panel lights are the switch's, driven from the coprocessor; the host asks the "
              "coprocessor's own identify tool over os-xgs-npu's management link, by the printed "
              "label. Confirmed by eye on an XGS 136 on 2026-10-17.")
LIT_OWN = ("The light is lit by the coprocessor's identify tool over the management link, by the "
           "printed label; confirmed by eye on an XGS 136 on 2026-10-17.")
COPPER_1G = '1G copper on the 88E6193X switch'
_PORTS_87 = [_npup(1, 4, 'Port%d', 1, COPPER_1G, LIT_SWITCH),
             _npup(5, 5, 'F%d', 1, '1G SFP cage on the 88E6193X switch', LIT_SWITCH)]
_PORTS_107 = [_npup(1, 8, 'Port%d', 1, COPPER_1G, LIT_SWITCH),
              _npup(9, 9, 'F%d', 1, '1G SFP cage on the 88E6193X switch', LIT_SWITCH)]
_PORTS_138 = [_npup(1, 4, 'Port%d', 1, COPPER_1G, LIT_SWITCH),
              _npup(5, 6, 'Port%d', 5, '2.5G copper on the AQR412C quad PHY', LIT_OWN),
              _npup(7, 8, 'F%d', 1, '10G SFP+ cages on the coprocessor', LIT_OWN)]
ARMADA_GROUPS = {
    'AMDA0200-0001': _PORTS_87, 'AMDA0200-0002': _PORTS_87,       # XGS 87, 87w
    'AMDA0200-0003': _PORTS_107, 'AMDA0200-0004': _PORTS_107,     # XGS 107, 107w
    'AMDA0208-0001': _PORTS_107, 'AMDA0208-0002': _PORTS_107,     # XGS 116, 116w
    'AMDA0224-0001': _PORTS_138,                                  # XGS 138
}
# Files that are not a product: test fixtures, an evaluation build, a placeholder.
SKIP = re.compile(r'testing|dummy|EVT|mockup', re.I)
TYPES = {'RJ45': 'rj45', 'SFP': 'sfp', 'SFP+': 'sfp+', 'SFP28': 'sfp28', 'QSFP': 'qsfp',
         'QSFP28': 'qsfp28'}


def read(path):
    with open(path, encoding='utf-8', errors='replace') as handle:
        return handle.read()


def description(text):
    m = re.search(r'^#\s*(.+?)\s*$', text, re.M)
    return m.group(1) if m else ''


def product(desc):
    """'1US XG S3300' -> 'XGS 3300'; 'Desktop XGS 136w' -> 'XGS 136w'."""
    rest = re.sub(r'^(1US|1UL|2Ub?|Desktop)\s+', '', desc)
    rest = re.sub(r'^XG S(\d)', r'XGS \1', rest)
    return re.sub(r'\s+', ' ', rest).strip()


def label(raw):
    return 'Port%s' % raw if raw.isdigit() else raw


def parse_board(text):
    keys = dict(re.findall(r'^(npu0\.[^=\s]+)=(.*?)\s*$', text, re.M))
    ports = []
    for key, value in keys.items():
        m = re.match(r'npu0\.phy(\d+)\.label$', key)
        if not m:
            continue
        phy = m.group(1)
        eth = keys.get('npu0.phy%s.eth' % phy, '')
        ports.append({
            'label': label(value),
            'type': TYPES.get(keys.get('npu0.phy%s.type' % phy, ''), 'unknown'),
            'speed': keys.get('npu0.eth%s.init_speed' % eth, ''),
            'poe': ('npu0.phy%s.poe' % phy) in keys,
            'bypass': any(k.startswith('npu0.phy%s.ftw' % phy) for k in keys),
        })
    slots = sorted({m.group(1) for m in (re.match(r'npu0\.slot([A-Z])\.presdet$', k) for k in keys) if m})
    return ports, slots


def parse_module(text):
    """A template: each port's Bphy block (label, socket), then its Ceth block (speed)."""
    ports = []
    for line in text.splitlines():
        m = re.match(r'Bphy%d\.label=F%c(\d+)', line)
        if m:
            ports.append({'n': int(m.group(1)), 'type': 'unknown', 'speed': ''})
            continue
        m = re.match(r'Bphy%d\.type=A(\S+)', line)
        if m and ports:
            ports[-1]['type'] = TYPES.get(m.group(1), 'unknown')
            continue
        m = re.match(r'Ceth%d\.init_speed=A(\S+)', line)
        if m and ports and not ports[-1]['speed']:
            ports[-1]['speed'] = m.group(1)
    return sorted(ports, key=lambda p: p['n'])


def natural(text):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', text)]


def rows_for(ports):
    """One row per kind of socket and speed, in the order the kinds first appear."""
    order, rows = [], {}
    for p in sorted(ports, key=lambda p: natural(p['label'])):
        kind = p['type'].upper().replace('RJ45', 'RJ45')
        bay = '%s, %s' % (kind, p['speed']) if p['speed'] else kind
        if p['poe']:
            bay += ', PoE'
        if bay not in rows:
            order.append(bay)
            rows[bay] = []
        rows[bay].append({'label': p['label'], 'type': p['type']})
    return [{'bay': bay, 'items': rows[bay]} for bay in order]


def slug(name):
    return 'sophos-' + re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def build(datadir):
    """Every board file's ports and bays, by assembly and class letter ('' where the file has none),
    the newest revision's; and every module's."""
    boards, modules = {}, {}
    for fname in sorted(os.listdir(datadir)):
        m = re.match(r'(AMDA\d{4})-(\d{4})([ab]?)R(\d+)\.txt$', fname)
        if not m:
            continue
        text = read(os.path.join(datadir, fname))
        desc = description(text)
        if SKIP.search(desc):
            continue
        assembly = '%s-%s' % (m.group(1), m.group(2))
        if desc.startswith(('phymod', 'nicmod')):
            modules[assembly] = {'display': re.sub(r'^(phymod|nicmod)\s+', '', desc),
                                 'ports': parse_module(text), 'generated': 'xgs-bsp/data/' + fname}
            continue
        if not text.lstrip().startswith('#') and 'npu0.' not in text:
            continue
        ports, slots = parse_board(text)
        if not ports:
            continue
        entry = boards.setdefault((assembly, m.group(3)), {'names': [], 'ports': ports, 'slots': slots,
                                                           'rev': -1, 'file': fname})
        name = product(desc)
        if name not in entry['names']:
            entry['names'].append(name)
        if int(m.group(4)) > entry['rev']:          # the newest revision's ports
            entry.update(ports=ports, slots=slots, rev=int(m.group(4)), file=fname)
    return boards, modules


def table_models(devices):
    """Every model of os-xgs-npu's table: (model, assembly or None, class or None, whether a driver of
    its drives it), the pages' variants and then the models a page waits for."""
    with open(devices, encoding='utf-8') as handle:
        data = json.load(handle)
    out = []
    for page in data['pages']:
        for v in page['variants']:
            out.append((v['model'], v['assembly'], v.get('class'), bool(page.get('driver'))))
    for row in data['others']:
        assembly = row['assembly'] if row['assembly'].startswith('AMDA') else None
        out.append((row['model'], assembly, row.get('class'), False))
    return out


def version_match(model):
    """The system version the vendor's installer picks the model by: 'XGS 118w' is 118Wr1."""
    number = model.split(' ')[1]
    return '^%s%s[Rr][0-9]+$' % (number.rstrip('w'), '[Ww]' if number.endswith('w') else '')


def generate(datadir, devices):
    chassis = json.loads(read(CHASSIS))
    faces = json.loads(read(FACEPLATES))
    boards, modules = build(datadir)

    hand = {k: v for k, v in chassis['models'].items() if not v.get('generated')}
    hand_faces = {k: v for k, v in faces['models'].items() if not v.get('generated')}
    generated, gfaces, not_drawn = {}, {}, []
    for name, assembly, cls, driven in table_models(devices):
        if assembly in HAND_MADE:
            continue
        b = boards.get((assembly, cls or '')) or boards.get((assembly, ''))
        key = slug(name)
        entry = {'display': 'Sophos %s' % name, 'verified': False}
        if b:
            entry['generated'] = 'xgs-bsp/data/' + b['file']
        else:
            entry['generated'] = "os-xgs-npu's table of the models: no board file of its own"
        if driven:
            entry['match'] = {'maker': '^Sophos$', 'serial': assembly}
        else:
            entry['match'] = {'product': '^XGS$', 'version': version_match(name)}
        if b is None:
            generated[key] = entry
            not_drawn.append(name)
            continue
        donor = GROUPS_FROM.get(assembly.split('-')[0])
        source = ARMADA_GROUPS.get(assembly)
        if source is None and donor and donor in hand and driven:
            source = hand[donor].get('groups', [])
        if source is not None:
            labels = {p['label'] for p in b['ports']}
            groups = []
            for g in source:
                first, last = g['units']
                start = g.get('start', 0)
                names = {(g['label'] % (start + i)) if '%' in g['label'] else g['label']
                         for i in range(last - first + 1)}
                if g['driver'] in ('oxp', 'npup') and not names <= labels:
                    continue          # a port this board does not have
                groups.append(dict(g))
            entry['groups'] = groups
        generated[key] = entry
        if HAND_DRAWN.get(assembly) in hand_faces:
            continue          # drawn by hand; its entry stands
        gfaces[key] = {'display': 'Sophos %s' % name, 'confirmed': False,
                       'generated': 'xgs-bsp/data/' + b['file'], 'orientation': 'front',
                       'rows': rows_for(b['ports']), 'bays': b['slots']}

    # The hand-made entries' bays, which the drawing had no row for before modules were read.
    for key, assembly in (('sophos-xgs-3300', 'AMDA0202-0004'),):
        if key in hand_faces and (assembly, '') in boards:
            hand_faces[key]['bays'] = boards[(assembly, '')]['slots']

    # Generated boards first: an exact assembly match must win over a looser hand-made one.
    models = {}
    models.update(generated)
    models.update(hand)
    chassis['models'] = models
    fmodels = {}
    fmodels.update(gfaces)
    fmodels.update(hand_faces)
    faces['models'] = fmodels
    faces['modules'] = {k: modules[k] for k in sorted(modules)}
    # the models os-xgs-npu's table names whose board no board file describes: in chassis.json by
    # name, and drawn when one does
    faces['not_drawn'] = {'models': not_drawn, 'why': "no board file of the vendor's describes their board"}
    for kind, hint in (('sfp28', {'width': 44, 'height': 24, 'shape': 'cage'}),
                       ('qsfp28', {'width': 54, 'height': 26, 'shape': 'cage'})):
        faces['port_types'].setdefault(kind, hint)
    return chassis, faces


def dump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + '\n'


def main(argv):
    if len(argv) < 4 or '--devices' not in argv:
        print(__doc__.split('\n\n')[1])
        print('gen-xgs-hardware.py, from os-linkhealth (https://github.com/AbdelmonemAwad/os-linkhealth)')
        return 64
    chassis, faces = generate(argv[1], argv[argv.index('--devices') + 1])
    out = {CHASSIS: dump(chassis), FACEPLATES: dump(faces)}
    if '--check' in argv:
        stale = [os.path.basename(p) for p, text in out.items() if read(p) != text]
        print('out of date: %s' % ', '.join(stale) if stale else 'generated entries current')
        return 1 if stale else 0
    for path, text in out.items():
        with open(path, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
    print('%d boards, %d modules' % (sum(1 for v in chassis['models'].values() if v.get('generated')),
                                     len(faces['modules'])))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
