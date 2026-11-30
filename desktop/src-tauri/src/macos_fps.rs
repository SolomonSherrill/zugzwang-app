//! BOARD-2 D1 (owner, 2026-11-29 20:30: "lift WKWebView's 60 fps pacing on the Mac"; DESIGN.md "Owner rulings,
//! 2026-11-29 (after testing BOARD-1)", D1): WebKit paces a page's rendering updates near 60 fps on a 120 Hz screen while
//! its private feature `PreferPageRenderingUpdatesNear60FPSEnabled` is on. It is turned off on every webview through
//! `WKPreferences`' private `+_features` (the experimental and internal features, each a `_WKFeature` with a `key`) and
//! `-_setEnabled:forFeature:`, as tauri-plugin-macos-fps (MIT or Apache-2.0) does; written here, not taken from it. On every
//! macOS version (the plugin skips 26 and later, but a measurement on macOS 27.0.1 found the cap still there). Every
//! selector and the key are checked before use; anything missing leaves the webview as it was (60 fps) and says so in the
//! log. Windows and Linux: nothing.

/// The WebKit feature that holds rendering near 60 fps.
pub const KEY: &str = "PreferPageRenderingUpdatesNear60FPSEnabled";

/// Which of a list of feature keys is the one to turn off.
pub fn find_key<S: AsRef<str>>(keys: &[S]) -> Option<usize> {
  keys.iter().position(|k| k.as_ref() == KEY)
}

#[cfg(target_os = "macos")]
mod imp {
  use objc2::runtime::{AnyClass, AnyObject, Bool, Sel};
  use objc2::{msg_send, sel};
  use objc2_foundation::NSString;

  unsafe fn responds(obj: *mut AnyObject, sel: Sel) -> bool {
    if obj.is_null() {
      return false;
    }
    let r: Bool = msg_send![obj, respondsToSelector: sel];
    r.as_bool()
  }

  /// WebKit is main-thread only (off it, `+_features` kills the process: measured in a test thread, BOARD-2 D1).
  unsafe fn on_main_thread() -> bool {
    match AnyClass::get(c"NSThread") {
      Some(t) => {
        let b: Bool = msg_send![t, isMainThread];
        b.as_bool()
      }
      None => false,
    }
  }

  /// The features WebKit lists (`+[WKPreferences _features]`) and their keys; Err names what is missing.
  pub unsafe fn features() -> Result<(Vec<*mut AnyObject>, Vec<String>), &'static str> {
    let cls = AnyClass::get(c"WKPreferences").ok_or("class WKPreferences")?;
    if !cls.metaclass().responds_to(sel!(_features)) {
      return Err("+[WKPreferences _features]");
    }
    let list: *mut AnyObject = msg_send![cls, _features];
    if list.is_null() {
      return Err("the features list");
    }
    let n: usize = msg_send![list, count];
    let mut objs = Vec::with_capacity(n);
    let mut keys = Vec::with_capacity(n);
    for i in 0..n {
      let f: *mut AnyObject = msg_send![list, objectAtIndex: i];
      if !responds(f, sel!(key)) {
        continue;
      }
      let k: *mut NSString = msg_send![f, key];
      if k.is_null() {
        continue;
      }
      objs.push(f);
      keys.push((*k).to_string());
    }
    Ok((objs, keys))
  }

  /// Turn the feature off on one `WKWebView`. Err names the first thing missing (nothing is changed then).
  ///
  /// # Safety
  /// `webview` is a `WKWebView *` (Tauri's `PlatformWebview::inner` on macOS), used on the main thread.
  pub unsafe fn lift(webview: *mut std::ffi::c_void) -> Result<(), &'static str> {
    if !on_main_thread() {
      return Err("the main thread");
    }
    let wk = webview as *mut AnyObject;
    if !responds(wk, sel!(configuration)) {
      return Err("-[WKWebView configuration]");
    }
    let config: *mut AnyObject = msg_send![wk, configuration];
    if !responds(config, sel!(preferences)) {
      return Err("-[WKWebViewConfiguration preferences]");
    }
    let prefs: *mut AnyObject = msg_send![config, preferences];
    if !responds(prefs, sel!(_setEnabled:forFeature:)) {
      return Err("-[WKPreferences _setEnabled:forFeature:]");
    }
    let (objs, keys) = features()?;
    let i = super::find_key(&keys).ok_or("the feature PreferPageRenderingUpdatesNear60FPSEnabled")?;
    let _: () = msg_send![prefs, _setEnabled: Bool::NO, forFeature: objs[i]];
    Ok(())
  }
}

/// Apply to one webview (the window's `with_webview` callback), and log the outcome once per label.
pub fn apply<R: tauri::Runtime>(webview: &tauri::Webview<R>) {
  let label = webview.label().to_string();
  let _ = webview.with_webview(move |_wv| {
    #[cfg(target_os = "macos")]
    {
      // SAFETY: inner() is the WKWebView on macOS; with_webview runs this on the main thread.
      let r = unsafe { imp::lift(_wv.inner()) };
      log_once(&label, r);
    }
    #[cfg(not(target_os = "macos"))]
    let _ = &label;
  });
}

#[cfg(target_os = "macos")]
fn log_once(label: &str, r: Result<(), &'static str>) {
  use std::collections::HashSet;
  use std::sync::Mutex;
  static SEEN: Mutex<Option<HashSet<String>>> = Mutex::new(None);
  let mut g = SEEN.lock().unwrap_or_else(|e| e.into_inner());
  if !g.get_or_insert_with(HashSet::new).insert(label.to_string()) {
    return;
  }
  match r {
    Ok(()) => {
      log::info!("webview {label}: 60 fps pacing lifted ({} off)", KEY);
      eprintln!("zugzwang: webview {label}: 60 fps pacing lifted ({} off)", KEY);
    }
    Err(missing) => {
      log::warn!("webview {label}: 60 fps pacing kept: {missing} not found");
      eprintln!("zugzwang: webview {label}: 60 fps pacing kept: {missing} not found");
    }
  }
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn the_key_is_found_among_others() {
    assert_eq!(find_key(&["A", KEY, "B"]), Some(1));
    assert_eq!(find_key::<&str>(&["A", "B"]), None);
  }

  // That WebKit lists the feature and both selectors on this Mac is measured by a main-thread probe
  // (review/scratch/board2/wkprobe.m, .out): WebKit cannot be called from a test thread.

  #[cfg(target_os = "macos")]
  #[test]
  fn a_missing_webview_changes_nothing() {
    assert!(unsafe { imp::lift(std::ptr::null_mut()) }.is_err());
  }
}
