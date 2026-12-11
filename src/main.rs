use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashSet};
use std::env;
use std::error::Error;
use std::fs;
use std::io::ErrorKind;
use std::path::Path;
use std::process::{Command, ExitCode};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

const HELP: &str = "Promote · local launch campaign tools

Run from the project being promoted. Commands write JSON to stdout.

  promote release [TAG]   Resolve an exact tag, or the nearest tagged first-parent ancestor
  promote config          Show effective .promote.json defaults
  promote history         List numbered campaign directories and report incomplete runs
  promote media FILE      Inspect a local video stream using ffprobe
  promote --version       Print the installed CLI version
";

#[derive(Deserialize, Serialize)]
#[serde(default, deny_unknown_fields)]
struct Config {
    platforms: Vec<String>,
    video_mode: String,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            platforms: Vec::new(),
            video_mode: "auto".into(),
        }
    }
}

fn config() -> Result<Config> {
    let text = match fs::read_to_string(".promote.json") {
        Ok(text) => text,
        Err(e) if e.kind() == ErrorKind::NotFound => return Ok(Config::default()),
        Err(e) => return Err(format!("Could not read .promote.json: {e}").into()),
    };
    let text = text.trim_start_matches('\u{feff}');
    if !text.trim_start().starts_with('{') {
        return Err(".promote.json must contain a JSON object".into());
    }
    let defaults: Config =
        serde_json::from_str(text).map_err(|e| format!("Invalid .promote.json: {e}"))?;
    let options: Value =
        serde_json::from_str(include_str!("../skills/promote/scripts/options.json"))?;
    let supported = options["platforms"]
        .as_array()
        .expect("bundled platform array");
    let mut seen = HashSet::new();
    for platform in &defaults.platforms {
        if !supported.iter().any(|p| p.as_str() == Some(platform)) || !seen.insert(platform) {
            return Err(
                format!("Unknown or repeated platform in .promote.json: {platform}").into(),
            );
        }
    }
    if options["video_modes"].get(&defaults.video_mode).is_none() {
        return Err(format!(
            "Unknown video_mode in .promote.json: {}",
            defaults.video_mode
        )
        .into());
    }
    Ok(defaults)
}

fn git(args: &[&str]) -> Result<String> {
    let output = Command::new("git")
        .args(args)
        .output()
        .map_err(|e| format!("Could not start git: {e}"))?;
    if !output.status.success() {
        let message = String::from_utf8_lossy(&output.stderr);
        return Err(format!("git {} failed: {}", args[0], message.trim()).into());
    }
    Ok(String::from_utf8(output.stdout)?.trim_end().to_owned())
}

fn release(tag: Option<&str>) -> Result<Value> {
    let label = match tag {
        Some(value) => value.to_string(),
        None => git(&["describe", "--tags", "--first-parent", "--abbrev=0", "HEAD"])?,
    };
    let reference = format!("refs/tags/{label}");
    git(&["check-ref-format", &reference]).map_err(|_| format!("Invalid tag name: {label}"))?;
    let tag_object = git(&["show-ref", "--verify", "--hash", &reference])
        .map_err(|_| format!("No local tag named {label}"))?;
    let source = git(&[
        "rev-parse",
        "--verify",
        "--end-of-options",
        &format!("{tag_object}^{{commit}}"),
    ])
    .map_err(|e| format!("Could not resolve tag {label}: {e}"))?;
    Ok(json!({"release": {"label": label, "source": source}, "defaults": config()?}))
}

fn campaign_number(name: &str) -> Option<u64> {
    if name == "promote-output" {
        return Some(1);
    }
    let suffix = name.strip_prefix("promote-output-")?;
    let number: u64 = suffix.parse().ok()?;
    (number >= 2 && suffix == number.to_string()).then_some(number)
}

#[derive(Deserialize)]
struct Campaign {
    schema_version: u32,
    project: String,
    status: String,
    release: Option<Value>,
    posts: BTreeMap<String, String>,
}

fn campaign_summary(dir: &Path) -> Result<Value> {
    let text = fs::read_to_string(dir.join("manifest.json"))
        .map_err(|e| format!("Could not read manifest.json: {e}"))?;
    let campaign: Campaign = serde_json::from_str(text.trim_start_matches('\u{feff}'))?;
    if campaign.schema_version != 1
        || campaign.status != "draft"
        || campaign.project.trim().is_empty()
        || campaign.posts.is_empty()
    {
        return Err("Expected a v1 draft campaign with a project and at least one post".into());
    }
    Ok(
        json!({"directory": dir.file_name().and_then(|name| name.to_str()),
              "project": campaign.project, "release": campaign.release,
              "platforms": campaign.posts.keys().collect::<Vec<_>>() }),
    )
}

fn history() -> Result<Value> {
    let mut directories = BTreeMap::new();
    for entry in fs::read_dir(".")? {
        let entry = entry?;
        if let Some(number) = campaign_number(&entry.file_name().to_string_lossy()) {
            if entry.file_type()?.is_dir() {
                directories.insert(number, entry.path());
            }
        }
    }
    let mut campaigns = Vec::new();
    let mut issues = Vec::new();
    for dir in directories.into_values() {
        match campaign_summary(&dir) {
            Ok(summary) => campaigns.push(summary),
            Err(e) => issues.push(json!({"directory": dir.file_name().and_then(|n| n.to_str()), "error": e.to_string()})),
        }
    }
    Ok(json!({"campaigns": campaigns, "issues": issues}))
}

fn media(file: &str) -> Result<Value> {
    let path = Path::new(file);
    if !path.is_file() {
        return Err(format!("Expected a local media file: {file}").into());
    }
    let output = Command::new("ffprobe")
        .args([
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,webm,avi,mpeg,mpegts,flv,asf,ogg,yuv4mpegpipe",
            "-select_streams",
            "V:0",
            "-show_entries",
            "stream=codec_name,width,height:format=format_name,duration",
            "-of",
            "json",
            "-i",
        ])
        .arg(env::current_dir()?.join(path))
        .output()
        .map_err(|e| {
            format!("Could not run ffprobe. Install FFmpeg and put ffprobe on PATH: {e}")
        })?;
    if !output.status.success() {
        return Err(format!(
            "ffprobe could not inspect {file}: {}",
            String::from_utf8_lossy(&output.stderr).trim()
        )
        .into());
    }
    let report: Value = serde_json::from_slice(&output.stdout)?;
    let stream = &report["streams"][0];
    if stream["width"].as_u64().unwrap_or(0) == 0 || stream["height"].as_u64().unwrap_or(0) == 0 {
        return Err(format!("No video stream with dimensions in {file}").into());
    }
    Ok(json!({"file": file, "video_stream": stream, "format": report["format"]}))
}

fn run() -> Result<()> {
    let args: Vec<String> = env::args().skip(1).collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    let value = match args.as_slice() {
        [] | ["--help"] | ["-h"] | ["help"] => {
            print!("{HELP}");
            return Ok(());
        }
        ["--version"] | ["-V"] => {
            println!("promote {}", env!("CARGO_PKG_VERSION"));
            return Ok(());
        }
        ["config"] => serde_json::to_value(config()?)?,
        ["release"] => release(None)?,
        ["release", tag] => release(Some(tag))?,
        ["history"] => history()?,
        ["media", file] => media(file)?,
        _ => return Err(format!("Unknown command or arguments.\n\n{HELP}").into()),
    };
    println!("{}", serde_json::to_string_pretty(&value)?);
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("promote: {e}");
            ExitCode::FAILURE
        }
    }
}
