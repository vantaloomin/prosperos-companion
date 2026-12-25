/** The model the user has just set up, said once at the top of the page that comes next. Kept for this page only. */
let name = ''

export const modelIsReady = (model: string) => { name = model }
export const readyModel = () => name
