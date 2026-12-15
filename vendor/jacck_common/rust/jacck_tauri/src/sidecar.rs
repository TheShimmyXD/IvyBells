//! La API de Python como proceso hijo de la ventana (de Venona; primero en IvyBells).
//!
//! 1. Genera el token y se lo pasa en `<APP>_API_TOKEN`.
//! 2. Lanza el programa de la app (por defecto el Python del `.venv`: `bin/python`, o
//!    `Scripts\python.exe` en Windows) desde la raiz del proyecto con
//!    `<APP>_API_WATCH_STDIN=1` y se queda con su entrada. En Windows, sin consola.
//! 3. Lee de su salida la linea `<APP>_API_PORT=<puerto>`.
//! 4. Al salir cierra esa entrada: el Python apaga solo y borra su sesion; si en
//!    `stop_grace` no termino, lo mata con todo su arbol (en Windows el `python.exe` del
//!    `.venv` es un lanzador del interprete real: matar solo a el dejaria al otro). Si la
//!    ventana muere de golpe, el sistema cierra el tubo y el Python tambien apaga: no queda
//!    ningun proceso suelto.
//!
//! Los nombres salen del prefijo igual que en `jacck_common.webapi.names` (Python): si uno
//! cambia, cambia el otro.

use serde::Serialize;
use std::ffi::OsString;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

const STOP_GRACE: Duration = Duration::from_secs(5);
const STOP_POLL: Duration = Duration::from_millis(50);
const TOKEN_BYTES: usize = 32;
/// `CREATE_NO_WINDOW`: el hijo de una ventana sin consola no abre una consola propia.
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// Lo que la interfaz necesita para hablar con la API; `error` en español si no arranco.
#[derive(Clone, Debug, Default, PartialEq, Serialize)]
pub struct ApiSession {
    pub port: Option<u16>,
    pub token: String,
    pub error: Option<String>,
}

/// Como lanzar la API de una app.
#[derive(Clone, Debug)]
pub struct SidecarSpec {
    /// Prefijo de la app en mayusculas: `IVYBELLS`, `VENONA`.
    pub prefix: String,
    /// Raiz del proyecto: ahi corre el programa.
    pub root: PathBuf,
    pub program: PathBuf,
    pub args: Vec<OsString>,
    /// Donde mirar si la API no arranca (se muestra en el error).
    pub log_hint: String,
    pub stop_grace: Duration,
}

impl SidecarSpec {
    /// El Python del `.venv` de la raiz con `args` (por ejemplo `main.py --api`).
    pub fn python(prefix: &str, root: &Path, args: &[&str], log_hint: &str) -> Self {
        Self {
            prefix: prefix.to_string(),
            root: root.to_path_buf(),
            program: python_path(root),
            args: args.iter().map(OsString::from).collect(),
            log_hint: log_hint.to_string(),
            stop_grace: STOP_GRACE,
        }
    }

    pub fn token_env(&self) -> String {
        format!("{}_API_TOKEN", self.prefix)
    }

    pub fn port_prefix(&self) -> String {
        format!("{}_API_PORT=", self.prefix)
    }

    pub fn watch_stdin_env(&self) -> String {
        format!("{}_API_WATCH_STDIN", self.prefix)
    }
}

pub fn parse_port(line: &str, port_prefix: &str) -> Option<u16> {
    line.trim().strip_prefix(port_prefix)?.parse().ok()
}

pub fn new_token() -> Result<String, getrandom::Error> {
    let mut bytes = [0u8; TOKEN_BYTES];
    getrandom::fill(&mut bytes)?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}

/// La raiz del proyecto, en este orden:
/// 1. `<APP>_ROOT` si esta puesta.
/// 2. Dos carpetas arriba de `manifest_dir` (el `desktop/src-tauri` de la app: se le pasa
///    `env!("CARGO_MANIFEST_DIR")`) si ahi hay un `.venv`: el binario compilado en la maquina.
/// 3. La primera carpeta, desde la del ejecutable hacia arriba, con un `.venv`: el binario
///    que compilo el CI guarda la ruta del runner, que en otra maquina no existe.
/// 4. Si nada sirve, la del punto 2 (la API no arranca y la ventana lo dice).
pub fn project_root(prefix: &str, manifest_dir: &str) -> PathBuf {
    let built = Path::new(manifest_dir).join("../..");
    let exe_dir = std::env::current_exe()
        .ok()
        .and_then(|exe| exe.parent().map(Path::to_path_buf));
    let root = pick_root(
        std::env::var_os(format!("{prefix}_ROOT")).map(PathBuf::from),
        built,
        exe_dir.as_deref(),
        |root| python_path(root).exists(),
    );
    plain_path(root.canonicalize().unwrap_or(root))
}

/// La regla de `project_root` sin tocar el entorno; `has_venv` dice si una carpeta sirve.
pub fn pick_root(
    from_env: Option<PathBuf>,
    built: PathBuf,
    exe_dir: Option<&Path>,
    has_venv: impl Fn(&Path) -> bool,
) -> PathBuf {
    if let Some(root) = from_env {
        return root;
    }
    if has_venv(&built) {
        return built;
    }
    exe_dir
        .and_then(|dir| dir.ancestors().find(|dir| has_venv(dir)))
        .map(Path::to_path_buf)
        .unwrap_or(built)
}

/// Sin el prefijo `\\?\` que `canonicalize` pone en Windows: con el, Python veria su
/// carpeta de trabajo como `\\?\C:\...` y algunas rutas relativas fallan.
pub fn plain_path(path: PathBuf) -> PathBuf {
    match path.to_str().and_then(|text| text.strip_prefix(r"\\?\")) {
        Some(rest) if rest.as_bytes().get(1) == Some(&b':') => PathBuf::from(rest),
        _ => path,
    }
}

pub fn python_path(root: &Path) -> PathBuf {
    if cfg!(windows) {
        root.join(".venv").join("Scripts").join("python.exe")
    } else {
        root.join(".venv").join("bin").join("python")
    }
}

/// Mata al proceso y a todo lo que lanzo. En Windows con `taskkill /T /F` (sin consola);
/// si no se puede, o fuera de Windows, el `kill` de siempre.
fn kill_tree(child: &mut Child) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let killed = Command::new("taskkill")
            .args(["/T", "/F", "/PID", &child.id().to_string()])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(CREATE_NO_WINDOW)
            .status()
            .is_ok_and(|status| status.success());
        if killed {
            let _ = child.wait();
            return;
        }
    }
    let _ = child.kill();
    let _ = child.wait();
}

/// Lee la salida del Python hasta el final: anota el puerto y, si el proceso termina sin
/// anunciarlo, deja el error. Seguir leyendo evita que el tubo se llene.
pub fn read_port<R: BufRead>(
    reader: R,
    port_prefix: &str,
    log_hint: &str,
    session: &Mutex<ApiSession>,
) {
    for line in reader.lines().map_while(Result::ok) {
        if let Some(port) = parse_port(&line, port_prefix) {
            session.lock().expect("sesion de la API").port = Some(port);
        }
    }
    let mut current = session.lock().expect("sesion de la API");
    if current.port.is_none() && current.error.is_none() {
        current.error = Some(format!(
            "La API de Python terminó sin anunciar su puerto (ver {log_hint})."
        ));
    }
}

pub struct PythonApi {
    child: Mutex<Option<Child>>,
    stdin: Mutex<Option<ChildStdin>>,
    session: Arc<Mutex<ApiSession>>,
    stop_grace: Duration,
}

impl PythonApi {
    /// Lanza la API; si no se puede, la ventana abre igual y muestra el error.
    pub fn start(spec: &SidecarSpec) -> Self {
        let session = Arc::new(Mutex::new(ApiSession::default()));
        let api = Self {
            child: Mutex::new(None),
            stdin: Mutex::new(None),
            session: Arc::clone(&session),
            stop_grace: spec.stop_grace,
        };
        let token = match new_token() {
            Ok(token) => token,
            Err(error) => {
                api.fail(format!("No se pudo generar el token de la sesión: {error}"));
                return api;
            }
        };
        let mut command = Command::new(&spec.program);
        command
            .args(&spec.args)
            .current_dir(&spec.root)
            .env(spec.token_env(), &token)
            .env(spec.watch_stdin_env(), "1")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(CREATE_NO_WINDOW);
        }
        let spawned = command.spawn();
        let mut child = match spawned {
            Ok(child) => child,
            Err(error) => {
                let program = spec.program.display();
                api.fail(format!("No se pudo lanzar {program}: {error}"));
                return api;
            }
        };
        session.lock().expect("sesion de la API").token = token;
        if let Some(stdout) = child.stdout.take() {
            let shared = Arc::clone(&session);
            let (port_prefix, log_hint) = (spec.port_prefix(), spec.log_hint.clone());
            thread::spawn(move || {
                read_port(BufReader::new(stdout), &port_prefix, &log_hint, &shared)
            });
        }
        *api.stdin.lock().expect("entrada de la API") = child.stdin.take();
        *api.child.lock().expect("proceso de la API") = Some(child);
        api
    }

    fn fail(&self, message: String) {
        self.session.lock().expect("sesion de la API").error = Some(message);
    }

    pub fn session(&self) -> ApiSession {
        self.session.lock().expect("sesion de la API").clone()
    }

    pub fn pid(&self) -> Option<u32> {
        self.child
            .lock()
            .expect("proceso de la API")
            .as_ref()
            .map(Child::id)
    }

    /// Cierra la entrada del Python y espera que apague; pasado `stop_grace`, lo mata.
    pub fn stop(&self) {
        drop(self.stdin.lock().expect("entrada de la API").take());
        let Some(mut child) = self.child.lock().expect("proceso de la API").take() else {
            return;
        };
        let deadline = Instant::now() + self.stop_grace;
        loop {
            match child.try_wait() {
                Ok(Some(_)) => return,
                Ok(None) if Instant::now() < deadline => thread::sleep(STOP_POLL),
                _ => {
                    kill_tree(&mut child);
                    return;
                }
            }
        }
    }
}

#[cfg(test)]
#[path = "sidecar_tests.rs"]
mod tests;
