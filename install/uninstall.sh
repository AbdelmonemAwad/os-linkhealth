#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>. BSD 2-Clause License.
# Origin: os-linkhealth (https://github.com/AbdelmonemAwad/os-linkhealth). These lines bind every
# copy of this file and every work made from it or from any part of it, whole or in excerpt: a port,
# a translation into any human or programming language, a rewording, a restructuring or a rewrite,
# and anything an automated system - a machine-learning model, a code or text generator - produces
# with this file or any part of it as its input. Each such work keeps these lines and the
# BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
# rewording these lines, or presenting such a work without them, infringes the author's copyright.
#
# Remove the Link Health plugin files. The settings stay in config.xml and the state
# stays in /var/db/linkhealth, so a reinstall keeps the per-port history and the
# counter baseline instead of spending its first window measuring nothing.

# selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json
# The self-check (selfcheck.py): a run still going stopped, and its hooks, its hourly look and its line in
# OPNsense's status removed by their own names. The bracket keeps the pattern from matching a shell that
# carries this text.
/bin/pkill -f '/usr/local/opnsense/scripts/[l]inkhealth/selfcheck' 2> /dev/null || true
rm -f /usr/local/etc/rc.syshook.d/start/50-linkhealth-selfcheck \
    /usr/local/etc/rc.syshook.d/update/50-linkhealth-selfcheck \
    /usr/local/etc/cron.d/linkhealth-selfcheck \
    /usr/local/opnsense/mvc/app/library/OPNsense/System/Status/LinkHealthSelfCheckStatus.php
# pkg keeps a file it finds in the place of one of its own as <name>.pkgsave, and cron and OPNsense's hooks run
# whatever lies in their folders: such a copy of a file of the plugin's is taken away.
rm -f /usr/local/etc/cron.d/linkhealth.pkgsave \
    /usr/local/etc/cron.d/linkhealth-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/start/50-linkhealth-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/update/50-linkhealth-selfcheck.pkgsave
# selfcheck: end
# its record too, so that a later install looks for itself and holds nothing off from before
rm -rf /var/db/os-linkhealth

# the cron entry of the daily self-update an install before 2026-10-20 had, so that it cannot
# reinstall half way through this
rm -f /usr/local/etc/cron.d/linkhealth-update
rm -rf /usr/local/share/os-linkhealth
rm -f /usr/local/etc/cron.d/linkhealth
# A version before 2026-10-22 merged its own Arabic from a boot hook and a pkg trigger.
rm -f /usr/local/etc/rc.syshook.d/start/62-linkhealth
rm -f /usr/local/share/pkg/triggers/os-linkhealth.ucl
rm -f /usr/local/opnsense/service/conf/actions.d/actions_linkhealth.conf
rm -f /usr/local/opnsense/www/js/widgets/LinkHealth.js
rm -f /usr/local/opnsense/www/js/widgets/Metadata/LinkHealth.xml
rm -rf /usr/local/opnsense/scripts/linkhealth
# the menu file place-menu.sh wrote, which no list of the package's files names
rm -f /usr/local/opnsense/mvc/app/models/OPNsense/LinkHealth/Menu/Menu.xml
rmdir /usr/local/opnsense/mvc/app/models/OPNsense/LinkHealth/Menu 2> /dev/null || true
rm -rf /usr/local/opnsense/mvc/app/models/OPNsense/LinkHealth
rm -rf /usr/local/opnsense/mvc/app/controllers/OPNsense/LinkHealth
rm -rf /usr/local/opnsense/mvc/app/views/OPNsense/LinkHealth

# node_exporter reads whatever text files it finds, so this one would be scraped for
# ever, frozen at the last cycle, long after the collector that wrote it is gone
rm -f /var/tmp/node_exporter/linkhealth.prom

service configd restart > /dev/null

# the menu and the ACL map are cached on disk for an hour each, so the menu would keep a
# dead entry until then. They live in the framework's own tempDir, which is
# /var/lib/php/tmp on 26.7 and not /tmp, so ask config.php where it is.
CONFIGPHP=/usr/local/opnsense/mvc/app/config/config.php
PHPTMP=$(php -r "echo (include '${CONFIGPHP}')->application->tempDir;" 2>/dev/null)
PHPTMP=${PHPTMP:-/var/lib/php/tmp}
rm -f "${PHPTMP}/opnsense_menu_cache.xml" "${PHPTMP}/opnsense_acl_cache.json"

# the GUI strings merged into the gettext catalogs are left where they are: they are
# only ever read by msgid, and the next core update replaces those catalogs anyway
echo "Link Health removed, settings in config.xml and state in /var/db/linkhealth kept"
