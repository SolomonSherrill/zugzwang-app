/**
 * Copying text (UX-1 C, review#14: moved from SharePgn so Review and Analysis copy the same way): the clipboard, then the
 * selection's copy where navigator.clipboard is missing or refused (Tauri's macOS webview can refuse a write; RecoveryView's
 * note). Resolves whether the text was copied.
 */
export function copyBySelection(text: string): boolean {
  const ta = document.createElement('textarea')
  ta.value = text
  ta.setAttribute('readonly', '')
  ta.style.position = 'fixed'
  ta.style.opacity = '0'
  document.body.appendChild(ta)
  ta.select()
  let ok = false
  try {
    ok = document.execCommand('copy')
  } catch {
    ok = false
  }
  ta.remove()
  return ok
}

export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    /* refused: the selection's copy */
  }
  return copyBySelection(text)
}
