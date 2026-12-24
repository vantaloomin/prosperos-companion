import { useCompanion, type View } from '../../companion'
import { RowGroup } from '../../components/Rows'
import { AnotherSection } from '../character/AnotherCompanion'
import { BringCharacter } from '../character/BringCharacter'
import { Cast } from '../character/Cast'
import { TownSeed } from '../character/TownSeed'

/** Who lives in the world you are in: your companions, ways to bring in someone new, and the town's own people. */
export function WhoLivesHere({ go }: { go: (view: View) => void }) {
  const companion = useCompanion().data
  return (
    <RowGroup label="Who lives here">
      {companion && <Cast go={go} />}
      {companion && <AnotherSection name={companion.version.name} go={go} />}
      <BringCharacter />
      {companion && <TownSeed companion={companion} />}
    </RowGroup>
  )
}
