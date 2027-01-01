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

    Turns a window of measurements into a sentence a person can act on.

    The order of the checks is the order of their authority:

      1. frames corrupted on the wire - the only signal that has ever caught a
         real fault on the machine this was written for;
      2. a link negotiating below the speed its own PHY advertises, which is
         the classic broken pair, and the one rich check available even on
         hardware that counts no errors at all;
      3. collisions on a full-duplex link, which mean a duplex mismatch;
      4. a link that keeps coming and going;
      5. the transceiver's own telemetry, which is corroboration and never a
         verdict: during a genuine fault that corrupted 3.81% of frames, both
         modules reported every value inside its own limits with no flag set.

    A port carrying too little traffic gets no error rate and no green tick. A
    rate computed from a handful of frames is not a measurement, and a green
    tick on a port nobody is using is a lie that costs somebody an afternoon.
    Check 4 needs no frames, so it is made whatever the port carried. So is
    check 2, but what it finds on such a port is said and is no warning.
"""

ORDER = {'ok': 0, 'unknown': 0, 'idle': 0, 'down': 0, 'disabled': 0, 'info': 0, 'watch': 1, 'warn': 2, 'fail': 3}


def _reason(code, severity, text, advisory=False, **params):
    return {'code': code, 'severity': severity, 'text': text,
            'advisory': advisory, 'params': params}


def _worst(reasons):
    """The state, decided only by what measures the link itself.

    Transceiver readings are carried alongside and shown, but they never set
    the state. That is not a stylistic choice: through a fault that corrupted
    3.81% of received frames, both modules reported every value inside its own
    limits. A tool that let optics speak for the link would have called that
    port healthy, and a tool that let optics condemn a link would raise alarms
    about ports that are carrying traffic perfectly well.
    """
    state = 'ok'
    for reason in reasons:
        if reason.get('advisory'):
            continue
        if ORDER.get(reason['severity'], 0) > ORDER.get(state, 0):
            state = reason['severity']
    return state


def _optics_limits(port, thresholds):
    """The receive/transmit power range for whatever is plugged in.

    The module's own thresholds are richer but looser: a transceiver on the
    reference machine declares its low-power alarm 6.2 dB below the floor its
    own media type allows. The specification wins.
    """
    media = (port.get('optics') or {}).get('type', '') + ' ' + port['link'].get('media', '')
    media = media.upper().replace(' ', '')
    table = thresholds['optics']['media']
    for key, limits in table.items():
        if key == 'default':
            continue
        if key.replace('-', '').replace('BASE', 'BASE') in media.replace('-', ''):
            return limits
    return table['default']


def _downshift(link):
    """Negotiated below what the port can do."""
    if not link['downshift']:
        return []
    return [_reason(
        'downshift', 'warn',
        'negotiated %s where the port supports %s - usually a broken pair in the cable'
        % (_speed(link['speed_mbps']), _speed(link['max_speed_mbps'])),
        speed=link['speed_mbps'], max_speed=link['max_speed_mbps'])]


def _flapping(flap, thresholds):
    """The link coming and going."""
    # The losses, not the transitions: "went down and came back" is one of each.
    count = (flap or {}).get('losses', 0)
    if count >= thresholds['flaps']['fail']:
        code, severity = 'flapping_fail', 'fail'
    elif count >= thresholds['flaps']['warn']:
        code, severity = 'flapping_warn', 'warn'
    else:
        return []
    return [_reason(code, severity,
                    'the link went down and came back %d times in the last hour' % count, count=count)]


def _dark(link):
    """The verdict on a port that is switched off or has no link, or None where neither is so."""
    if not link['admin_up']:
        return {'state': 'disabled', 'reasons': [
            _reason('disabled', 'info', 'port is switched off in the configuration')]}
    if link['state'] != 'active':
        return {'state': 'down', 'reasons': [
            _reason('down', 'info', 'no cable, or nothing answering at the other end')]}
    return None


def _moved(port, deltas, kind):
    """The counters of one class that moved: {counter: by how much}."""
    meta = port.get('counter_meta') or {}
    return {name: value for name, value in deltas.items()
            if value and (meta.get(name) or {}).get('class') == kind}


def wire_errors(port, deltas):
    """The frames that arrived broken, and the counters that say so: (how many, {counter: how many}).

    Where one of the counters of what a cable does to a frame moved, they decide.
    The driver's total is the fallback for hardware that offers nothing else.
    The two are never added: the total already contains the causes.

    Some totals hold more than damage, and drivers.json says which: on em, igb,
    igc, ix and bge the frames a busy host had no room for, on ixl those with a
    wrong checksum inside, on ice every loss of the link. By such a total a good
    cable on a loaded firewall would be a failing one, so it says nothing where
    the driver has counters for the cable and they stood still.

    A counter marked `wire` there is no total. igb's recv_errs is the frames its
    PHY flagged as broken while they came in. Such a frame can be a CRC error
    too, so it is not added either: it speaks where none of the others moved.
    """
    meta = port.get('counter_meta') or {}
    causes = _moved(port, deltas, 'cable')
    if causes:
        return sum(causes.values()), causes
    if port.get('total_holds_more') and any(about.get('class') == 'cable' for about in meta.values()):
        return sum(value for name, value in deltas.items() if (meta.get(name) or {}).get('wire')), {}
    return deltas.get('totals_rx_errors', 0), {}


def broken(port, deltas):
    """Whether frames arrived broken in this window, or collided on a link where none may."""
    return bool(wire_errors(port, deltas)[0] or
                (port['link'].get('duplex') == 'full' and _moved(port, deltas, 'duplex')))


def unrated(port, flap, thresholds, why):
    """The verdict on a port that has not carried enough frames for an error rate.

    `why` is the sentence that says so. The minimum of frames is there to keep
    a rate honest, and the losses of the link are no rate, so they are judged
    here as judge() judges them. A port without them is idle.

    A speed below the port's own is said, and warns of nothing by itself. Quiet
    ports are where the slow devices are - a printer, a PC that is asleep - and
    each would be a warning and a mail every six hours for a port that carries
    too little to lose anything by it.

    A port that is switched off or has no link is not warned about, and not
    called idle: it is disabled or down at every look, as judge() has it.
    """
    dark = _dark(port['link'])
    if dark:
        return dark
    flapping = _flapping(flap, thresholds)
    return {'state': _worst(flapping) if flapping else 'idle',
            'reasons': _downshift(port['link']) + flapping + [why]}


def uncounted(judgement):
    """The verdict on a port where nothing counts the frames that arrive broken.

    What was found without them stands: a speed below the port's own, a link that keeps going away. But there
    is no error rate, however much the port carried, and it is called neither clean nor idle.
    """
    if judgement['state'] in ('down', 'disabled'):
        return judgement
    told = [reason for reason in judgement['reasons']
            if reason['code'] not in ('clean', 'quiet', 'gathering', 'baseline')]
    return {'state': 'unknown' if judgement['state'] in ('ok', 'idle') else judgement['state'],
            'reasons': told + [_reason('uncounted', 'info', 'broken frames are not counted on this port')]}


def judge(port, deltas, usable, flap, thresholds, window_seconds):
    """Everything the plugin has to say about one port, this window."""
    link = port['link']
    reasons = []

    dark = _dark(link)
    if dark:
        return dark

    # ---- how much did we see, and how much of it was broken ----------------
    frames = deltas.get('_rx_frames')
    if frames is None:
        frames = deltas.get('totals_rx_frames', 0)

    errors, named = wire_errors(port, deltas)
    colliding = _moved(port, deltas, 'duplex')
    duplex_errors = sum(colliding.values())
    named.update(colliding)

    if not usable:
        return unrated(port, flap, thresholds, _reason(
            'baseline', 'info', 'first look at this port - measuring from here'))

    if frames < thresholds['min_frames']:
        return dict(unrated(port, flap, thresholds, _reason(
            'quiet', 'info',
            'only %d frames in this window - not enough traffic to judge' % frames,
            frames=frames)), frames=frames)

    ppm = int(round(errors * 1000000.0 / frames)) if frames else 0
    limits = thresholds['error_ppm']

    if ppm >= limits['fail']:
        reasons.append(_reason(
            'errors_fail', 'fail',
            '%.2f%% of received frames were corrupted (%s)' % (ppm / 10000.0, _causes(named, port)),
            ppm=ppm, percent=round(ppm / 10000.0, 3), causes=named))
    elif ppm >= limits['warn']:
        reasons.append(_reason(
            'errors_warn', 'warn',
            '%d corrupted frames per million (%s)' % (ppm, _causes(named, port)),
            ppm=ppm, causes=named))
    elif ppm >= limits['watch']:
        reasons.append(_reason(
            'errors_watch', 'watch',
            'a few frames are being corrupted (%d per million)' % ppm,
            ppm=ppm, causes=named))

    # ---- negotiated below what the port can do -----------------------------
    reasons.extend(_downshift(link))

    # ---- collisions on a full-duplex link ----------------------------------
    if duplex_errors and link.get('duplex') == 'full':
        duplex_ppm = int(round(duplex_errors * 1000000.0 / frames)) if frames else 0
        severity = 'fail' if duplex_ppm >= thresholds['duplex_ppm']['fail'] else 'warn'
        reasons.append(_reason(
            'duplex', severity,
            'collisions on a full-duplex link (%d) - the two ends disagree about duplex'
            % duplex_errors,
            collisions=duplex_errors, ppm=duplex_ppm))

    # ---- the link coming and going -----------------------------------------
    reasons.extend(_flapping(flap, thresholds))

    reasons.extend(optics_advice(port, thresholds))

    if not reasons:
        reasons.append(_reason('clean', 'info', 'clean - %s frames, no errors' % f'{frames:,}',
                               frames=frames))

    return {
        'state': _worst(reasons),
        'frames': frames,
        'errors': errors,
        'ppm': ppm,
        'reasons': reasons,
    }


def optics_advice(port, thresholds):
    """Advisory notes about the transceiver. Never the verdict on their own."""
    optics = port.get('optics') or {}
    if not optics.get('present'):
        return []

    notes = []
    limits = _optics_limits(port, thresholds)
    spec = thresholds['optics']

    rx = optics.get('rx_dbm')
    if rx is not None:
        low, high = limits['rx_dbm']
        if rx < low:
            notes.append(_reason(
                'optics_rx_low', 'watch',
                'receive power %.2f dBm is below what this media type needs (%.1f dBm)' % (rx, low),
                rx_dbm=rx, minimum=low, advisory=True))
        elif rx > high:
            notes.append(_reason(
                'optics_rx_high', 'watch',
                'receive power %.2f dBm is above the overload point (%.1f dBm)' % (rx, high),
                rx_dbm=rx, maximum=high, advisory=True))
        elif rx - low < spec['margin_db']['thin']:
            notes.append(_reason(
                'optics_rx_thin', 'info',
                'only %.1f dB of optical margin left' % (rx - low), margin=round(rx - low, 1), advisory=True))

    temperature = optics.get('temp_c')
    if temperature is not None:
        if temperature >= spec['temperature_c']['fail']:
            notes.append(_reason(
                'optics_hot_fail', 'warn',
                                 'transceiver is at %.0f C' % temperature, temp_c=temperature, advisory=True))
        elif temperature >= spec['temperature_c']['warn']:
            notes.append(_reason(
                'optics_hot', 'info',
                                 'transceiver is running warm (%.0f C)' % temperature,
                                 temp_c=temperature, advisory=True))

    voltage = optics.get('vcc_v')
    if voltage is not None:
        if voltage < spec['voltage_v']['min'] or voltage > spec['voltage_v']['max']:
            notes.append(_reason(
                'optics_voltage', 'watch',
                                 'transceiver supply is %.2f V' % voltage, vcc_v=voltage, advisory=True))

    return notes


def module_changed(port, previous_optics):
    """Someone swapped or pulled a transceiver since the last look.

    Worth saying out loud: on the machine this was written for, the fault that
    cost an evening was two ends of one fibre holding different modules, and
    the serial number is the only place that is ever visible. It is said beside
    the verdict, as everything a transceiver says, and is none itself.
    """
    optics = port.get('optics') or {}
    before = previous_optics or {}
    if not before.get('present'):
        return None
    if not optics.get('present'):
        return _reason('optics_gone', 'warn', 'the transceiver is no longer there',
                       was=before.get('pn', ''), advisory=True)
    if before.get('sn') and optics.get('sn') and before['sn'] != optics['sn']:
        return _reason('optics_swapped', 'info',
                       'the transceiver was changed (%s -> %s)' % (before.get('pn', '?'), optics.get('pn', '?')),
                       was=before.get('sn'), now=optics.get('sn'), advisory=True)
    return None


def module_news(port, remembered, now, keep):
    """What became of a port's transceiver: (what to remember of it, the reasons to give for it).

    A change is there to be seen in one look alone, and the link is down in it,
    so it is remembered, and said for `keep` seconds whatever the port carries.
    A module that was pulled is remembered until another one is seen, which is
    then compared with it. One that is back was not changed, and one that could
    not be read is gone only where the port waits for a link: not while it has
    one, nor while it is switched off.
    """
    optics = port.get('optics') or {}
    last = remembered.get('module') or remembered.get('optics') or {}
    news = remembered.get('news')
    gone = bool(news) and news['reason']['code'] == 'optics_gone'
    found = module_changed(port, last)
    if optics.get('present'):
        last = {key: optics.get(key) for key in ('present', 'pn', 'sn')}
        if found or gone:
            news = {'at': now, 'reason': found} if found else None
    elif found and not gone and port['link']['state'] == 'down':
        news = {'at': now, 'reason': found}
    return {'module': last, 'news': news}, [news['reason']] if news and now - news['at'] < keep else []


def _speed(mbps):
    if not mbps:
        return 'unknown'
    return '%d Gbit/s' % (mbps // 1000) if mbps >= 1000 else '%d Mbit/s' % mbps


def _causes(named, port):
    """Name what the hardware actually counted, in words, worst first."""
    if not named:
        return 'the driver reports errors but cannot say which kind'
    meta = port.get('counter_meta', {})
    parts = sorted(named.items(), key=lambda item: -item[1])
    return ', '.join('%s: %s' % (meta.get(name, {}).get('label', name), f'{value:,}')
                     for name, value in parts[:3])
