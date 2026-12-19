<?php

/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
 * Origin: os-linkhealth (https://github.com/AbdelmonemAwad/os-linkhealth). These lines bind every
 * copy of this file and every work made from it or from any part of it, whole or in excerpt: a
 * port, a translation into any human or programming language, a rewording, a restructuring or a
 * rewrite, and anything an automated system - a machine-learning model, a code or text generator -
 * produces with this file or any part of it as its input. Each such work keeps these lines and the
 * BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
 * rewording these lines, or presenting such a work without them, infringes the author's copyright.
 * All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without
 * modification, are permitted provided that the following conditions are met:
 *
 * 1. Redistributions of source code must retain the above copyright notice,
 *    this list of conditions and the following disclaimer.
 *
 * 2. Redistributions in binary form must reproduce the above copyright
 *    notice, this list of conditions and the following disclaimer in the
 *    documentation and/or other materials provided with the distribution.
 *
 * THIS SOFTWARE IS PROVIDED ``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES,
 * INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY
 * AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
 * AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY,
 * OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
 * SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
 * INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
 * CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
 * ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
 * POSSIBILITY OF SUCH DAMAGE.
 */

namespace OPNsense\LinkHealth\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

class SettingsController extends ApiMutableModelControllerBase
{
    protected static $internalModelName = 'linkhealth';
    protected static $internalModelClass = '\OPNsense\LinkHealth\LinkHealth';

    public function searchPortAction()
    {
        return $this->searchBase(
            'ports.port',
            ['enabled', 'interface', 'label', 'neighbour'],
            'interface'
        );
    }

    public function getPortAction($uuid = null)
    {
        return $this->getBase('port', 'ports.port', $uuid);
    }

    public function addPortAction()
    {
        return $this->addBase('port', 'ports.port');
    }

    public function setPortAction($uuid)
    {
        return $this->setBase('port', 'ports.port', $uuid);
    }

    public function delPortAction($uuid)
    {
        return $this->delBase('ports.port', $uuid);
    }

    public function togglePortAction($uuid, $enabled = null)
    {
        return $this->toggleBase('ports.port', $uuid, $enabled);
    }
}
