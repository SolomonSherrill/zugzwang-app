use tauri::{Builder, Runtime};

/// The plugins every build loads, generic over the runtime so the headless test
/// (`dev_spawn_test`, Tauri's mock runtime, no window) builds the same app the dev run does.
pub fn with_plugins<R: Runtime>(builder: Builder<R>) -> Builder<R> {
  builder
    // BOARD-2 D1: every webview renders at the display's refresh rate on a Mac (macos_fps.rs)
    .on_page_load(|webview, _payload| macos_fps::apply(webview))
    .plugin(tauri_plugin_shell::init())
    .plugin(tauri_plugin_dialog::init())
    .plugin(tauri_plugin_opener::init())
    .plugin(tauri_plugin_process::init())
}

/// The compiled-in configuration and capabilities, for any runtime. One expansion of
/// `generate_context!` per crate (it embeds the Info.plist once), shared with the test.
pub fn context<R: Runtime>() -> tauri::Context<R> {
  tauri::generate_context!()
}

/// SHIP-1 E2 (owner, 2026-12-10): a build checked by a script, not used by a person, asks no update check, so it sends the
/// install counter no count marker (STATS-1's `Zugzwang-Count`). `packaging/launch_check.py` sets it: the public CI's "Launch
/// the app" step started every new beta with a fresh profile, and its first check counted one install per platform and version
/// in that day's, week's and month's rows (2026-12-09 at 0.1.0-beta.32, 33 and 34; 2026-12-10 at beta.35: not people). With it
/// set the updater plugin is not loaded and the webview's check fails quietly (UpdateCheck.svelte logs it), as with no network.
/// The workflows that start published betas (which predate this switch) also point the counter's host nowhere
/// (windows-tests.yml update-install, book-click.yml).
pub const NO_UPDATE_CHECK: &str = "ZUGZWANG_NO_UPDATE_CHECK";

/// The updater is loaded where it is configured (the beta build) and no script asked for none.
pub fn updater_wanted(configured: bool, no_check: Option<std::ffi::OsString>) -> bool {
  configured && no_check.is_none()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  with_plugins(tauri::Builder::default())
    .setup(|app| {
      // The updater only where it is configured: the beta build (tauri.beta.conf.json
      // carries plugins.updater). The dev run has no updater config and none is loaded.
      #[cfg(desktop)]
      if updater_wanted(app.config().plugins.0.contains_key("updater"), std::env::var_os(NO_UPDATE_CHECK)) {
        app.handle().plugin(tauri_plugin_updater::Builder::new().build())?;
      }
      if cfg!(debug_assertions) {
        app.handle().plugin(
          tauri_plugin_log::Builder::default()
            .level(log::LevelFilter::Info)
            .build(),
        )?;
      }
      Ok(())
    })
    .run(context())
    .expect("error while running tauri application");
}

pub mod macos_fps;

#[cfg(all(test, unix))]
mod dev_spawn_test;

#[cfg(test)]
mod updater_order_test;

#[cfg(test)]
mod no_update_check_test {
  use super::*;

  #[test]
  fn a_checked_build_asks_no_update_check() {
    assert!(updater_wanted(true, None));
    assert!(!updater_wanted(true, Some("1".into())));
    assert!(!updater_wanted(false, None));
    assert_eq!(NO_UPDATE_CHECK, "ZUGZWANG_NO_UPDATE_CHECK");
  }
}
