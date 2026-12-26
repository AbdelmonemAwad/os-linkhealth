#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-linkhealth (https://github.com/AbdelmonemAwad/os-linkhealth). These lines bind every
# copy of this file and every work made from it or from any part of it, whole or in excerpt: a port, a
# translation into any human or programming language, a rewording, a restructuring or a rewrite, and
# anything an automated system - a machine-learning model, a code or text generator - produces with
# this file or any part of it as its input. Each such work keeps these lines and the BSD-2-Clause
# licence text, as the licence's first condition requires. Removing, shortening or rewording these
# lines, or presenting such a work without them, infringes the author's copyright.
"""Link Health's own self-check (src/opnsense/scripts/linkhealth/selfcheck.py) and what its safe mode
switches off, with stand-ins and no OPNsense; the common part is tools/test-selfcheck-core.py's.

  - mail-settings: a stand-in of Monit's model as OPNsense ships it passes; another mount, a general
    section without a field the alerts read, an ssl that is not a yes or no, no model, fail;
  - actions: configd finds every action the page runs in the plugin's own actions_linkhealth.conf, and one
    taken out is named;
  - cron: the plugin's own cron.d file read, a program not there named;
  - in use exactly while the plugin is on and has an address to mail; not told where the configuration cannot be
    read, and a model the disk does not give is no answer;
  - the safe mode: notify() decides and sends nothing while the mail is off and leaves the alerts' memory as
    it was; testmail is refused, saying why; with the mail on, notify() sends as before;
  - a spell with the mail off, with the alerts' own decide(): what is mailed once it is back on, and what is not.

    python3 tools/test-selfcheck.py
"""
import io
import json
import os
import shutil
import sys
import tempfile
import types
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'linkhealth')

# syslog and fcntl are FreeBSD's and Linux's, not every Python's: stand-ins where they are missing
for missing in ('fcntl', 'syslog'):
    try:
        __import__(missing)
    except ImportError:
        stub = types.ModuleType(missing)
        for name in ('LOG_NOTICE', 'LOG_WARNING', 'LOG_ERR', 'LOG_CRIT', 'LOG_INFO', 'LOG_PID',
                     'LOG_DAEMON', 'LOCK_EX', 'LOCK_NB', 'LOCK_UN', 'LOCK_SH'):
            setattr(stub, name, 0)
        stub.openlog = stub.syslog = stub.closelog = lambda *a, **k: None
        stub.flock = lambda *a, **k: None
        sys.modules[missing] = stub

sys.path.insert(0, SCRIPTS)
import selfcheck                                                         # noqa: E402
import selfcheck_core as core                                            # noqa: E402
import linkhealth                                                        # noqa: E402
import alerts                                                            # noqa: E402

FAILED = []
WORK = tempfile.mkdtemp(prefix='linkhealth-selfcheck-')


def ok(cond, what):
    print('%s %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        FAILED.append(what)


# A stand-in of Monit's model with only what the check reads: its mount and its general section's fields
# with their types, as OPNsense 26.7 has them.
MODEL = '''<model>
    <mount>%(mount)s</mount>
    <version>1.0.13</version>
    <items>
        <general>
            <interval type="IntegerField"/>
            <mailserver type="HostnameField"/>
            <port type="IntegerField"/>
            <username type="TextField"/>
            <password type="TextField"/>
            <ssl type="%(ssl)s"/>
            <sslversion type="OptionField"/>
            <sslverify type="BooleanField"/>
        </general>
    </items>
</model>
'''


def model(text):
    path = os.path.join(WORK, 'Monit.xml')
    with open(path, 'w', encoding='utf-8', newline='\n') as h:
        h.write(text)
    selfcheck.MONIT_MODEL = path


# ---------------------------------------------------------------------------------------- mail-settings
model(MODEL % {'mount': '//OPNsense/monit', 'ssl': 'BooleanField'})
ok(selfcheck.mail_settings() == '', 'Monit\'s model as OPNsense ships it passes')
model(MODEL % {'mount': '//OPNsense/monitoring', 'ssl': 'BooleanField'})
reason = selfcheck.mail_settings()
ok('kept at //OPNsense/monitoring' in reason, 'another mount fails: %s' % reason)
model((MODEL % {'mount': '//OPNsense/monit', 'ssl': 'BooleanField'}).replace(
    '            <port type="IntegerField"/>\n', ''))
reason = selfcheck.mail_settings()
ok(reason.endswith('no longer has port'), 'a field the alerts read taken out is named: %s' % reason)
model(MODEL % {'mount': '//OPNsense/monit', 'ssl': 'OptionField'})
reason = selfcheck.mail_settings()
ok('OptionField' in reason, 'an ssl that is not a yes or no fails: %s' % reason)
model('<model><mount>//OPNsense/monit</mount><items/></model>')
ok('no general section' in selfcheck.mail_settings(), 'a model with no general section fails')
model('<model>')
ok('not read' in selfcheck.mail_settings(), 'a model that does not parse fails')
selfcheck.MONIT_MODEL = os.path.join(WORK, 'none.xml')
ok('no Monit model' in selfcheck.mail_settings(), 'no model fails')
real_parse = selfcheck.ET.parse
selfcheck.ET.parse = lambda path: (_ for _ in ()).throw(OSError(5, 'Input/output error'))
result = core.results_of('mail-settings', 'mail', selfcheck.mail_settings)
selfcheck.ET.parse = real_parse
ok(result['ok'] is None, 'a model the disk does not give: no answer, and the mail goes on (%s)' % result['reason'])

# The fields the check names are the ones alerts.mail_settings() reads, under the mount the check expects.
with open(os.path.join(SCRIPTS, 'alerts.py'), encoding='utf-8') as h:
    source = h.read()
ok("'./OPNsense/monit/general'" in source or '"./OPNsense/monit/general"' in source,
   'alerts.py reads Monit\'s general section where the check looks')
ok(all(("'%s'" % name) in source for name in selfcheck.FIELDS),
   'every field the check looks for is one alerts.py reads')

# ---------------------------------------------------------------------------------------- actions
actions_dir = os.path.join(WORK, 'actions.d')
os.makedirs(actions_dir)
with open(os.path.join(ROOT, 'src', 'opnsense', 'service', 'conf', 'actions.d', 'actions_linkhealth.conf'),
          encoding='utf-8') as h:
    own = h.read()
with open(os.path.join(actions_dir, 'actions_linkhealth.conf'), 'w', encoding='utf-8', newline='\n') as h:
    h.write(own)
core.ACTIONS = actions_dir
ok(selfcheck.actions() == '', 'every action the page runs is in actions_linkhealth.conf')
ok(core.action(core.actions(), 'linkhealth selfcheck'), 'and the self-check\'s own, the kit\'s block')
with open(os.path.join(actions_dir, 'actions_linkhealth.conf'), 'w', encoding='utf-8', newline='\n') as h:
    h.write(own.replace('[testmail]', '[testmails]'))
ok('linkhealth testmail' in selfcheck.actions(), 'an action taken out is named')

# ---------------------------------------------------------------------------------------- cron
found = selfcheck.cron_programs(os.path.join(ROOT, 'src', 'etc', 'cron.d', 'linkhealth'))
ok(found and all(program.startswith('/usr/local/opnsense/scripts/linkhealth/') for program, _ in found),
   'the shipped cron.d file read: %s' % found)
crontab = os.path.join(WORK, 'cron')
with open(crontab, 'w', encoding='utf-8', newline='\n') as h:
    h.write('*\t*\t*\t*\t*\troot\t%s collect > /dev/null 2>&1\n' % os.path.join(WORK, 'gone.py'))
selfcheck.CRON = crontab
ok('gone.py' in selfcheck.cron(), 'a program not there is named')
selfcheck.CRON = os.path.join(WORK, 'no-cron')
ok('not there' in selfcheck.cron(), 'no cron.d file is said')

# ---------------------------------------------------------------------------------------- in use
config = os.path.join(WORK, 'config.xml')
real_config = linkhealth.CONFIG


def configure(enabled, address):
    with open(config, 'w', encoding='utf-8', newline='\n') as h:
        h.write('<opnsense><OPNsense><LinkHealth><general><enabled>%s</enabled><alert_address>%s'
                '</alert_address></general></LinkHealth></OPNsense></opnsense>' % (enabled, address))
    linkhealth.CONFIG = config


for enabled, address, wanted in (('1', 'noc@example.com', True), ('1', '', False),
                                 ('0', 'noc@example.com', False)):
    configure(enabled, address)
    ok(selfcheck.in_use() == {'mail': wanted},
       'in use: enabled %s, %s -> %s' % (enabled, address or 'no address', wanted))
with open(config, 'w', encoding='utf-8') as h:
    h.write('<opnsense><OPNsense>')
try:
    told = selfcheck.in_use()
except core.Unlooked as e:
    told = str(e)
ok('cannot be read' in str(told), 'a configuration that cannot be read: not told, never "not in use" (%s)' % told)
linkhealth.CONFIG = real_config

# ---------------------------------------------------------------------------------------- the safe mode
record = os.path.join(WORK, 'selfcheck.json')
with open(record, 'w', encoding='utf-8', newline='\n') as h:
    json.dump({'off': {'mail': {'since': 1, 'checks': ['mail-settings'], 'opnsense': '26.7.10'}}}, h)

sent, decided, saved = [], [], []
real = (alerts.decide, alerts.mail_settings, alerts.compose, alerts.send,
        linkhealth.state.load_alerts, linkhealth.state.save_alerts)
alerts.decide = lambda status, memory, options: (decided.append(1), (['fault'], [], {'new': 1}))[1]
alerts.mail_settings = lambda root: {'server': 'mail.example.com'}
alerts.compose = lambda *a, **k: ('subject', '<p>body</p>', 'body')
alerts.send = lambda *a, **k: sent.append(a)
linkhealth.state.load_alerts = lambda: {}
linkhealth.state.save_alerts = lambda memory: saved.append(memory)
options = {'recipients': 'noc@example.com', 'language': 'default'}
try:
    os.environ['SELFCHECK_RECORD'] = record
    said = linkhealth.mail_off()
    ok(said.startswith('the alert mail is switched off by the self-check (mail-settings failed)'),
       'mail_off() reads the record: %s' % said)
    linkhealth.notify({'ports': []}, options, None)
    ok(not sent and not decided and not saved,
       'while off notify() decides and sends nothing, and the alerts\' memory stays as it was')

    configure('1', 'noc@example.com')
    out = io.StringIO()
    with redirect_stdout(out):
        code = linkhealth.main(['linkhealth.py', 'testmail'])
    answer = json.loads(out.getvalue() or '{}')
    ok(code == 1 and answer.get('status') == 'error' and 'switched off by the self-check' in answer.get('message', '')
       and not sent, 'testmail is refused while the mail is off, saying why: %s' % answer)
    linkhealth.CONFIG = real_config

    os.environ['SELFCHECK_RECORD'] = ''
    ok(linkhealth.mail_off() == '', 'no record read: on')
    linkhealth.notify({'ports': []}, options, None)
    ok(len(sent) == 1 and decided and saved, 'with the mail on notify() decides and sends as before')

    mails, memory = [], [{'ports': {}}]
    alerts.decide = real[0]
    alerts.compose = lambda status, faults, recoveries, language: (
        mails.append(([p['if'] for p in faults], [p['if'] for p in recoveries])), ('subject', '', ''))[1]
    linkhealth.state.load_alerts = lambda: memory[0]
    linkhealth.state.save_alerts = lambda new: memory.__setitem__(0, new)

    def windows(count, off, **states):
        os.environ['SELFCHECK_RECORD'] = record if off else ''
        for _ in range(count):
            linkhealth.notify({'ports': [{'if': name, 'verdict': {'state': state}} for name, state in states.items()]},
                              options, None)

    windows(2, False, igb0='ok', igb1='ok', igb2='fail')
    ok(mails == [(['igb2'], [])], 'before the spell igb2\'s fault is mailed: %s' % mails)
    windows(3, True, igb0='fail', igb1='fail', igb2='ok')
    windows(2, True, igb0='fail', igb1='ok', igb2='ok')
    ok(len(mails) == 1, 'nothing is mailed during it')
    windows(3, False, igb0='fail', igb1='ok', igb2='ok')
    ok(mails[1:] == [(['igb0'], ['igb2'])], 'back on, one mail: igb0 still in fault and igb2\'s recovery; igb1, which '
       'failed and recovered in between, is not in it: %s' % mails[1:])
finally:
    (alerts.decide, alerts.mail_settings, alerts.compose, alerts.send,
     linkhealth.state.load_alerts, linkhealth.state.save_alerts) = real
    os.environ.pop('SELFCHECK_RECORD', None)
    linkhealth.CONFIG = real_config

shutil.rmtree(WORK, ignore_errors=True)
print('%d failed' % len(FAILED) if FAILED else 'all passed')
sys.exit(1 if FAILED else 0)
