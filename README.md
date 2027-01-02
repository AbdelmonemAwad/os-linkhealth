<picture>
  <source media="(min-width: 641px) and (prefers-color-scheme: dark)" srcset="https://npuforge.org/readme/top/os-linkhealth-dark.svg">
  <source media="(min-width: 641px) and (prefers-color-scheme: light)" srcset="https://npuforge.org/readme/top/os-linkhealth-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="https://npuforge.org/readme/top/os-linkhealth-narrow-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://npuforge.org/readme/top/os-linkhealth-narrow-light.svg">
  <img src="https://npuforge.org/readme/top/os-linkhealth-light.svg" alt="os-linkhealth - A failing cable or transceiver, by the name on the chassis. os-xgs-npu turns two, December 2024 to December 2026. Thank you to everyone who tested, reported and contributed. Happy New Year 2027." width="100%">
</picture>

<p align="center">⚠️ <a href="https://npuforge.org/before-you-install/"><b>Before you install</b></a>: no warranty &middot; official source and licence</p>

<p align="center">
  <a href="https://github.com/AbdelmonemAwad/os-linkhealth/releases/latest"><img alt="the newest release" src="https://img.shields.io/github/v/release/AbdelmonemAwad/os-linkhealth?sort=semver&amp;style=flat-square&amp;label=release&amp;color=8250df"></a>
  <a href="https://github.com/AbdelmonemAwad/os-linkhealth/actions/workflows/checks.yml"><img alt="checks on main" src="https://img.shields.io/github/actions/workflow/status/AbdelmonemAwad/os-linkhealth/checks.yml?branch=main&amp;style=flat-square&amp;label=checks"></a>
  <a href="https://www.bestpractices.dev/projects/17963"><img alt="OpenSSF Best Practices" src="https://www.bestpractices.dev/projects/17963/badge"></a>
  <a href="LICENSE"><img alt="licence: BSD-2-Clause" src="https://img.shields.io/badge/licence-BSD--2--Clause-blue.svg?style=flat-square"></a>
  <a href="#link-health-for-opnsense"><img alt="OPNsense 26.7" src="https://img.shields.io/badge/OPNsense-26.7-d94f00.svg?style=flat-square"></a>
  <a href="https://github.com/AbdelmonemAwad/opnsense-arabic"><img alt="the page in English and in Arabic" src="https://img.shields.io/badge/GUI-English%20%C2%B7%20Arabic-2da44e.svg?style=flat-square"></a>
  <a href="https://github.com/AbdelmonemAwad/os-xgs-npu"><img alt="part of os-xgs-npu" src="https://img.shields.io/badge/part%20of-os--xgs--npu-9a6700.svg?style=flat-square"></a>
  <br>
  <a href="#the-fault-that-produced-this-plugin"><img alt="a 10G fibre with 3.81% of received frames failing CRC while every page said the link was up - measured on the reference machine" src="https://img.shields.io/badge/10G%20fibre-3.81%20%25%20of%20frames%20failing%20CRC%2C%20link%20up-brightgreen.svg?style=flat-square"></a>
  <a href="#what-it-does"><img alt="one port had carried 5,945 input errors since boot while clean for hours, and is judged clean: the verdict is on the change over a window" src="https://img.shields.io/badge/old%20errors-5%2C945%20since%20boot%2C%20port%20judged%20clean-brightgreen.svg?style=flat-square"></a>
  <a href="#link-health-for-opnsense"><img alt="tested on OPNsense 26.7.4_1 on an XG 330 with eighteen igb ports and two ix ports" src="https://img.shields.io/badge/tested%20on-XG%20330%2C%2018%20igb%20and%202%20ix%20ports-brightgreen.svg?style=flat-square"></a>
</p>

# Link Health for OPNsense

A plugin that watches every physical port on the firewall and tells you **which cable or
transceiver is going bad** — by the name printed on the chassis, not by the driver name the
kernel uses.

**How to use its page**, tab by tab, with pictures and what each value means:
[the user guide](https://npuforge.org/docs/manual/link-health/), and
[the same in Arabic](https://npuforge.org/ar/manual/link-health/).

I wrote it after spending an evening on a 10G fibre that was quietly corrupting frames. Every
page in the GUI said the link was up at 10G. The transceiver read perfectly healthy: temperature
fine, voltage fine, receive power comfortably inside its own limits, no alarm flag, no warning
flag. The only place the fault existed was in a hardware error counter that nobody looks at,
climbing by a few thousand frames a minute. That is the whole reason this plugin exists, and it
is why the verdict is built on the *change* in error counters over a window and never on optical
telemetry.

Tested on OPNsense 26.7.4_1 / FreeBSD 15.1, on one machine: an ex-Sophos XG330 with eighteen `igb`
ports and two `ix` ports. Everything below that says **measured here** was measured on that machine.
Everything else comes from the FreeBSD driver sources, and is marked where it matters. On 2026-10-31
it ran on OPNsense 26.7.8_1 on the first XGS 3300. 1.0.15 judges the front ports of an XGS by what was
counted at the port, and was tried on the second XGS 3300 and the XGS 136 on 2027-01-01; 1.0.16 shows who is
behind a port in no bridge too, and was tried on the second XGS 3300 on the same day; the latest release,
1.0.17, measures the front ports after a start before it judges them, and was tried there on 2027-01-02
([its
notes](https://github.com/AbdelmonemAwad/os-linkhealth/releases/tag/v1.0.17)).

<p align="center"><b>Contents:</b> <a href="#what-it-does">What it does</a> &middot; <a href="#what-it-does-not-do">What it does not do</a> &middot; <a href="#the-fault-that-produced-this-plugin">The fault that produced this plugin</a> &middot; <a href="#verdict-states">Verdict states</a> &middot; <a href="#what-a-port-can-tell-you">What a port can tell you</a> &middot; <a href="#the-page">The page</a> &middot; <a href="#the-front-panel-and-why-it-is-drawn-rather-than-photographed">The front panel, and why it is drawn rather than photographed</a> &middot; <a href="#the-load-test">The load test</a> &middot; <a href="#alerts">Alerts</a> &middot; <a href="#installation">Installation</a> &middot; <a href="#how-it-works">How it works</a> &middot; <a href="#port-labels-and-adding-your-appliance">Port labels, and adding your appliance</a> &middot; <a href="#known-limitations">Known limitations</a> &middot; <a href="#in-the-xgs-image">In the XGS image</a> &middot; <a href="#updates">Updates</a> &middot; <a href="#license">License</a></p>

<p>
<a href="https://npuforge.org/docs/manual/link-health/"><picture>
  <source media="(min-width: 641px) and (prefers-color-scheme: dark)" srcset="https://npuforge.org/readme/tour/os-linkhealth-dark.svg">
  <source media="(min-width: 641px) and (prefers-color-scheme: light)" srcset="https://npuforge.org/readme/tour/os-linkhealth-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="https://npuforge.org/readme/tour/os-linkhealth-narrow-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://npuforge.org/readme/tour/os-linkhealth-narrow-light.svg">
  <img src="https://npuforge.org/readme/tour/os-linkhealth-light.svg" alt="XGS: Link Health in OPNsense on an XGS 3300, one tab after the other, and under each page what was measured: 3.81 % of all frames came in broken over a link that was up at 10 Gbit/s, with good light and no warning; 36 models of the XGS range are drawn from their layout, and 14 expansion modules; − 2.70 dBm of light and 53.8 °C: everything a module said was right while the frames were not; 0.64 % of one core for a look at twenty ports every minute." width="100%">
</picture></a>
</p>

**Its page** on the second XGS 3300 with the lab's own traffic, one tab after the other, and under each what was
measured. What each part of it does, step by step: [the user guide](https://npuforge.org/docs/manual/link-health/).

## What it does

- Reads the hardware error counters of every physical port once a minute and judges each port on
  the **delta over the window**, never on the cumulative value. One port on the reference machine
  has carried 5,945 input errors since boot while being completely clean for hours (measured
  here); a tool that reads the raw counter paints that port red forever.
- Notices **downshift**: a port negotiating below the fastest rung its own PHY advertises, or below
  the speed it was set to where somebody set one. This is the classic symptom of a broken pair in a
  copper cable, and it is readable on every driver, including the ones with no error counters at all.
- Names the port the way the chassis does. An alert says `PortA3`, not `igb2`.
- **Draws the front of the appliance** — one socket per socket, in the order and the bays the
  layout file records, each coloured with its verdict — so a fault has a position on the box and
  not only a name in a list. It is a drawing and not a photograph, for the licensing reason given
  below; and an arrangement nobody has yet checked against the metal is a claim, so until
  somebody has watched a socket blink the page says so in as many words.
- **Blinks a socket on command**, so the printed label and the interface name can be tied together
  by looking at the machine rather than by trusting a table.
- Shows the transceiver's identity and readings where the driver provides them — as
  corroboration, never as the verdict.
- Mails about a fault once, not once a minute, and mails again when the port recovers.
- Offers a "test now" button for ports that are too quiet to judge.

## What it does not do

Please read **[docs/limits.md](docs/limits.md)** before you expect something from it. The short
version: no cable length or distance-to-fault, no readings from the transceiver at the far end,
no transceiver readings at all on `em`/`igb`/`igc` ports even when they drive an SFP cage, no
per-cable verdict on appliances that put many jacks behind one internal switch chip, no photograph
of your appliance, and no verdict derived from packet loss.

It also does not graph anything over time and does not identify neighbours. Both jobs already
have good tools on OPNsense, and this plugin leaves them alone.

## The fault that produced this plugin

A 10G fibre run between the firewall and a switch, both ends lit, link `active`, media
`10Gbase-SR`, full duplex. Measured here:

| What was read | What it said |
| --- | --- |
| Link state | active, 10Gbase-SR, full duplex |
| Received frames failing CRC | **3.81% of all received frames** — 38,100 ppm |
| Module temperature | 53.8 °C, normal |
| Supply voltage | 3.30 V, normal |
| Receive power | −2.70 dBm, well inside the 10GBASE-SR range |
| Transmit bias | 7.91 mA, normal |
| Module alarm flag | not set |
| Module warning flag | not set |

A plugin that trusted the optics would have reported a healthy link, because by every optical
measure the link *was* healthy. The error counter was the only witness.

What the optics did give was the module's **identity**, and that is what found the fault in
seconds once it was on screen: the two ends of the one fibre held **different modules**. So the
plugin reads optics for identity and for advisory warnings, and builds the verdict out of counter
deltas. It also remembers each module's serial number, so a transceiver that is swapped or
removed is reported as a change rather than as a mystery.

## Verdict states

One port, one window (60 seconds by default). `ppm` is errored frames per million received
frames, over that window alone.

| State | When | What the page says |
| --- | --- | --- |
| `down` | the link is not active | "no cable, or nothing answering at the other end" |
| `disabled` | the port is administratively down | "port is switched off in the configuration" |
| `idle` | the port has a link, and it is the first window for it, or it is still gathering frames towards `min_frames` (default 1000), or an hour of gathering did not reach it — and there are fewer than 3 flaps in an hour | "measuring: 84 of 1,000 frames so far, over 3 min" |
| `unknown` | the port has a link, and nothing counts the frames that arrive broken there | "broken frames are not counted on this port" |
| `ok` | no rule fired | "clean — 51,092 frames, no errors" |
| `watch` | 10 ppm or more | "a few frames are being corrupted (14 per million)" |
| `warn` | 100 ppm or more, **or** a downshift, **or** collisions on a full-duplex link, **or** 3 or more flaps in an hour | "negotiated 100 Mbit/s where the port supports 1 Gbit/s — usually a broken pair in the cable" |
| `fail` | 1000 ppm or more (0.1%), **or** collisions above the duplex threshold, **or** 10 or more flaps in an hour | "3.81% of received frames were corrupted (CRC errors: 38,142)" |

`idle` is deliberately neither green nor red. A port with no traffic has not been proved good and
has not been proved bad, and saying otherwise is the fastest way to make the page worthless. That
is what the load test is for.

`unknown` is grey for another reason. On the front ports of a Sophos XGS a frame that arrives broken is
dropped behind the socket, before the firewall sees it, so the driver's own error total stays at 0
whatever the cable does. Where nothing else has counted those frames there is no error rate, and the
page does not call the port clean, however much it carries. Its speed and its flaps are judged like any
other port's. [docs/limits.md](docs/limits.md) says on which models that is. On the models where they are
counted, they are read every five minutes, for the first time some minutes after a start, and a port is
judged by what came between two readings. Until the second one the page calls it unknown, "first look at
this port - measuring from here", and a speed below its own is said without a warning. Where the first
one stays away for a quarter of an hour, the page says that the port is not counted.

A small window is not thrown away, though — it is added to the one before it, and the error rate
waits until there are enough frames to mean something. This machine has gigabit ports carrying a
couple of hundred frames a minute, because nearly everything goes over the 10G link, and judged
one minute at a time they would read "not enough traffic" for ever and never be judged at all. So
a busy port is still judged every minute, since one minute already clears the bar, and a quiet one
is judged more slowly rather than not at all. After an hour of gathering
(`max_accumulate_seconds`) the port is judged on whatever it did see, and the page says how little
that was.

Only the error rate waits like that. The flaps are not counted in frames, so they are judged at
every look, however little the port carries: four flaps in an hour are a warning, and a mail, on a
port with twelve frames a minute as on a busy one. A speed below the port's own is said at every
look too, but it is no warning by itself while the port is that quiet: it is more often a slow
device than a broken pair, and a port that carries next to nothing loses nothing by it. A port that
was set to a speed by hand is not below its own at that speed.

A port whose link goes away is `down`, not `fail`. It may well be somebody unplugging a laptop, a
switch rebooting, or an ISP doing whatever ISPs do at four in the morning, and a firewall that
mails about every dark port teaches you to delete its mail unread. A link that keeps going away
*is* judged — that is the flap rule above — and the frames that did arrive are judged whatever the
link does afterwards. A flap is one loss of the link with its return: four losses in an hour are
four flaps, and a cable reseated in one second is one, however many lines the kernel writes about
it.

The thresholds sit far below the real fault (38,100 ppm) and well above counter noise: a clean
port on the reference machine measures exactly 0 (measured here).

Optics can only add an **advisory reason** to a verdict, never a state of their own: receive power
outside the IEEE range for the media type — 10GBASE-SR, -LR and -ER, 1000BASE-SX and -LX,
25GBASE-SR, with a deliberately wide fallback for anything else — or within 2 dB of its floor,
module temperature above 70 °C and again above 80 °C, supply voltage outside 3.1–3.5 V, a module
whose serial number changed, or a module that vanished. These last two are found at the next look,
on a quiet port as on a busy one, and stay beside the verdict for an hour. The module's own alarm
thresholds are read but **clamped to the IEEE range**, because vendors set them far looser than the
standard — one module on the reference machine declares its low-power alarm 6.2 dB below the spec
floor (measured here).

Nothing here ever alerts on a dark port, on counters accumulated before the plugin started, on an
ISP-side WAN link change, or on ICMP loss.

## What a port can tell you

Support is detected **per port**, as seven independent flags. There are no tiers; a "tier" would
only be a label.

| Flag | Meaning | How it is detected |
| --- | --- | --- |
| `LINK` | link state is readable | always |
| `NETSTAT` | aggregate in/out error counters | always (`netstat -i -b -n -W`, read once for the whole machine), but for a front port of a Sophos XGS whose broken frames nothing has counted |
| `MEDIA_LADDER` | the list of media the PHY advertises, which is what makes downshift detectable | `ifconfig -m` printed a `supported media` block |
| `COUNTERS` | per-cause hardware counters (CRC, alignment, symbol, length, …) | the driver is in `drivers.json` **and** one probe OID answers; on the front ports of a Sophos XGS, os-xgs-npu has read the port's counters in the last 15 minutes |
| `IDENTIFY_LED` | this socket's own LED can be made to blink, which is what turns a drawn layout from a claim into something somebody has checked | `/dev/led/<interface>` exists, which is the driver's own answer; or, on a Sophos XGS appliance, its chassis group says `identify: coprocessor` and os-xgs-npu can reach the coprocessor (`npu-run.sh`, or the management link) |
| `OPTICS_INVENTORY` | module type, vendor, part number, serial number | `ifconfig -v` printed a `plugged:` line |
| `OPTICS_DOM` | temperature, voltage, receive power, transmit bias | `ifconfig -v` also printed a `module temperature:` line |

Two rules follow, and they are worth knowing before you go looking for a missing box on the page:

- **One algorithm runs at every level.** `NETSTAT` alone is enough to raise "this port is
  corrupting frames". `COUNTERS` adds *why* — CRC against alignment against length — and tells damage
  from what else a driver's total holds.
- **A panel appears if and only if its flag is set.** A port with no optics shows no optics box,
  not an empty one.

### How support varies by driver

The rows below are named the way `ifconfig -l` names your ports — by the prefix of the interface
name, which is also how `drivers.json` is keyed. That is not always the module name: FreeBSD's
`mlx5en` gives you `mce0`, and `mlx4en` gives you `mlxen0`.

| Interface | Per-cause counters | Transceiver data | Always available |
| --- | --- | --- | --- |
| `em`, `lem`, `igb`, `igc` | yes — `mac_stats.{crc_errs, alignment_errs, symbol_errors, sequence_errors, recv_length_errors, recv_errs, …}` | **none, ever** — including their SFP cages | link state, aggregate errors, media ladder |
| `ix`, `ixv` | yes — different names: `mac_stats.{crc_errs, byte_errs, ill_errs, rec_len_errs, rx_errs, short_discards, …}` | full, when a module with DDM is seated | link state, aggregate errors, media ladder |
| `ixl`, `iavf`, `ice`, `cxgbe`, `cxl`, `cc`, `bnxt`, `mce` | yes — each with its own tree, and each of those trees written from the driver source rather than from a machine | full (these drivers implement `SIOCGI2C`) | link state, aggregate errors, media ladder |
| `mlxen` | none read — its counters hang off `hw.mlxen`, and the plugin reads `dev.` | full, as above | link state, aggregate errors, media ladder |
| `bge`, `bce` | yes — CamelCase names, from the driver source as well | none | link state, aggregate errors, media ladder |
| `re`, `rge`, `axgbe`, `qlnxe`, USB adapters (`ue`, `axge`, `ure`), most consumer NICs | none | none | link state, aggregate errors, media ladder |
| `oxp`, `npup`: the front ports of a Sophos XGS, with os-xgs-npu | XGS 2100, 2300, 3100 and 3300: yes — counted behind the socket, by the switch chip or by the coprocessor's own MAC, and read every five minutes. XGS 87 to 138: none | none here; they stand on **XGS: Transceivers** | link state, media ladder |
| anything not in `drivers.json` | none | only if `ifconfig -v` prints the block | link state, aggregate errors, media ladder |
| guest NICs: `vtnet`, `vmx`, `hn`, `xn` | none | none | link state and aggregate errors — kept on the page, but there is no cable behind them to diagnose |
| virtual: `lagg`, `vlan`, `bridge`, `wg`, `ovpn`, `lo`, … | not applicable | not applicable | skipped entirely — they carry no cable of their own, and judging them would double-count the members that do |

The two optics columns are decided by what `ifconfig -v` prints, not by the counter map: a driver
`drivers.json` has never heard of still gets its transceiver panel if it prints a `plugged:` line,
and a driver listed there gets none if it does not.

The drivers do not share a vocabulary. `igb` and `ix` have exactly one error counter name in
common — `crc_errs` — and nothing else; `dev.igb.0.mac_stats.byte_errs` is simply an unknown OID
(measured here). That is why the counter map is a data file keyed by driver, holding the full
relative path of each counter, and not a list of names assumed to be universal.

Each counter also carries a class, because not every counter that increments is damage:

- **cable** — CRC, alignment, symbol, illegal-byte, runt, jabber, fragment. A physical problem,
  and the only class the error rate is built from.
- **aggregate** — the driver's own sum of receive errors, which `netstat` shows as input errors. Used
  only where no cable counter moved, and never added on top of one: the sum already contains the
  causes, so adding them would count every error twice. Some of these sums hold more than damage: on
  `em`, `igb`, `igc`, `ix`, `bge` and `bce` the frames a busy host had no room for, on `ixl` those with
  a wrong checksum inside, on `ice` every loss of the link. Those are no fault of the cable, so there
  the sum is not used at all beside the cable counters. The `recv_errs` of `em`, `igb` and `igc` are
  not such a sum but the frames the PHY itself flagged as broken, and they count where none of the
  cable counters moved.
- **duplex** — collisions: `late_coll`, `excess_coll`, `collision_count`, `coll_ext_errs`. On a
  link that negotiated full duplex these mean the two ends disagree about duplex, which is judged
  on its own much stricter threshold rather than mixed into the error rate.
- **flap** — `local_faults`, `remote_faults`. These count link transitions, administrative ones
  included: the two healthy 10G ports on the reference machine carry 997 and 832 remote faults,
  and 22 and 41 local ones, with nothing wrong on either (measured here). They are reported, never
  alerted on the way CRC is.
- **load** — `missed_packets`, `recv_no_buff`, `short_discards`. The host could not keep up. That
  is a capacity story, not a cable story.
- **ignore** — counted by the hardware, meaningless here. `checksum_errs` is the example: a
  provably clean port carries 15,973 of them (measured here).

The flow-control counters (`xon_*`, `xoff_*`) are simply not in the map. They say the link is busy
enough to ask the other end to pause, which is neither damage nor a fault worth a line on a page.

### The same appliance has both kinds of port

This is the normal case, not an edge case. The reference machine has twenty physical ports:

- `ix0`, `ix1` — 10G SFP+, full per-cause counters **and** full transceiver telemetry.
- `igb0`–`igb15` — copper, full per-cause counters, no transceiver anything (there is none).
- `igb16`, `igb17` — **1G SFP cages driven by `igb`**: physically optical, with a module seated,
  and still no transceiver data whatsoever, because the driver implements no way to read it
  (measured here, and confirmed in the driver source).

So on one page you will see optics boxes on two ports, no optics box on the other eighteen, and
two of those eighteen will be ports you can see a fibre plugged into. That is expected. The
verdict for those two cages is built from counters and link state, exactly as it is for copper,
and it is just as capable of catching a bad fibre — the fault described above was caught that way.

## The page

Screenshots are not included yet, so here it is in words.

**Interfaces → Link Health** lists every physical port, in chassis order, grouped by bay — so on
the reference machine the eight ports of the FleXi module come first under "FleXi module, bay A",
then "faceplate", then "faceplate, 1G SFP" for the two cages, then "faceplate, 10G SFP+". The bay
names are whatever `chassis.json` says for your appliance; those four are what the shipped XG330
entry says, and the Sophos XGS 3300 entry beside it names the twelve ports of the OCTEON TX
coprocessor the way the panel does - `F1` and `F2` for the two 10G cages on the coprocessor,
`Port1` to `Port8` for the copper behind the switch chip, `F3` and `F4` for the switch's cages -
matched port for port against a hand-made assignment on that machine. Each port shows its
chassis label (`PortA3`), the friendly name it has in the firewall's configuration
(`LAN_Port9_SFP_1G`), and the interface name (`igb2`), because you need all three to talk about
the same port with a switch on the other side.

Each port carries its verdict as a short coloured state with a sentence under it, in words rather
than numbers first: "3.8% of received frames failed CRC" is the headline, the ppm figure is the
detail. Ports whose state has just changed are the ones you want to see, and `idle` ports are
visibly neither good nor bad.

Opening a port shows what that port actually has, and nothing it does not:

- the link line — media, duplex, negotiated speed, the fastest speed the PHY advertises, and
  whether that is a downshift;
- the window — frames in and out, errors in and out, and the error rate in ppm;
- the per-cause counters, if the driver has them;
- the transceiver, if the driver can read it: type, vendor, part number, serial number, date, and
  then temperature, voltage, receive power, transmit bias, and transmit power on the modules that
  report it — the Finisar module in the reference machine reports bias but no transmit power
  (measured here), which is ordinary and not a fault;
- the link's changes over the last hour, each loss and each return with its time;
- which neighbours are reachable through that port. For a port in a bridge they are taken from the
  bridge's MAC address table rather than from the ARP table — on a bridged firewall every host
  appears to be "on bridge0", and the per-port truth lives only in the bridge table (measured here).
  For any other port they are those the ARP table has on it, or on a VLAN of it. A port that leads
  out shows nobody, for the machine there is the provider's: one with the default route or an
  upstream gateway, and one that is given its address by DHCP or PPPoE;
- a **test now** button, for ports too quiet to judge, and an **identify** button that blinks the
  socket so you can read the label printed beside it.

There is also a dashboard widget: the same verdicts in one compact list, under a strip of the
front panel — one small block per socket, in layout order, coloured the same way the list below it
is. The strip costs the widget one line of height and one extra read when the dashboard is opened;
a layout does not change while a firewall is running, so it is read once and kept. On an appliance
with no layout there is simply no strip, and nothing says so.

The GUI on the reference machine is used in **Arabic, right to left**. Nothing on the page is
positioned with a hard-coded left offset, and every visible string goes through the framework's
translation function, so the existing translation pipeline carries it like any other page.

## The front panel, and why it is drawn rather than photographed

The page draws the front of the appliance from its layout: how many sockets, in what order, in
which bay, and what is printed beside each one. It comes out as inline SVG generated at render
time — a few kilobytes of markup, no image files, nothing to ship and nothing to license. Each
socket is coloured with its verdict and carries its printed label, so "PortA3 is failing" is a
place on the box rather than a line in a table.

The reason it is a drawing takes two sentences. A vendor's photograph or product render is that
vendor's copyrighted work and a plugin under a BSD licence cannot redistribute it, and the one
bulk source that looks like an answer — the NetBox device-type library — puts a CC0 label over
images that are plainly vendor marketing art, complete with the vendors' logos, records no
provenance for any of them, and has no entry for this appliance in any case. How many sockets a
device has, in what order, in which bay, and what is printed beside them are facts, and facts are
not owned — so the panel is drawn from those, never traced from an image, and never given a logo.

The drawing is **not mirrored** in the Arabic layout, and that is deliberate rather than an
oversight. An inline SVG's geometry does not turn with the page — a rectangle at x=0 stays against
the same edge — while text anchors do, which is measured rather than assumed; so the drawing pins
its own direction, every label is centred, only the block's placement on the page follows the
language, and the whole thing is captioned "as you face the front of the appliance". The metal
does not mirror when you change the GUI language, so neither does the picture of it.

That raises the fair question: if you drew it, how do you know it is right? You do not, and the
plugin does not pretend otherwise. A layout nobody has checked against the metal says so on the
page, in those words, and stays that way until somebody checks it. The check is one button.

### Identify: making a socket blink

Every port whose driver offers it gets an **identify** button. Press it and that socket's own LED
blinks slowly — half a second lit, half a second dark, which cannot be mistaken for traffic — for
30 seconds by default and 300 at most, and you can stop it early. Three things make this the right
mechanism, all three verified on the reference machine:

- **It touches nothing that carries traffic.** The link does not drop and a transfer in progress
  keeps going. It drives the NIC's identification LED through the controller's own LED register,
  by way of `led(4)`, and nothing about the interface changes.
- **It works on a port with no cable in it** — which is exactly the port whose name you want,
  because you are about to plug something into it.
- **The LED is always handed back.** Writing `0` to the node returns it to the driver, and that
  write happens whether the blink finished, was stopped, or failed, so nothing is left blinking to
  lie to the next person who walks in.

One port blinks at a time, enforced by a lock: two blinking sockets would defeat the whole point.
Asking for a second one while the first is running is answered with "busy", not with a queue.

This is also the honest answer to "which socket is `igb10`?". Nothing in the firmware carries the
silk-screen names — SMBIOS type 41, the one table that could, lists the onboard video and a single
onboard LAN on this appliance and none of its twenty ports (measured here) — so every table of
printed names, including the one shipped here, is a claim until somebody looks at the metal. This
turns looking into one button, and a confirmed layout is one somebody has watched blink.

`led(4)` support is a driver property, not a plugin one: `em`, `igb`, `igc` and `ix` register a
node per port, and on the reference machine all twenty ports have one (measured here). Other
drivers have not been tested and may register nothing, in which case those ports simply have no
button — `ls /dev/led` on your own firewall is the whole answer, and
[docs/limits.md](docs/limits.md) says what to make of it.

## The load test

A port with no traffic yields no error rate, so the page offers "test now". It floods ICMP at a
neighbour of your choosing with jumbo payloads and then diffs the counters — the same method that
proved both the fault and the fix on the reference machine (measured here).

What it counts against the cable is what the verdict counts, the frames that arrived broken. Those
the firewall had no room for during the flood are not among them. Where nobody answered at all,
nothing was measured, and the test says that and calls no cable clean.

On a front port of a Sophos XGS the counters are read anew before the flood and once more after it,
which takes some seconds longer. A port whose broken frames nothing counts is not flooded at all, and
the page says why.

It is deliberately fenced in: one test at a time on the whole firewall, enforced by a lock the
worker holds; a hard cap on both the packet count and the duration (20,000 packets and 180
seconds by default, with an 8,972-byte payload where the MTU allows a jumbo frame and 1,472 bytes
where it does not); and the target has to be at the end of that port's own cable, seen behind it or
reached through it with no router between, so a typo cannot aim it at the internet. A port that
leads out to a provider offers nobody: to test its cable, write the address of the machine at its
other end under *Test neighbour* on the **Settings** tab. The
GUI says plainly, before you press it, that the test saturates the link while it runs. Do not
start one on a link carrying something you care about.

## Alerts

Mail goes out directly over SMTP, reusing the mail settings already configured for Monit — the
same approach os-netreport, another plugin of the family, uses and which is proven on this machine (measured here). Monit
itself is not the transport: its alerts are plain text truncated at 512 bytes, on a 120-second
cycle, with no per-port cooldown. A `check program` script ships for people who want Monit to
watch as well; it is **off by default**, because running both mails every fault twice.

What keeps the mailbox usable:

- only `warn` and `fail` are mailed at all — a dark port, a disabled port, an `idle` and an `unknown`
  one are shown on the page and never put in your inbox;
- a fault has to persist for **two consecutive windows** before it alerts, so one noisy minute is
  not a mail. A port that gathers its frames for longer than a minute has an error rate only now and
  then, so there it takes two rates in a row: 2,000 frames, which are 7 minutes at 300 frames a
  minute and an hour and 40 minutes at 20. Broken frames must have come in five of those minutes, or
  in each of them, so a stray frame or two in a thousand are not a mail either. On the front ports of a
  Sophos XGS a window is one reading of their counters, five minutes, and it takes two readings in a row;
- **one mail per port per cooldown** (6 hours by default) for as long as the fault is there, except
  that a port getting worse — `warn` to `fail` — is mailed immediately rather than waiting the
  cooldown out. A port too quiet to be judged at every look is mailed about once;
- a **recovery mail** when a port is clean again. When it goes so quiet that it can no longer be
  judged, or its cable is pulled, or it is switched off, or its broken frames are no longer counted,
  one mail after an hour of that gives this
  as the reason instead, because the fault you were told about is no longer being measured and
  nobody found the port clean. A port that keeps losing its link has not recovered while the link is
  away again;
- a fault that **comes and goes** is mailed again when it is back, and from then on its end is told
  only after a whole cooldown without it, so a cable at the edge is a mail every six hours and not
  one at each turn;
- the **first window after a reboot only establishes the baseline**: it never alerts, and it ends no fault. A reboot is
  detected from `kern.boottime`, so counters that climb past their previous values after a restart
  do not look like an error storm.

A mail the server does not take, or that finds no server, is **tried again** after 5, 10, 20 and 40
minutes and then once an hour, for as long as there is something to say, and the system log says so
each time. Where the server was given the message and never answered, the log says that and the mail
is not sent a second time, since the server may have it.

The mail carries the chassis label, the configured name and the interface name of every port it
mentions, and the hosts reachable behind it, so it can be acted on from a phone without opening
the GUI. When the firewall's language is a right-to-left one — Arabic here — the message is laid
out right to left as well, because a mail that reads backwards is a mail nobody reads.

## Installation

The plugin is not in the OPNsense plugin repository yet, so there is no
`pkg install os-linkhealth`. Install one of its signed
[releases](https://github.com/AbdelmonemAwad/os-linkhealth/releases):

- **From XGS: Updates**, where [os-xgs-npu](https://github.com/AbdelmonemAwad/os-xgs-npu) is
  installed: its *Plugins* tab lists the plugin with its latest release, and **Install** takes that
  release only as signed with the project's release key, and runs the installer it carries.
- **By hand**, anywhere else: take three files of the latest release -
  `os-linkhealth-<tag>.tar.gz`, `release.json` and `release.json.sig` - and the release key's
  public half, `xgs-release-key-13ed7f86.pub`, from this repository's
  `src/opnsense/scripts/linkhealth/release-keys/` (its fingerprint is on
  [Is your copy official?](https://npuforge.org/official/#signed-releases)). In the folder that
  holds them, as root:

  ```sh
  openssl pkeyutl -verify -pubin -inkey xgs-release-key-13ed7f86.pub -rawin -in release.json -sigfile release.json.sig
  sha256 os-linkhealth-<tag>.tar.gz
  tar -xzf os-linkhealth-<tag>.tar.gz -C /root
  sh /root/os-linkhealth-<tag>/install/install.sh
  ```

  Run the last two lines only when OpenSSL answers "Signature Verified Successfully" and `sha256`
  prints the digest that `release.json` gives as `sha256` - the checks an update makes.
- **From the release's package**, `os-linkhealth-<version>.pkg`, with `pkg add`. The release
  key does not sign the package; GitHub signs it as a file of the release, and
  `gh release verify-asset <tag> os-linkhealth-<version>.pkg -R AbdelmonemAwad/os-linkhealth`
  checks it.

Then open **Interfaces → Link Health** - **XGS → Link Health** when os-xgs-npu is installed.
Give it two minutes before you judge the
page: the first run only records a baseline, and a verdict needs a window to compare
against.

### Building from main (development, unsigned)

`main` is not a release, and nothing signs it. To try it, build a package from it - on the firewall,
in one command. Building needs no root and installs nothing.

```sh
fetch -o /tmp/linkhealth.tar.gz https://github.com/AbdelmonemAwad/os-linkhealth/archive/refs/heads/main.tar.gz
tar -xzf /tmp/linkhealth.tar.gz -C /tmp
cd /tmp/os-linkhealth-main
sh tools/make-package.sh -o /tmp -c net
```

It tells you where it put the package, its digest, and which commit it came from:

```
/tmp/os-linkhealth-1.0.pkg
SHA256 934f12c1a38c369456faaa1286d4c801bb9daa122ea3df965bf31f78ffc794a6
commit 9fe6fdbcd
built on OPNsense 26.7 amd64
```

The digest is of the file you just built. Two builds of the same commit do not
produce the same digest unless the commit date is passed in, because otherwise every
file in the archive carries its own mtime:

```sh
SOURCE_DATE_EPOCH=$(git log -1 --format=%ct) sh tools/make-package.sh -o /tmp
```

Read it before you install it. Nothing about a package file makes it trustworthy, and both of
these questions are answered out of the file itself, without touching the machine:

```sh
pkg info -F  /tmp/os-linkhealth-*.pkg      # version, licence, dependencies, description
pkg info -lF /tmp/os-linkhealth-*.pkg      # every file it will write, and it writes no others
```

Then, as root:

```sh
pkg add /tmp/os-linkhealth-*.pkg
```

A newer version goes on over an installed one with `pkg add -f`. Settings in `config.xml` and
state under `/var/db` survive, because pkg replaces only the files the package owns.

<details>
<summary>Installing by hand instead, with no package</summary>

`install/install.sh` does the same work and is what existed before there was a package:

```sh
fetch -o /tmp/linkhealth.tar.gz https://github.com/AbdelmonemAwad/os-linkhealth/archive/refs/heads/main.tar.gz
tar -xzf /tmp/linkhealth.tar.gz -C /root
sh /root/os-linkhealth-main/install/install.sh
```

The difference is only in the bookkeeping: pkg does not know the files are there, so
`opnsense-version -c os-linkhealth` answers *not installed* on a machine where the plugin is
running, and removal is `install/uninstall.sh` rather than `pkg delete`.

</details>

### Removing it

```sh
pkg delete os-linkhealth
```

That is for the package. Installed by its installer - from XGS: Updates or by hand - it is removed by
the `install/uninstall.sh` in the tree of the release installed, unpacked as above:
`sh /root/os-linkhealth-<tag>/install/uninstall.sh`.

Settings stay in `config.xml` and the counter baseline in `/var/db/linkhealth`, so a
reinstall picks up where it left off. Since 2026-10-22 this plugin merges nothing into the
catalogues: its Arabic, the page's and the mail's, is in
[opnsense-arabic](https://github.com/AbdelmonemAwad/opnsense-arabic)'s catalogue with the rest of
the GUI, so the page and the alerts are in Arabic where that plugin is installed.

### What a package outside the OPNsense repository does not get

It is not upgraded by **System → Firmware → Updates**, because that only offers what the
OPNsense repository carries, and this is not in it. A firmware update does not remove it —
the files are pkg's, and OPNsense does not delete packages it did not install — but it will
not be updated either. Build a new package from a newer tag and `pkg add -f` it.

## How it works

- `src/opnsense/scripts/linkhealth/` holds the collector, the verdict engine, the alerting and the
  load test. Cron runs the collector every minute from `/usr/local/etc/cron.d/linkhealth`; all the
  scheduling logic lives in the script. A run that takes longer than its minute keeps the next one
  out, by a lock, so no two of them compare with the same counters.
- The whole sweep is three calls for the ports themselves: `ifconfig -vm` for link, media ladder,
  description, driver name and the SFP block; one `sysctl dev.<tree>` per driver tree that is
  actually present, for the counters; and `netstat -i -b -n -W` for the aggregates. A few more tell
  what sits behind a port: `ifconfig <bridge> addr` reads the bridge's MAC table, `arp -an` who was
  met on a port of its own, and `route -n get default` which port leads out.
  `-v` and `-m` are disjoint — `-v` prints the SFP block but no media ladder, `-m`
  prints the ladder but no SFP block — so both are needed (measured here). Where `ifconfig` or
  `netstat` gives no answer, the last reading stays as it is, with its time, and the system log says
  so.
- A frame that arrives broken at a front port of a Sophos XGS never reaches the host. What the switch chip
  and the coprocessor's MACs counted there is read from `/var/db/os-xgs-npu/portstats.json`, which
  os-xgs-npu writes every five minutes on the XGS 2100 to 3300, and takes the place of the driver's two
  numbers. Between two readings the last window stands and counts as one look; a reading older than 15
  minutes is not used.
- The aggregates are read from netstat's text output rather than from `--libxo json`, and the
  reason is narrow enough to be worth stating exactly: add `-d` and the JSON object for an
  interface carries the key `dropped-packets` **twice** — once for input drops and once for
  output — and a standard JSON parser keeps only the last of them without a word (measured here;
  without `-d` the JSON parses cleanly). Text output has no such trap and has not changed shape in
  years.
- It is cheap. `ifconfig -vm` over 20 ports takes about 0.4 s, the sysctl sweep of both driver
  trees well under a tenth of a second, and a run every minute costs about 0.64% of one core on an
  i5-6500 (measured here).
- Everything any consumer reads — the GUI, the widget, the alerting, the exporter — comes from
  `/var/db/linkhealth/status.json` (root:wheel, 0640) and from nothing else. The API serves that
  file verbatim. Beside it, `baseline.json` holds the previous counters, the transceivers and the
  boot time, `alerts.json` what the last looks found on each port, what was mailed about it and when,
  and when a mail that did not go out is tried again, and `history.json` a rolling two days of error
  rate and link speed, one sample every five minutes.
- Writes are throttled on purpose. `status.json` is a few kilobytes and is rewritten each cycle;
  `history.json` is appended at most every five minutes, and never grows, because it keeps the
  last 576 samples and drops the rest. The reference machine's SSD has 31% of its write endurance
  already consumed (measured here), and a monitoring plugin has no business writing megabytes a
  day.
- If `/var/tmp/node_exporter/` exists, `linkhealth.prom` is written there each cycle (temp file
  then rename), exporting **cumulative** counters the way Prometheus wants them — a rate belongs
  to the page and to the mail, a counter belongs to the scraper. That directory is the default
  `node_exporter_textfile_dir` of the `os-node_exporter` plugin and it creates the directory
  itself when the service starts, so nothing is exported until you actually run node_exporter
  (measured here). The file is taken away when the export or the plugin is switched off, so no old
  numbers are served. A port whose broken frames nothing counts has no error lines in it, and one whose
  first window has not ended has no error rate, for a 0 would say that none came.
- Neighbour identity is left to `os-lldpd` if it is installed; this plugin does not implement LLDP.
  Long-term graphing is left to whatever already collects it. This plugin owns the verdict, not
  the time series.

## Port labels, and adding your appliance

The chassis is identified from `kenv smbios.planar.{maker,product,version}`, falling back to the
`smbios.system.*` field where the board left the planar one empty — on the reference machine both
blocks say `Sophos` / `XG` / `330r2` (measured here) — and the labels come from the `models`
object in `chassis.json`.

The entries describe **groups of ports per bay**, never a flat list, because module bays enumerate
before the faceplate: on the XG330 the FleXi module takes `igb0`–`igb7` while the port printed
`Port1` on the faceplate is `igb8` (measured here).

Unknown hardware falls back to the interface name and still works — you lose the printed labels,
nothing else — and any single port can be renamed by hand in the GUI.

### Every Sophos XGS model, and every FleXi module

The XGS range is in both files whole: **every model, 40 with the Wi-Fi ones** — the desktops from the
XGS 87 to the 138, the 1U and 2U models from the XGS 2100 to the 8500 — **36 of them drawn**, and
**14 FleXi modules**, from 8 x 1G copper to 2 x 40G QSFP. Which models there are is
[os-xgs-npu](https://github.com/AbdelmonemAwad/os-xgs-npu)'s table of them; what each one's ports are
is not typed in: `tools/gen-xgs-hardware.py` writes them from the vendor's own board support files
(`xgs-bsp/data` in its GPL release), which name every port as it is printed, its kind of socket and
its speed, and the expansion bays each board has. A model of the two families os-xgs-npu drives is
matched on the assembly number in its board's own serial (`AMDA0202-0001` is an XGS 2100); every
other model on what the vendor's own installer picks it by, the system product `XGS` and the system
version (`4500r3` is an XGS 4500, `118Wr1` an XGS 118w). The XGS 4380, 4580, 5510 and 6510 are named
and not drawn: no board file describes their board. Generated entries say so (`"generated"`,
`"verified": false`); the XGS 3300, the XGS 136 and the XG330, which were checked socket by socket on
the machine, keep their hand-made entries, and the generator never touches them.

Until 2026-12-02 the entries were one a board file and named by its first line: an "XGS 4310" that
no list of the vendor's models has, the XGS 2380 and 3180 in one entry and the XGS 7500 and 8500 in
another, where a class letter tells them apart.

A board draws a row per kind of socket and speed and **one row per expansion bay**, which is filled
at run time from what is fitted: on an XGS appliance running
[os-xgs-npu](https://github.com/AbdelmonemAwad/os-xgs-npu), the coprocessor's own board file names
the fitted module and its ports at boot, and the collector reads that from
`/var/db/os-xgs-npu/ports.json` and names each module port by its address — `A1` to `A4` for a
4 x 10G module in bay A. Measured on an XGS 3300 with that module: the bay drawn "4x10GBaseSR
(SFP+)", its four cages joined to `oxp12`–`oxp15`. A bay with nothing in it says so; a module the
table does not describe still shows the ports the coprocessor reported.

A board's ports get their printed names only where a driver presents them — today the XGS 2100 to
3300 and the ARMADA desktops, the XGS 87 to 138, through os-xgs-npu. Every other board is drawn and
named, and its sockets read "absent" until something presents them. The XGS 87 is drawn from the
back, where its sockets are, from photographs of one; that drawing is not yet confirmed.

If your appliance is not in the file, adding it is one JSON block and that is the entire
contribution path. A second, optional block in `faceplates.json` says how the sockets are arranged
on the front, which is what the drawn panel needs; a machine with labels and no layout is a
perfectly good contribution, and gets the list without the picture. Both are written up in
**[docs/contributing-chassis.md](docs/contributing-chassis.md)**, with the XG330 entries as the
worked example — including what to say about how much of it you confirmed by watching a socket
blink, which is the part that decides whether the page presents your layout as checked or as a
claim.

## Known limitations

The full list, with the reasoning, is in **[docs/limits.md](docs/limits.md)**. It is worth five
minutes before filing a bug: most of what people expect from a "cable tester" cannot be done from
FreeBSD at all, and the file says exactly which parts and why.

One more that belongs here rather than there: all of the measurements behind the thresholds come
from a single appliance with `igb` and `ix` ports. The counter maps for every other driver are
written from the driver sources and have not been run against real hardware. If you have one of
them, I would like to hear what the page shows.

## In the XGS image

[xgs-image-builder](https://github.com/AbdelmonemAwad/xgs-image-builder) builds an OPNsense image
for Sophos XGS appliances with this repository in it, installed at the image's first boot. It holds
no copy of this repository: every build takes `main` as it is that day, so a change merged here is
in the next image without anything being done there. What the image calls here - `install/install.sh` - is checked
from that side every day, so moving or renaming one of them is caught there; keep them where they are.

## Updates

An installed copy is updated to this repository's **releases** by hand: from **XGS: Updates**, its *Plugins*
tab ([os-xgs-npu](https://github.com/AbdelmonemAwad/os-xgs-npu)), or with `/usr/local/opnsense/scripts/linkhealth/self-update.py`.
Nothing is installed on its own since 2026-10-20: an update runs when the appliance's owner starts it. It reads the
latest release's signed manifest and, when the release is ahead of what is installed, downloads the archive the
manifest names and runs the `install/install.sh` it carries - the same script a hand install runs. A change merged
on `main` reaches installed firewalls when it is released, not before; with no release published, nothing changes.

- **Signed releases** (since 2026-11-07). A release is installed only as signed with the project's release key. It carries
  `os-linkhealth-<tag>.tar.gz`, the tag's tree made by `git archive`; `release.json`, the manifest - the tag, its
  commit and date, the archive's SHA-256 and size; and `release.json.sig`, the manifest's Ed25519 signature, made by
  the project's private signing repository, never by this repository's CI. The public keys are installed in
  `/usr/local/opnsense/scripts/linkhealth/release-keys/`. A release whose signature does not verify with one of them,
  or whose archive is not the one signed, is not installed, and a release not signed is not offered. GitHub's API
  and npuforge.org's copy of it no longer choose what is installed, and the tag's commit is confirmed with GitHub
  before the download. A release is made a draft by `release.yml` and published only once it is signed.
- **Only forward.** What is installed is recorded in `/usr/local/share/os-linkhealth/installed.json` by
  the installer - the commit, from a git checkout or from the `.source-commit` stamp that an
  xgs-image-builder image or an update leaves in the tree. A firewall running something newer than
  the release - by the date signed - is not taken back; an install from before the stamp existed takes the latest release
  once.
- **What happened** is in the system log as `self-update`, in
  `/usr/local/share/os-linkhealth/update.json`, and the installer's output in `update.log` beside it.
- `/usr/local/opnsense/scripts/linkhealth/self-update.py check` says what it would do and changes nothing.

Tested by `tools/test-self-update.py`, which the checks run - releases made and signed in the test with
throwaway keys: what is taken and refused, and what an update installs - and on an XGS 3300 through the
*Plugins* tab, with seven other plugins: [the plugins' signed releases, measured](https://github.com/AbdelmonemAwad/os-xgs-npu/blob/main/docs/measurements/signed-plugin-releases-2026-11-07.md).
How a release is laid down is tested by `tools/test-copy-files.py`: each file whole, by a rename, and none of
them where the disk has no room for all; and what the package's removal takes of a release installed over it.

<!-- selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json -->

## Self-check

At boot, after every update of OPNsense and after every install or update of the plugin, Link Health looks at
what it relies on in OPNsense as it is on this firewall now: the files, classes, methods, configd actions and
templates its `contract.json` names, and what its own checks read (`configctl linkhealth selfcheck` runs it by
hand). Where something of a part no longer holds, that part alone is switched off - the rest of the plugin
and the traffic go on - and OPNsense's status, the bell in its header, names it, where it is in use, until a
later check passes again: within the hour, at the next boot or after the next update. Each part in use that is
switched off is an error line in the system log under `linkhealth`, which os-xgs-npu's problem reporter sends,
keeps or leaves as its owner chose.

| Part | Switched off | What it looks at |
|---|---|---|
| Alert mails | No alert, recovery or test mail is sent. The sweeps, the verdicts, the page and the node_exporter file go on. Back on, a port still in fault is mailed, and the recovery of one whose fault was mailed before; one that failed and recovered in between is not. | OPNsense's Monit settings, whose mail server, port, encryption and login the mail goes out with, still where and as the alerts read them: Monit's model at OPNsense/monit, its general section with the mailserver, port, username, password and ssl fields, ssl a yes or no. |

What cannot be looked at for a while - a library of PHP's or Python's left out in the middle of an
update, the firewall short of memory or room - is no failure: every part stays as it is, on or off,
a line in the system log says so, and the next hour looks again. What still fails after three hours of that,
with the library still left out, has failed.

The self-checks of all the plugins installed look one after another, so that they do not load the firewall
together; one that has waited half an hour for its turn looks all the same. The record of the
last one is `/var/db/os-linkhealth/selfcheck.json`. It cannot see what no file and no command shows: how OPNsense
behaves with real traffic.

<!-- selfcheck: end -->

## License

BSD 2-Clause, the same as OPNsense, and the same header as the rest of my plugins.
