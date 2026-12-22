import { useReferences } from '../appearance/queries'
import { imageFile } from '../feed/imageState'
import { usePhoto } from './usePhoto'
import { usePortrait } from './portrait'
import { weatherClass, type Weather } from './weather'
import { WeatherMotion } from './WeatherMotion'

/**
 * The Visual novel style's stage: their profile picture, else their first appearance picture, or their initial when there is none yet,
 * in front of the latest photo they sent as the scene. The photo itself is in the reply too, with its description.
 * `scene` is the moment that just happened around them (companion/life/out_moments.py), as a narration caption while
 * it is the newest thing in the chat; the transcript below carries the same line, so the stage stays decorative.
 * The weather they are in tints the stage and moves behind the portrait, and never the transcript.
 */
export function NovelStage({ name, photoId, scene: caption, weather }: { name: string; photoId: string | null; scene?: string; weather: Weather | null }) {
  const references = useReferences()
  const portrait = usePortrait()
  const first = references.data?.references.find((reference) => reference.role !== 'excluded')
  const picture = portrait ?? (first ? `/api/lora/references/${first.id}/file` : null)
  const scene = usePhoto(photoId).data?.ref
  const tint = weatherClass(weather)
  return (
    <div className="novel-stage" aria-hidden="true">
      {scene && <img className="novel-scene" src={imageFile(scene)} alt="" />}
      {tint && <div className={`novel-weather ${tint}`}><WeatherMotion weather={weather} /></div>}
      {picture ? <img src={picture} alt="" /> : <span className="novel-figure">{name.slice(0, 1).toUpperCase()}</span>}
      {caption && <p className="novel-caption"><span>{caption}</span></p>}
    </div>
  )
}
