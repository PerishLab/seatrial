use crate::binary::{self, Spec, Stop};
use std::time::Duration;

pub struct Output {
    pub success: bool,
    pub out: Vec<u8>,
    pub err: String,
}

impl Output {
    pub fn text(&self) -> String {
        String::from_utf8_lossy(&self.out).trim().to_string()
    }
}

pub struct Request<'a> {
    pub arguments: &'a [String],
    pub stop: Stop,
}

impl Request<'_> {
    pub async fn run(&self) -> Result<Output, String> {
        let mut command = vec!["docker".into()];
        command.extend_from_slice(self.arguments);
        let spec = Spec {
            command,
            directory: ".".into(),
            env: Vec::new(),
            timeout: Duration::from_secs(300),
            group: false,
        };
        let output = binary::run(&spec, self.stop.clone()).await?;
        Ok(Output {
            success: output.status.success(),
            out: output.stdout,
            err: String::from_utf8_lossy(&output.stderr).trim().to_string(),
        })
    }

    pub async fn must(&self) -> Result<Output, String> {
        let output = self.run().await?;
        match output.success {
            true => Ok(output),
            false => Err(format!("docker: {}", output.err)),
        }
    }
}

pub async fn call(arguments: &[String]) -> Result<Output, String> {
    let (_, stop) = tokio::sync::watch::channel(false);
    Request { arguments, stop }.run().await
}

pub async fn must(arguments: &[String]) -> Result<Output, String> {
    let output = call(arguments).await?;
    if output.success {
        return Ok(output);
    }
    let verb = arguments.first().map_or("", String::as_str);
    Err(format!("docker {verb}: {}", output.err))
}

pub fn words(items: &[&str]) -> Vec<String> {
    items.iter().map(|item| (*item).to_string()).collect()
}
