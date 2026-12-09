//! STATS-1 (STATS.md, ruling S3; owner 2026-12-09): updates never depend on the counter.
//!
//! The beta asks its endpoints in order (`tauri.beta.conf.json`: Zugzwang's counter, then GitHub's fixed feed). This test
//! runs the real updater plugin (tauri-plugin-updater, the version the app builds with) on Tauri's mock runtime, no window,
//! against two local servers standing for the counter and GitHub: with the counter refusing connections, answering 502
//! (GitHub's feed unavailable to it) or 429 (rate-limited), taking the connection and never answering (the app's check has a
//! timeout, `CHECK_TIMEOUT_MS` in installCount.ts), or answering 200 with JSON that is not a release, the update still comes
//! from the second endpoint; with the counter up, the second is never asked. One case ends the check instead, held here so a
//! plugin upgrade that changes it is seen: a 200 whose body is not JSON (the counter never sends one: STATS.md "C as built"). Each server records the count header it received, so the test also shows the
//! header goes to whichever endpoint answers (the Privacy policy says so of GitHub).

use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde_json::json;
use tauri::test::{mock_builder, MockRuntime};
use tauri_plugin_updater::UpdaterExt;

const HEADER: &str = "Zugzwang-Count";
const MARKERS: &str = "day=2026-12-09, week=2026-W50, month=2026-12";

/// A server answering every request with one status and body; it records each request's count header.
fn serve(status: u16, body: &'static str) -> (String, Arc<Mutex<Vec<Option<String>>>>) {
  let listener = TcpListener::bind("127.0.0.1:0").unwrap();
  let url = format!("http://{}/latest.json", listener.local_addr().unwrap());
  let seen: Arc<Mutex<Vec<Option<String>>>> = Arc::default();
  let log = seen.clone();
  thread::spawn(move || {
    for stream in listener.incoming().flatten() {
      answer(stream, status, body, &log);
    }
  });
  (url, seen)
}

fn answer(mut stream: TcpStream, status: u16, body: &str, log: &Arc<Mutex<Vec<Option<String>>>>) {
  let mut reader = BufReader::new(stream.try_clone().unwrap());
  let mut header = None;
  loop {
    let mut line = String::new();
    if reader.read_line(&mut line).unwrap_or(0) == 0 || line == "\r\n" {
      break;
    }
    if let Some((k, v)) = line.split_once(':') {
      if k.trim().eq_ignore_ascii_case(HEADER) {
        header = Some(v.trim().to_string());
      }
    }
  }
  log.lock().unwrap().push(header);
  let reason = match status {
    200 => "OK",
    429 => "Too Many Requests",
    _ => "Bad Gateway",
  };
  let _ = write!(
    stream,
    "HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
    body.len()
  );
}

/// A feed naming a version far above the test app's, for every platform the updater may look up.
const FEED: &str = r#"{"version":"99.0.0","notes":"test","pub_date":"2026-12-09T00:00:00Z","platforms":{
  "darwin-aarch64":{"signature":"s","url":"https://example.invalid/a.tar.gz"},
  "darwin-x86_64":{"signature":"s","url":"https://example.invalid/b.tar.gz"},
  "windows-x86_64":{"signature":"s","url":"https://example.invalid/c.exe"},
  "linux-x86_64":{"signature":"s","url":"https://example.invalid/d.AppImage"},
  "linux-aarch64":{"signature":"s","url":"https://example.invalid/e.AppImage"}}}"#;

/// An address nothing listens on: bound, then closed.
fn refused() -> String {
  let l = TcpListener::bind("127.0.0.1:0").unwrap();
  let url = format!("http://{}/latest.json", l.local_addr().unwrap());
  drop(l);
  url
}

/// A server that takes connections and never answers (holds each one open).
fn silent() -> String {
  let listener = TcpListener::bind("127.0.0.1:0").unwrap();
  let url = format!("http://{}/latest.json", listener.local_addr().unwrap());
  thread::spawn(move || {
    let mut held = Vec::new();
    for stream in listener.incoming().flatten() {
      held.push(stream);
    }
  });
  url
}

/// The version the check found, through the real plugin, with the endpoints in the beta's order.
fn check(counter: &str, github: &str) -> Option<String> {
  check_with(counter, github, None)
}

fn check_with(counter: &str, github: &str, timeout: Option<Duration>) -> Option<String> {
  try_check(counter, github, timeout).expect("the check")
}

fn try_check(counter: &str, github: &str, timeout: Option<Duration>) -> tauri_plugin_updater::Result<Option<String>> {
  let mut context = crate::context::<MockRuntime>();
  // never an id the owner's apps use (CLAUDE.md)
  context.config_mut().identifier = "dev.zugzwang.headless-test".into();
  context.config_mut().plugins.0.insert(
    "updater".into(),
    json!({ "pubkey": "test", "endpoints": [], "dangerousInsecureTransportProtocol": true }),
  );
  let app = mock_builder()
    .plugin(tauri_plugin_updater::Builder::new().build())
    .build(context)
    .expect("the mock app");
  let updater = app
    .updater_builder()
    .endpoints(vec![counter.parse().unwrap(), github.parse().unwrap()])
    .unwrap()
    .header(HEADER, MARKERS)
    .unwrap();
  let updater = match timeout {
    Some(t) => updater.timeout(t),
    None => updater,
  };
  let updater = updater
    .build()
    .unwrap();
  tauri::async_runtime::block_on(updater.check()).map(|u| u.map(|u| u.version))
}

/// The beta's own endpoints, in order: the counter, then GitHub's fixed feed (tests/test_licence.py holds the exact list).
#[test]
fn the_beta_asks_the_counter_first_and_github_second() {
  let conf: serde_json::Value =
    serde_json::from_str(include_str!("../tauri.beta.conf.json")).unwrap();
  let endpoints = conf["plugins"]["updater"]["endpoints"].as_array().unwrap();
  assert_eq!(endpoints.len(), 2);
  assert!(endpoints[0].as_str().unwrap().starts_with("https://api.zugzwangapp.com/v1/updates/"));
  assert_eq!(
    endpoints[1].as_str().unwrap(),
    "https://github.com/SolomonSherrill/zugzwang-app/releases/latest/download/latest.json"
  );
}

#[test]
fn with_the_counter_down_the_update_comes_from_github() {
  let (github, github_seen) = serve(200, FEED);
  assert_eq!(check(&refused(), &github).as_deref(), Some("99.0.0"));
  assert_eq!(*github_seen.lock().unwrap(), vec![Some(MARKERS.to_string())]);
}

#[test]
fn with_the_counter_answering_502_or_429_the_update_comes_from_github() {
  for status in [502, 429] {
    let (counter, counter_seen) = serve(status, "unavailable");
    let (github, github_seen) = serve(200, FEED);
    assert_eq!(check(&counter, &github).as_deref(), Some("99.0.0"), "counter {status}");
    assert_eq!(counter_seen.lock().unwrap().len(), 1);
    assert_eq!(github_seen.lock().unwrap().len(), 1);
  }
}

#[test]
fn with_the_counter_up_github_is_not_asked() {
  let (counter, counter_seen) = serve(200, FEED);
  let (github, github_seen) = serve(200, FEED);
  assert_eq!(check(&counter, &github).as_deref(), Some("99.0.0"));
  assert_eq!(*counter_seen.lock().unwrap(), vec![Some(MARKERS.to_string())]);
  assert!(github_seen.lock().unwrap().is_empty());
}

#[test]
fn with_the_counter_silent_the_timeout_hands_the_check_to_github() {
  let (github, github_seen) = serve(200, FEED);
  let started = Instant::now();
  assert_eq!(check_with(&silent(), &github, Some(Duration::from_secs(2))).as_deref(), Some("99.0.0"));
  assert!(started.elapsed() < Duration::from_secs(10), "{:?}", started.elapsed());
  assert_eq!(github_seen.lock().unwrap().len(), 1);
}

#[test]
fn with_the_counter_answering_json_that_is_not_a_release_the_update_comes_from_github() {
  let (counter, _) = serve(200, r#"{"error":"not a release"}"#);
  let (github, github_seen) = serve(200, FEED);
  assert_eq!(check(&counter, &github).as_deref(), Some("99.0.0"));
  assert_eq!(github_seen.lock().unwrap().len(), 1);
}

#[test]
fn a_200_that_is_not_json_ends_the_check_without_asking_github() {
  let (counter, _) = serve(200, "<html>not json</html>");
  let (github, github_seen) = serve(200, FEED);
  assert!(try_check(&counter, &github, None).is_err());
  assert!(github_seen.lock().unwrap().is_empty());
}
