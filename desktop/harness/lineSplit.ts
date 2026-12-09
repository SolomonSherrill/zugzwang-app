/** LEVEL-1 D1 (FIXPLAN LV1-HARNESS): the real-sidecar harness's stdout, as the app's client reads it: whole lines only.
 *  The page gets the sidecar's stdout in chunks as the pipe delivers them; a reply larger than one read (a game's review, a
 *  big status) spans chunks. Before this, realMain.ts handed the client each chunk as it came, so such a reply reached it as
 *  pieces that are not JSON and the request never resolved (SHOTS-1). A trailing part waits for the rest of its line. */
export function lineSplitter(onLine: (line: string) => void): (chunk: string) => void {
  let buf = ''
  return (chunk: string) => {
    buf += chunk
    let i
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i)
      buf = buf.slice(i + 1)
      if (line.trim()) onLine(line)
    }
  }
}
