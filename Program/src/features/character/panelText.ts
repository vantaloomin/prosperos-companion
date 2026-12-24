/** The companion's first name, for headings and lines that say it often ("How well Dana is doing"). */
export function firstName(name: string): string {
  return name.trim().split(/\s+/)[0] || name
}
