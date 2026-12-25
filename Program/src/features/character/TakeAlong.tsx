import { Download } from 'lucide-react'
import { firstName } from './panelText'
import { SectionFold } from './SectionFold'

/** Save a companion with everything that happened, to open in another world from Worlds
 * (companion/carry.py). A plain link: the server answers with the file, so it works on a phone too. */
export function TakeAlong({ id, name }: { id: string; name: string }) {
  return (
    <SectionFold title={`Take ${firstName(name)} to another world`} className="form-stack" about={`Saves ${name} and everything between you to a file: chats, memories, how close you are, their kids, home, wardrobe, look and voice. Open it from Worlds in another world, under Bring your characters. If that world is in another city, they move there and find the same kind of work. Their reference pictures come along, but a trained look is too big to fit and stays here. ${name} stays in this world too.`}>
      <div className="form-actions">
        <a className="button" href={`/api/export/companion/${encodeURIComponent(id)}`} download><Download aria-hidden="true" />Save {name} to a file</a>
      </div>
    </SectionFold>
  )
}
