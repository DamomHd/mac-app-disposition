use std::{fs, path::PathBuf, process::Command};
use tauri::{path::BaseDirectory, Manager};

fn verify(app: &tauri::App) -> Result<String, Box<dyn std::error::Error>> {
    let resource = app.path().resolve("fixture-message.txt", BaseDirectory::Resource)?;
    verify_resource(resource, "tauri-app-path-resolve")
}

fn verify_resource(resource: PathBuf, mode: &str) -> Result<String, Box<dyn std::error::Error>> {
    let content = fs::read_to_string(&resource)?;
    if content.trim() != "TAURI_RESOURCE_OK_v1" { return Err("resource content mismatch".into()); }
    let executable = std::env::current_exe()?;
    let sidecar = executable.parent().ok_or("missing executable parent")?.join("fixture-sidecar");
    let output = Command::new(&sidecar).output()?;
    let sidecar_text = String::from_utf8(output.stdout)?;
    if !output.status.success() || sidecar_text.trim() != "TAURI_SIDECAR_OK_v1" {
        return Err("sidecar result mismatch".into());
    }
    Ok(format!("PASS\nmode={mode}\nresource={}\nresource_text={}\nsidecar={}\nsidecar_text={}\n", resource.display(), content.trim(), sidecar.display(), sidecar_text.trim()))
}

fn main() {
    let context = tauri::generate_context!();
    if std::env::args().any(|arg| arg == "--verify-without-runtime") {
        let result = tauri::utils::platform::resource_dir(context.package_info(), &tauri::utils::Env::default())
            .map_err(|error| -> Box<dyn std::error::Error> { error.into() })
            .and_then(|dir| verify_resource(dir.join("fixture-message.txt"), "tauri-platform-resource-dir-without-gui-runtime"));
        match result {
            Ok(report) => {
                print!("{report}");
                if let Some(path) = std::env::var_os("TAURI_FIXTURE_REPORT") { fs::write(path, report).expect("write report"); }
                return;
            }
            Err(error) => { eprintln!("FAIL\n{error}"); std::process::exit(1); }
        }
    }
    tauri::Builder::default()
        .setup(|app| {
            let result = verify(app);
            let (report, code) = match result {
                Ok(report) => (report, 0),
                Err(error) => (format!("FAIL\n{error}\n"), 1),
            };
            print!("{report}");
            if let Some(path) = std::env::var_os("TAURI_FIXTURE_REPORT") {
                fs::write(path, &report)?;
            }
            std::process::exit(code);
        })
        .run(context)
        .expect("Tauri runtime initialization failed");
}
