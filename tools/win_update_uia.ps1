# UPDATE-1 B1 (UPDATES.md U10): press the installed app's own "Update and restart" through Windows UI Automation (WebView2 exposes
# the page's accessibility tree), as a tester would; log every text in the app's window that mentions the update as it changes.
# CI only (.github/workflows/windows-tests.yml, update-real). Usage: pwsh tools/win_update_uia.ps1 <seconds to wait for the offer> <label>
param([int]$WaitS = 150, [string]$Label = 'app')
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$t0 = Get-Date
function Say($m) { Write-Host ("{0,7:N1}s [{1}] {2}" -f ((Get-Date) - $t0).TotalSeconds, $Label, $m) }
function AppWindow {
  $p = Get-Process -Name Zugzwang -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
  if (-not $p) { return $null }
  try { return [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle) } catch { return $null }
}
function Texts($win) {
  $all = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
  $out = @()
  foreach ($e in $all) { try { $n = $e.Current.Name } catch { continue }; if ($n -and $n -match 'available|update|Update|failed|Downloading|Installing|Backing up') { $out += "$($e.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))='$n'" } }
  return ($out | Select-Object -Unique) -join ' | '
}
$last = ''
$pressed = $false
$deadline = (Get-Date).AddSeconds($WaitS)
while ((Get-Date) -lt $deadline.AddSeconds(600)) {
  $win = AppWindow
  if (-not $win) {
    if ($pressed) { Say 'the app window is gone (the app exited)'; break }
    if ((Get-Date) -gt $deadline) { Say "NO APP WINDOW within $WaitS s"; break }
    Start-Sleep -Milliseconds 500; continue
  }
  $now = Texts $win
  if ($now -ne $last) { Say "window: $now"; $last = $now }
  if (-not $pressed) {
    $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, 'Update and restart')
    $btn = $win.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
    if ($btn) {
      try { $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); $pressed = $true; Say 'pressed "Update and restart"' }
      catch { Say "the button would not take the press: $_" }
    } elseif ((Get-Date) -gt $deadline) {
      $all = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
      $names = @(); foreach ($e in $all) { try { if ($e.Current.Name) { $names += $e.Current.Name } } catch {} }
      Say ("NO UPDATE OFFER within $WaitS s; the window's texts: " + (($names | Select-Object -Unique | Select-Object -First 60) -join ' / '))
      break
    }
  }
  Start-Sleep -Milliseconds 500
}
