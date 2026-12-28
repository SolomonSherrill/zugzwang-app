/** DESIGN-1 D: the count-pulse idea's page (harness/design1PulseRec.ts records it): the real Sidebar, its counts raised by buttons. */
import { mount } from 'svelte'
import '../src/lib/styles/fonts.css'
import '../src/lib/styles/tokens.css'
import '../src/app.css'
import Design1Pulse from './Design1Pulse.svelte'

mount(Design1Pulse, { target: document.getElementById('app')! })
