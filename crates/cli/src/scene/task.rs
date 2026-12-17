use seatrial_lib::binary::{self, Spec, Stop};

pub async fn execute(spec: &Spec, stop: Stop) -> Result<(), String> {
    command(spec, stop, &mut None).await
}

async fn command(spec: &Spec, stop: Stop, exit: &mut Option<i32>) -> Result<(), String> {
    let output = binary::run(spec, stop).await?;
    *exit = output.status.code();
    print!("{}", String::from_utf8_lossy(&output.stdout));
    eprint!("{}", String::from_utf8_lossy(&output.stderr));
    if !output.status.success() {
        return Err(format!("scene command {}", output.status));
    }
    Ok(())
}

mod evidence;
pub use evidence::Evidence;

#[derive(Default, serde::Serialize)]
pub struct Observation {
    pub exit: Option<i32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub evidence: Option<Evidence>,
}

pub async fn observe(mut spec: Spec, stop: Stop, observed: &mut Observation) -> Result<(), String> {
    let file = tempfile::NamedTempFile::new().map_err(|error| error.to_string())?;
    spec.env.push((
        "SEATRIAL_EVIDENCE".into(),
        file.path().display().to_string(),
    ));
    let result = command(&spec, stop, &mut observed.exit).await;
    evidence::collect(file.as_file(), &mut observed.evidence)?;
    result?;
    if observed
        .evidence
        .as_ref()
        .is_some_and(|entry| !entry.complete())
    {
        return Err("incomplete scene evidence".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests;
