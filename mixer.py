"""Mixer stereo continuo. La GUI pubblica le regolazioni, il lettore possiede lo stato dei filtri."""
from collections import deque
from dataclasses import dataclass, field

import numpy as np
from dsp import Processor, tail


@dataclass(frozen=True)
class Monitor:
    lane: int
    values: dict
    solo: bool = False
    bypass: bool = False
    samples: deque = field(default_factory=lambda: deque(maxlen=8),compare=False)


def duration(tracks, monitor=None):
    total = 0
    for t in tracks:
        values = monitor.values if monitor and t.lane==monitor.lane else t.fx
        extra = tail(values) if values and not t.clip_mute else 0
        total = max(total,t.start+t.length+extra)
    return total


def input_block(project, group, start, count):
    """Somma prima dell'inserto. I silenzi fra le regioni lasciano sfumare le code."""
    block = np.zeros((count,2),dtype="f")
    for t in group:
        if t.clip_mute:
            continue
        first = max(t.start,start)
        last = min(t.start+t.length,start+count)
        if first>=last:
            continue
        offset = first-t.start+t.trim
        data = project.audio[t.source][offset:offset+last-first]
        if t.fade_in or t.fade_out:
            positions = np.arange(first-t.start,last-t.start)
            envelope = np.ones(len(data),dtype="f")
            if t.fade_in:
                envelope *= np.minimum(1,positions/t.fade_in)
            if t.fade_out:
                envelope *= np.minimum(1,(t.length-1-positions)/t.fade_out)
            data = data*envelope[:,None]
        if t.clip_gain:
            data = data*10**(t.clip_gain/20)
        block[first-start:last-start] += data
    return block


def loop_input(project, group, start, count, loop):
    """Ripete solo l'ingresso, così i filtri ricevono un blocco continuo anche al ritorno."""
    if not loop or start+count <= loop[1]:
        return input_block(project,group,start,count)
    a,b = loop
    width = b-a
    if count >= width:
        # Anche un intervallo di un solo campione richiede una sola lettura.
        cycle = input_block(project,group,a,width)
        return cycle[(np.arange(count)+start-a)%width]
    first = b-start
    return np.concatenate((input_block(project,group,start,first),
                           input_block(project,group,a,count-first)))


def ramp(previous, target, count):
    n = min(count,256)
    values = np.empty((count,1),dtype="f")
    values[:n,0] = np.linspace(previous,target,n,dtype="f")
    values[n:] = target
    return values


class Mixer:
    def __init__(self):
        self.cursor = None
        self.processors = {}
        self.gains = {}
        self.bypassed = {}
        self.isolate = None

    def render(self, project, start, count, isolate=None, monitor=None, loop=None):
        if loop is not None:
            a,b = loop
            if not 0 <= a < b:
                raise ValueError("Intervallo di loop non valido")
            if not a <= start < b:
                start = a
        groups = project.lanes()
        if isolate is not None and not 1<=isolate<=len(groups):
            raise ValueError("Traccia non valida")
        if self.cursor!=start or isolate!=self.isolate:
            for proc in self.processors.values():
                proc.reset()
            self.gains.clear()
            self.bypassed.clear()
        self.isolate = isolate
        self.cursor = start+count if loop is None else a+(start-a+count)%(b-a)
        output = np.zeros((count,2),dtype="f")
        solo = any(g[0].solo for g in groups)
        for i,group in enumerate(groups,1):
            t = group[0]
            key = t.lane
            selected = monitor is not None and monitor.lane==key
            if isolate is not None:
                if i!=isolate:
                    continue
                audible = True
            elif monitor and monitor.solo:
                audible = selected
            else:
                audible = not t.mute and (not solo or t.solo)
            gain = 10**(t.gain/20) if audible else 0
            previous = self.gains.get(key,gain)
            self.gains[key] = gain
            fx = monitor.values if selected else t.fx
            if not (selected or gain or previous or fx or key in self.processors):
                continue
            block = loop_input(project,group,start,count,loop)
            bypass = bool(selected and monitor.bypass)
            old = self.bypassed.get(key,bypass)
            self.bypassed[key] = bypass
            if fx or selected or key in self.processors:
                if key not in self.processors:
                    self.processors[key] = Processor()
                dry = block.copy() if selected or old else None
                self.processors[key].run(block,fx)
                if selected:
                    monitor.samples.append((dry,block.copy()))
                if old!=bypass:
                    amount = ramp(float(old),float(bypass),count)
                    block *= 1-amount
                    block += dry*amount
                elif bypass:
                    block = dry
            if previous!=gain:
                block *= ramp(previous,gain,count)
            else:
                block *= gain
            if t.pan:
                block[:,0] *= min(1,1-t.pan)
                block[:,1] *= min(1,1+t.pan)
            output += block
        return output
