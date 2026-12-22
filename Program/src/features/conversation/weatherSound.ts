// Rain, wind and thunder made on the spot with Web Audio from one stretch of noise; no recorded sounds ship with the app.
import type { Heard } from './weather'

const FADE = 3 // Seconds in, and out on leaving.
const LOUDNESS = 0.09 // Under anything else playing: a room's worth of weather, not a soundtrack.
// The wall takes most of it away by itself, so what is left is raised a little: still under half as loud as outside.
const THROUGH_A_WALL = { loudness: 1.3, cutoff: 900 }
const THUNDER_EVERY = [45, 120] // Seconds between two rumbles, picked at random.
export const QUIET_AFTER_TYPING = 6000 // No thunder until this long (ms) after the last key.

/** Whether they are in the middle of writing, when thunder waits. */
export function typing(lastKey: number, now: number): boolean {
  return now - lastKey < QUIET_AFTER_TYPING
}

function noise(context: AudioContext): AudioBuffer {
  const buffer = context.createBuffer(1, context.sampleRate * 7, context.sampleRate)
  const samples = buffer.getChannelData(0)
  for (let index = 0; index < samples.length; index += 1) samples[index] = Math.random() * 2 - 1
  return buffer
}

function filter(context: AudioContext, type: BiquadFilterType, frequency: number, q = 0.7): BiquadFilterNode {
  const node = context.createBiquadFilter()
  node.type = type
  node.frequency.value = frequency
  node.Q.value = q
  return node
}

function gain(context: AudioContext, value: number): GainNode {
  const node = context.createGain()
  node.gain.value = value
  return node
}

function loop(context: AudioContext, buffer: AudioBuffer, rate: number): AudioBufferSourceNode {
  const source = context.createBufferSource()
  source.buffer = buffer
  source.loop = true
  source.playbackRate.value = rate
  source.start()
  return source
}

/** Rain is a high hiss over a low patter. */
function rain(context: AudioContext, buffer: AudioBuffer, amount: number, out: AudioNode) {
  loop(context, buffer, 1).connect(filter(context, 'highpass', 1200)).connect(filter(context, 'lowpass', 7000)).connect(gain(context, amount * 0.55)).connect(out)
  loop(context, buffer, 0.61).connect(filter(context, 'bandpass', 420)).connect(gain(context, amount * 0.5)).connect(out)
}

/** Wind is low noise whose pitch and strength come and go, slowly and out of step. */
function wind(context: AudioContext, buffer: AudioBuffer, amount: number, out: AudioNode) {
  const tone = filter(context, 'bandpass', 320, 1.4)
  const strength = gain(context, amount * 2)
  const sway = (rate: number, depth: number, param: AudioParam) => {
    const wave = context.createOscillator()
    wave.frequency.value = rate
    wave.connect(gain(context, depth)).connect(param)
    wave.start()
  }
  sway(0.07, 130, tone.frequency)
  sway(0.11, amount * 0.9, strength.gain)
  loop(context, buffer, 0.83).connect(tone).connect(strength).connect(out)
}

/** A far-off rumble: it swells rather than cracks, and rolls away over several seconds. */
function rumble(context: AudioContext, buffer: AudioBuffer, out: AudioNode) {
  const at = context.currentTime
  const source = context.createBufferSource()
  source.buffer = buffer
  source.playbackRate.value = 0.3
  const level = gain(context, 0)
  level.gain.setValueAtTime(0, at)
  level.gain.linearRampToValueAtTime(4.5, at + 0.9)
  level.gain.linearRampToValueAtTime(2, at + 2)
  level.gain.linearRampToValueAtTime(3, at + 2.8)
  level.gain.linearRampToValueAtTime(0, at + 7)
  source.connect(filter(context, 'lowpass', 180)).connect(level).connect(out)
  source.start(at)
  source.stop(at + 7.1)
}

/**
 * Starts the weather's sound and gives back the way to end it: in over three seconds, out over three. It holds still
 * while the tab is hidden. A browser that wants a click first starts it at the next click or key.
 */
export function playWeather(heard: Heard): () => void {
  let context: AudioContext
  try {
    context = new AudioContext()
  } catch {
    return () => {} // No audio device: the sound is a nicety, never needed.
  }
  const buffer = noise(context)
  const level = gain(context, 0)
  const wall = filter(context, 'lowpass', heard.muffled ? THROUGH_A_WALL.cutoff : 12000)
  wall.connect(level).connect(context.destination)
  if (heard.rain) rain(context, buffer, heard.rain, wall)
  if (heard.wind) wind(context, buffer, heard.wind, wall)
  level.gain.setTargetAtTime(LOUDNESS * (heard.muffled ? THROUGH_A_WALL.loudness : 1), context.currentTime, FADE / 4)

  let lastKey = 0
  let thunder = 0
  const wait = () => {
    const [least, most] = THUNDER_EVERY
    thunder = window.setTimeout(strike, (least + Math.random() * (most - least)) * 1000)
  }
  const strike = () => {
    if (typing(lastKey, Date.now())) thunder = window.setTimeout(strike, QUIET_AFTER_TYPING)
    else {
      if (context.state === 'running') rumble(context, buffer, wall)
      wait()
    }
  }
  if (heard.thunder) wait()

  const settle = () => { void (document.hidden ? context.suspend() : context.resume()).catch(() => {}) }
  const pressed = () => { if (context.state === 'suspended') settle() }
  const key = () => { lastKey = Date.now(); pressed() }
  document.addEventListener('visibilitychange', settle)
  window.addEventListener('pointerdown', pressed)
  window.addEventListener('keydown', key)
  window.addEventListener('input', key)
  settle()
  return () => {
    window.clearTimeout(thunder)
    window.removeEventListener('pointerdown', pressed)
    window.removeEventListener('keydown', key)
    window.removeEventListener('input', key)
    level.gain.cancelScheduledValues(context.currentTime)
    level.gain.setTargetAtTime(0, context.currentTime, FADE / 4)
    window.setTimeout(() => {
      document.removeEventListener('visibilitychange', settle)
      void context.close().catch(() => {})
    }, FADE * 1000 + 500)
  }
}
