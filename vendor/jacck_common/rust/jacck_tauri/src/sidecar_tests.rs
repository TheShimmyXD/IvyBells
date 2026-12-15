//! Pruebas de `sidecar` (en Unix con `sh`, en Windows con `cmd`).

use super::*;
use std::io::Cursor;

/// `script` en `sh -c` (Unix) o `cmd /C` (Windows).
fn shell(script: &str) -> SidecarSpec {
    let (program, flag) = if cfg!(windows) {
        ("cmd", "/C")
    } else {
        ("/bin/sh", "-c")
    };
    SidecarSpec {
        prefix: "PRUEBA".to_string(),
        root: std::env::temp_dir(),
        program: PathBuf::from(program),
        args: vec![flag.into(), script.into()],
        log_hint: "logs/api.log".to_string(),
        stop_grace: Duration::from_millis(500),
    }
}

fn wait_port(api: &PythonApi, limit: Duration) -> Option<u16> {
    let deadline = Instant::now() + limit;
    while api.session().port.is_none() && Instant::now() < deadline {
        thread::sleep(Duration::from_millis(20));
    }
    api.session().port
}

/// El proceso ya no existe: `kill -0` en Unix, `tasklist` en Windows.
fn gone(pid: u32) -> bool {
    if cfg!(windows) {
        let out = Command::new("tasklist")
            .args(["/FI", &format!("PID eq {pid}"), "/NH", "/FO", "CSV"])
            .output()
            .expect("tasklist");
        !String::from_utf8_lossy(&out.stdout).contains(&format!("\"{pid}\""))
    } else {
        !Command::new("kill")
            .args(["-0", &pid.to_string()])
            .stderr(Stdio::null())
            .status()
            .expect("kill")
            .success()
    }
}

/// Los PID de los procesos `name` (Windows): para ver que no quedo un nieto suelto.
#[cfg(windows)]
fn pids_named(name: &str) -> Vec<u32> {
    let out = Command::new("tasklist")
        .args(["/FI", &format!("IMAGENAME eq {name}"), "/NH", "/FO", "CSV"])
        .output()
        .expect("tasklist");
    String::from_utf8_lossy(&out.stdout)
        .lines()
        .filter_map(|line| line.split(',').nth(1))
        .filter_map(|pid| pid.trim_matches('"').parse().ok())
        .collect()
}

#[test]
fn names_match_the_python_side() {
    let spec = SidecarSpec::python("IVYBELLS", Path::new("/x"), &["main.py", "--api"], "");
    assert_eq!(spec.token_env(), "IVYBELLS_API_TOKEN");
    assert_eq!(spec.port_prefix(), "IVYBELLS_API_PORT=");
    assert_eq!(spec.watch_stdin_env(), "IVYBELLS_API_WATCH_STDIN");
    let venv = Path::new("/x").join(".venv");
    if cfg!(windows) {
        assert_eq!(spec.program, venv.join("Scripts").join("python.exe"));
    } else {
        assert_eq!(spec.program, venv.join("bin").join("python"));
    }
}

#[test]
fn root_prefers_env_then_the_built_path_then_the_exe_folder() {
    let built = PathBuf::from("/maquina/app/desktop/src-tauri/../..");
    let exe = Path::new("/otra/IvyBells/dist");
    let only = |good: &'static str| move |dir: &Path| dir == Path::new(good);
    let env = Some(PathBuf::from("/de/la/variable"));
    assert_eq!(
        pick_root(env.clone(), built.clone(), Some(exe), |_| true),
        PathBuf::from("/de/la/variable")
    );
    assert_eq!(pick_root(None, built.clone(), Some(exe), |_| true), built);
    assert_eq!(
        pick_root(None, built.clone(), Some(exe), only("/otra/IvyBells")),
        PathBuf::from("/otra/IvyBells")
    );
    assert_eq!(pick_root(None, built.clone(), Some(exe), |_| false), built);
    assert_eq!(pick_root(None, built.clone(), None, |_| false), built);
}

#[test]
fn verbatim_prefix_is_dropped_only_before_a_drive() {
    let plain = |text: &str| plain_path(PathBuf::from(text));
    assert_eq!(
        plain(r"\\?\C:\Users\x\ivybells_w11\repo"),
        PathBuf::from(r"C:\Users\x\ivybells_w11\repo")
    );
    assert_eq!(
        plain(r"\\?\UNC\servidor\carpeta"),
        PathBuf::from(r"\\?\UNC\servidor\carpeta")
    );
    assert_eq!(plain("/home/x/app"), PathBuf::from("/home/x/app"));
}

#[test]
fn port_line_is_parsed_and_anything_else_ignored() {
    let prefix = "IVYBELLS_API_PORT=";
    assert_eq!(parse_port("IVYBELLS_API_PORT=43210\n", prefix), Some(43210));
    assert_eq!(parse_port("IVYBELLS_API_PORT=nada", prefix), None);
    assert_eq!(parse_port("VENONA_API_PORT=43210", prefix), None);
    assert_eq!(parse_port("otra cosa", prefix), None);
}

#[test]
fn tokens_are_long_and_different() {
    let (one, two) = (new_token().unwrap(), new_token().unwrap());
    assert_eq!(one.len(), TOKEN_BYTES * 2);
    assert_ne!(one, two);
}

#[test]
fn port_is_kept_and_a_silent_exit_is_an_error() {
    let prefix = "PRUEBA_API_PORT=";
    let session = Mutex::new(ApiSession::default());
    read_port(
        Cursor::new("arranque\nPRUEBA_API_PORT=5000\n"),
        prefix,
        "x",
        &session,
    );
    assert_eq!(session.lock().unwrap().port, Some(5000));
    assert_eq!(session.lock().unwrap().error, None);

    let silent = Mutex::new(ApiSession::default());
    read_port(Cursor::new("Traceback\n"), prefix, "logs/api.log", &silent);
    assert!(silent
        .lock()
        .unwrap()
        .error
        .as_ref()
        .unwrap()
        .contains("logs/api.log"));
}

#[test]
fn missing_program_is_reported_not_a_crash() {
    let api = PythonApi::start(&SidecarSpec::python(
        "PRUEBA",
        Path::new("/no/existe"),
        &[],
        "",
    ));
    assert!(api.session().error.unwrap().contains("No se pudo lanzar"));
    assert_eq!(api.pid(), None);
    api.stop();
}

/// El hijo recibe el token y la vigilancia de la entrada, y apaga al cerrarla.
#[cfg(unix)]
#[test]
fn closing_stdin_stops_the_child_before_the_grace() {
    let api = PythonApi::start(&shell(
        "if [ \"$PRUEBA_API_WATCH_STDIN\" = 1 ] && [ ${#PRUEBA_API_TOKEN} -eq 64 ]; \
         then echo PRUEBA_API_PORT=4321; else echo PRUEBA_API_PORT=1; fi; cat > /dev/null",
    ));
    let pid = api.pid().expect("el hijo arranco");
    assert_eq!(wait_port(&api, Duration::from_secs(5)), Some(4321));
    let started = Instant::now();
    api.stop();
    assert!(gone(pid));
    assert!(started.elapsed() < Duration::from_millis(500));
}

/// Lo mismo en Windows: `findstr` lee la entrada hasta que se cierra. El runner del CI
/// tarda en crear y cerrar procesos: la gracia es la de siempre y basta con no llegar a
/// ella (en la VM, `findstr` sale 0,01 s despues de cerrar la entrada).
#[cfg(windows)]
#[test]
fn closing_stdin_stops_the_child_before_the_grace_on_windows() {
    let mut spec = shell(
        // Sin comillas: Rust las escaparia con barras, que cmd no entiende. El puerto
        // es 4321 solo si llego la vigilancia de la entrada (la variable vale 1).
        "echo PRUEBA_API_PORT=432%PRUEBA_API_WATCH_STDIN% & findstr x >nul",
    );
    spec.stop_grace = STOP_GRACE;
    let api = PythonApi::start(&spec);
    let pid = api.pid().expect("el hijo arranco");
    assert_eq!(wait_port(&api, Duration::from_secs(5)), Some(4321));
    assert_eq!(api.session().token.len(), TOKEN_BYTES * 2);
    let started = Instant::now();
    api.stop();
    assert!(gone(pid));
    assert!(started.elapsed() < STOP_GRACE, "apago por el kill");
}

/// El hijo ignora la entrada y lanza un nieto (`ping`, como el lanzador del `.venv`
/// lanza al interprete): pasada la gracia mueren los dos.
#[cfg(windows)]
#[test]
fn the_whole_tree_is_killed_after_the_grace_on_windows() {
    let before = pids_named("PING.EXE");
    let api = PythonApi::start(&shell("echo PRUEBA_API_PORT=1 & ping -n 60 127.0.0.1 >nul"));
    let pid = api.pid().expect("el hijo arranco");
    wait_port(&api, Duration::from_secs(5));
    let deadline = Instant::now() + Duration::from_secs(5);
    let mut grandchildren: Vec<u32> = Vec::new();
    while grandchildren.is_empty() && Instant::now() < deadline {
        grandchildren = pids_named("PING.EXE")
            .into_iter()
            .filter(|pid| !before.contains(pid))
            .collect();
    }
    assert!(!grandchildren.is_empty(), "el nieto no arranco");
    api.stop();
    assert!(gone(pid));
    assert!(
        grandchildren.iter().all(|pid| gone(*pid)),
        "quedo un nieto suelto"
    );
}

#[cfg(unix)]
#[test]
fn a_child_that_ignores_stdin_is_killed_after_the_grace() {
    let api = PythonApi::start(&shell("echo PRUEBA_API_PORT=1; exec sleep 60"));
    let pid = api.pid().expect("el hijo arranco");
    wait_port(&api, Duration::from_secs(5));
    api.stop();
    assert!(gone(pid));
}

/// La API real de `jacck_common.webapi` (Python) con estos nombres: anuncia su puerto
/// y, al cerrarse la entrada, apaga sola sin llegar al kill. Necesita el `.venv` de
/// jacck_common (`pip install -e ".[webapi,dev]"`); el CI la salta.
#[test]
fn python_webapi_answers_and_stops_on_stdin_close() {
    let common = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let python = python_path(&common);
    assert!(python.exists(), "falta {}", python.display());
    let session = std::env::temp_dir().join(format!("jacck_tauri_{}.json", std::process::id()));
    let code = format!(
        "import os, sys; from pathlib import Path; \
         from jacck_common.webapi.names import SidecarNames; \
         from jacck_common.webapi.serve import serve, session_token; \
         from jacck_common.webapi.server import create_base_api; \
         names = SidecarNames('PRUEBA'); token = session_token(names); \
         assert token == os.environ['PRUEBA_API_TOKEN']; \
         sys.exit(serve(create_base_api(title='Prueba', token=token), names=names, \
         token=token, session_path=Path({:?})))",
        session.display().to_string()
    );
    let mut spec = SidecarSpec::python("PRUEBA", &common, &["-c", &code], "stderr");
    spec.stop_grace = STOP_GRACE;
    let api = PythonApi::start(&spec);
    let pid = api.pid().expect("el Python arranco");
    let port = wait_port(&api, Duration::from_secs(30));
    assert!(port.is_some(), "{:?}", api.session().error);
    assert!(session.exists());
    let started = Instant::now();
    api.stop();
    assert!(gone(pid));
    assert!(
        started.elapsed() < STOP_GRACE,
        "apago por el kill, no por la entrada"
    );
    assert!(!session.exists());
}
