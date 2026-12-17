use serde::{Deserialize, Serialize};
use std::io::Read;

#[derive(Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "lowercase")]
enum Phase {
    Tool,
    Fetch,
    Build,
    Run,
    Complete,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Input {
    coordinate: String,
    seal: String,
    source: String,
    candidate: bool,
}

fn digest(value: &str) -> bool {
    value.len() == 64 && value.bytes().all(|byte| byte.is_ascii_hexdigit())
}

impl Input {
    fn valid(&self) -> bool {
        let parts: Vec<_> = self.coordinate.split('/').collect();
        if parts.len() != 4 {
            return false;
        }

        parts.iter().all(|part| token(part)) && digest(&self.seal) && digest(&self.source)
    }
}

fn token(part: &str) -> bool {
    part.starts_with(|c: char| c.is_ascii_alphanumeric())
        && part.len() <= 64
        && part
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b".-_".contains(&c))
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Evidence {
    stage: Phase,
    #[serde(rename = "tool_sha256")]
    tool: Option<String>,
    inputs: Vec<Input>,
    #[serde(rename = "probe_sha256")]
    probe: Option<String>,
    #[serde(rename = "child_exit")]
    child: Option<i32>,
}

impl Evidence {
    fn valid(&self) -> bool {
        self.tool.as_deref().is_none_or(digest)
            && self.probe.as_deref().is_none_or(digest)
            && self.inputs.iter().all(Input::valid)
    }

    pub fn complete(&self) -> bool {
        if self.stage != Phase::Complete || self.child.is_some() {
            return false;
        }
        self.tool.is_some() && !self.inputs.is_empty() && self.probe.is_some()
    }
}

pub fn collect(file: &std::fs::File, last: &mut Option<Evidence>) -> Result<(), String> {
    let mut bytes = Vec::new();
    file.take(65537)
        .read_to_end(&mut bytes)
        .map_err(|error| error.to_string())?;
    if bytes.len() > 65536 {
        return Err("scene evidence exceeds limit".into());
    }
    for line in bytes.split_inclusive(|byte| *byte == b'\n') {
        let entry = serde_json::from_slice::<Evidence>(line)
            .ok()
            .filter(Evidence::valid);
        *last = Some(entry.ok_or("invalid scene evidence")?);
    }
    Ok(())
}
