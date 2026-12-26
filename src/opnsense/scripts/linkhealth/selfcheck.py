#!/usr/local/bin/python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-linkhealth (https://github.com/AbdelmonemAwad/os-linkhealth). These lines bind every
# copy of this file and every work made from it or from any part of it, whole or in excerpt: a port, a
# translation into any human or programming language, a rewording, a restructuring or a rewrite, and
# anything an automated system - a machine-learning model, a code or text generator - produces with
# this file or any part of it as its input. Each such work keeps these lines and the BSD-2-Clause
# licence text, as the licence's first condition requires. Removing, shortening or rewording these
# lines, or presenting such a work without them, infringes the author's copyright.
"""Link Health's self-check: what is its own. The common part - when it runs, the contract read on this
firewall, the safe mode, the record - is selfcheck_core.py, written here by os-xgs-npu's
tools/selfcheck/generate.py from selfcheck.json (os-xgs-npu's docs/selfcheck.md).

    selfcheck.py [--after boot|update|install|recheck] [--wait] [--status]

THE PART. "mail": the alert, recovery and test mail, sent through the SMTP server the firewall's Monit alerts
use. alerts.mail_settings() reads Monit's settings out of config.xml by their names, under OPNsense/monit/general:
the mail server, the port, the login and "ssl", which with the port decides the encryption - "ssl" read as off on
port 25 sends the mail, and the login with it, in clear. A Monit model that renamed or moved one of them would
send the mail another way than the owner set, with no error anywhere. Off, no mail is sent (linkhealth.py's
notify() and testmail read safemode.off('mail')); the sweeps, the verdicts, the page and the node_exporter file go
on. Back on, a port still in fault is mailed, and the recovery of one whose fault was mailed before; one that
failed and recovered in between is not.

ITS CHECKS, beside the common ones (opnsense, own-files, services, model):
  mail-settings  OPNsense's Monit model (MONIT_MODEL) mounted at OPNsense/monit, its general section holding
                 mailserver, port, username, password and ssl, and ssl a BooleanField - '1' or '0', as the
                 alerts compare it
  actions        configd finding the plugin's own actions the page runs: a warning
  cron           each line of the plugin's cron.d file naming a program that is there and runnable - the sweep
                 the verdicts and the mail come from: a warning

Never fails its caller: prints one JSON object and exits 0 (selfcheck_core.main()).
"""
import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import selfcheck_core as core                                            # noqa: E402

MONIT_MODEL = '/usr/local/opnsense/mvc/app/models/OPNsense/Monit/Monit.xml'
MOUNT = '//OPNsense/monit'                      # alerts.mail_settings() reads ./OPNsense/monit/general
FIELDS = ('mailserver', 'port', 'username', 'password', 'ssl')
CRON = '/usr/local/etc/cron.d/linkhealth'
# what the page's API (Api/ServiceController.php) runs through configd
ACTIONS = ('linkhealth status', 'linkhealth detail', 'linkhealth collect', 'linkhealth test', 'linkhealth testresult',
           'linkhealth testmail', 'linkhealth identify', 'linkhealth stopidentify', 'linkhealth faceplate',
           'linkhealth flicker')


@core.check('mail-settings', 'mail')
def mail_settings():
    try:
        root = ET.parse(MONIT_MODEL).getroot()
    except FileNotFoundError:
        return 'no Monit model: %s' % MONIT_MODEL
    except (OSError, ET.ParseError) as e:
        core.answer(e)
        return 'Monit\'s model not read: %s' % e
    mount = (root.findtext('mount') or '').strip()
    if mount != MOUNT:
        return 'Monit\'s settings are kept at %s, not %s, where the alerts read them' % (mount or 'no mount', MOUNT)
    general = root.find('items/general')
    if general is None:
        return 'Monit\'s model has no general section'
    missing = [name for name in FIELDS if general.find(name) is None]
    if missing:
        return 'Monit\'s general section no longer has %s' % ', '.join(missing)
    kind = general.find('ssl').get('type') or ''
    if kind != 'BooleanField':
        return 'Monit\'s ssl is a %s, not a yes or no the alerts read as \'1\'' % (kind or 'field of no type')
    return ''


@core.check('actions', None)
def actions():
    tree = core.actions()
    missing = [command for command in ACTIONS if not core.action(tree, command)]
    return 'configd does not find: %s' % core.named(missing) if missing else ''


def cron_programs(path):
    """[(program, runnable)] of a cron.d file, None where it cannot be read: each entry's program, past
    /usr/bin/env and its assignments; a script handed to a shell or an interpreter is that script, which needs
    to be there and readable, not runnable."""
    out = []
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            lines = handle.read().splitlines()
    except OSError as e:
        core.answer(e)
        return None
    for line in lines:
        words = line.split()
        if not words or words[0].startswith('#') or '=' in words[0] or len(words) < 7:
            continue
        command = words[6:]
        while command and (command[0] == '/usr/bin/env' or ('=' in command[0] and not command[0].startswith('/'))):
            command = command[1:]
        if len(command) > 1 and os.path.basename(command[0]) in ('sh', 'python3', 'php'):
            out.append((command[1], False))
        elif command:
            out.append((command[0], True))
    return out


@core.check('cron', None)
def cron():
    found = cron_programs(CRON)
    if found is None:
        return 'not there: %s' % CRON
    bad = [program for program, runnable in found if not os.access(program, os.X_OK if runnable else os.R_OK)]
    return 'its programs not there or not runnable: %s' % core.named(bad) if bad else ''


def in_use():
    import collector                                                     # noqa: E402
    import linkhealth                                                    # noqa: E402
    options, _root = linkhealth.settings(collector.load_json('thresholds.json'), core.config(linkhealth.CONFIG))
    return {'mail': bool(options.get('enabled') and options.get('recipients'))}


if __name__ == '__main__':
    sys.exit(core.main(sys.argv[1:], sys.modules[__name__]))
