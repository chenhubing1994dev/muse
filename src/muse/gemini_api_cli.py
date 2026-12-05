"""Safe adapter for Google's official gemini-api CLI.

The adapter never installs or downloads the CLI. Preview/validation are offline.
Live execution requires both an explicit Muse cloud-enable switch and per-call
approval; paid-cloud use additionally requires an explicit paid-use switch.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping

from muse.process_utils import no_console_window_kwargs


UPSTREAM = "https://github.com/google-gemini/gemini-api-cli"
RECOMMENDED_VERSION = "v0.5.0"
CAPABILITY_ID = "provider.gemini_api_cli"
MEDIA_OUTPUT_COMMANDS = frozenset({"image", "tts", "music", "video"})
TEXT_OUTPUT_COMMANDS = frozenset({"generate", "analyze"})
MAX_TEXT_ARTIFACT_BYTES = 1_000_000
PROMPT_COMMANDS = frozenset({"generate", "analyze", "image", "tts", "music", "video"})
SUPPORTED_COMMANDS = frozenset({
    "generate", "analyze", "image", "tts", "music", "video", "transcribe", "models",
})
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
VOICE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}$")
TRANSCRIPT_FORMATS = frozenset({"md", "text", "json", "srt"})
MAX_INPUTS = 16
MAX_PROMPT_CHARS = 20000
MAX_CAPTURE_CHARS = 12000


class GeminiApiCliDisabled(PermissionError):
    """Cloud execution is disabled or lacks explicit paid-use authorization."""


class GeminiApiCliAdapter:
    """Permission-gated subprocess adapter around the official gemini-api binary."""

    def __init__(
        self,
        *,
        executable: str = "gemini-api",
        environ: Mapping[str, str] | None = None,
        popen: Callable[..., Any] = subprocess.Popen,
    ) -> None:
        if not isinstance(executable, str) or not executable.strip():
            raise ValueError("gemini-api executable must be non-empty text")
        self.executable = executable
        self.environ = dict(os.environ if environ is None else environ)
        self._popen = popen
        self._jobs: dict[str, dict[str, Any]] = {}

    def _cloud_authorized(self) -> bool:
        return (
            self.environ.get("MUSE_GEMINI_API_ENABLED") == "1"
            and self.environ.get("MUSE_GEMINI_API_ALLOW_PAID") == "1"
            and self.environ.get("MUSE_GEMINI_API_CLI_BINARY_VERIFIED") == "1"
            and (
                bool(self.environ.get("GEMINI_API_KEY", "").strip())
                or bool(self.environ.get("GEMINI_ACCESS_TOKEN", "").strip())
                or self.environ.get("MUSE_GEMINI_API_CLI_USE_STORED_AUTH") == "1"
            )
        )
    @staticmethod
    def _reject_reparse_components(path: Path) -> None:
        absolute = Path(os.path.abspath(path))
        for ancestor in (absolute, *absolute.parents):
            try:
                info = ancestor.lstat()
            except OSError:
                continue
            if ancestor.is_symlink() or (getattr(info, "st_file_attributes", 0) & 0x400):
                raise PermissionError("Gemini paths cannot contain symbolic links, junctions or reparse points")

    @staticmethod
    def _validated_file(value: Any, *, label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{label} must be a non-empty path")
        path = Path(value).expanduser()
        GeminiApiCliAdapter._reject_reparse_components(path)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{label} must refer to an existing regular file")
        return str(path.resolve(strict=True))

    @staticmethod
    def _output_file(value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("output must be a non-empty path")
        path = Path(value).expanduser()
        GeminiApiCliAdapter._reject_reparse_components(path)
        if path.exists() or path.is_symlink():
            raise ValueError("output must not already exist; refusing implicit overwrite")
        parent = path.parent.resolve(strict=True)
        if not parent.is_dir():
            raise ValueError("output parent directory must already exist")
        return str(parent / path.name)

    def validate(self, request: dict[str, Any]) -> list[str]:
        if not isinstance(request, dict):
            raise ValueError("request must be an object")
        allowed_fields = {
            "command", "prompt", "model", "inputs", "output", "system",
            "voice", "voice_prompt", "style", "format",
        }
        unknown = set(request) - allowed_fields
        if unknown:
            raise ValueError("unsupported request fields: " + ", ".join(sorted(str(item) for item in unknown)))
        command = request.get("command")
        if not isinstance(command, str) or command not in SUPPORTED_COMMANDS:
            raise ValueError(f"unsupported gemini-api command: {command!r}")
        argv = [self.executable, command]
        prompt = request.get("prompt")
        if command in PROMPT_COMMANDS:
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT_CHARS:
                raise ValueError(f"{command} requires a non-empty prompt of at most {MAX_PROMPT_CHARS} characters")
            if command != "analyze":
                argv.append(prompt.strip())
        elif prompt is not None:
            raise ValueError(f"{command} does not accept a prompt")

        model = request.get("model")
        if model is not None:
            if command not in {"generate", "analyze", "image", "music", "video"}:
                raise ValueError(f"{command} does not support model selection through this adapter")
            if not isinstance(model, str) or not MODEL_RE.fullmatch(model):
                raise ValueError("model must be a simple model identifier")
            argv.extend(["--model", model])

        system = request.get("system")
        if system is not None:
            if command not in {"generate", "analyze"} or not isinstance(system, str) or not system.strip() or len(system) > 8000:
                raise ValueError("system is supported only for generate/analyze and must be non-empty text up to 8000 characters")
            argv.extend(["--system", system])

        inputs = request.get("inputs", [])
        if not isinstance(inputs, list) or len(inputs) > MAX_INPUTS:
            raise ValueError(f"inputs must be a list of at most {MAX_INPUTS} files")
        if inputs and command not in {"generate", "analyze", "image", "tts", "music", "video", "transcribe"}:
            raise ValueError(f"{command} does not accept input files")
        input_flag = "-f" if command in {"tts", "music"} else "-i"
        for value in inputs:
            argv.extend([input_flag, self._validated_file(value, label="input")])
        if command == "analyze":
            argv.append(prompt.strip())
        if command == "transcribe" and not inputs:
            raise ValueError("transcribe requires at least one input audio/video file")
        output = request.get("output")
        if command in MEDIA_OUTPUT_COMMANDS:
            if output is None:
                raise ValueError(f"{command} requires an output path")
            argv.extend(["--out", self._output_file(output)])
        elif command == "transcribe" and output is not None:
            argv.extend(["--out", self._output_file(output)])
        elif command in TEXT_OUTPUT_COMMANDS and output is not None:
            self._output_file(output)
        elif output is not None:
            raise ValueError(f"{command} does not support an output file")

        if command == "transcribe":
            transcript_format = request.get("format", "md")
            if not isinstance(transcript_format, str) or transcript_format not in TRANSCRIPT_FORMATS:
                raise ValueError("transcribe format must be one of: md, text, json, srt")
            argv.extend(["--format", transcript_format])
        elif request.get("format") is not None:
            raise ValueError(f"{command} does not support a transcript format")
        voice = request.get("voice")
        if voice is not None:
            if command != "tts" or not isinstance(voice, str) or not VOICE_RE.fullmatch(voice):
                raise ValueError("voice is supported only for tts and must be a simple voice name")
            argv.extend(["--voice", voice])

        voice_prompt = request.get("voice_prompt")
        if voice_prompt is not None:
            if command != "tts" or not isinstance(voice_prompt, str) or not voice_prompt.strip() or len(voice_prompt) > 2000:
                raise ValueError("voice_prompt is supported only for tts and must be non-empty text up to 2000 characters")
            argv.extend(["--voice-prompt", voice_prompt])

        style = request.get("style")
        if style is not None:
            if command != "tts" or not isinstance(style, str) or not style.strip() or len(style) > 2000:
                raise ValueError("style is supported only for tts and must be non-empty text up to 2000 characters")
            argv.extend(["--style", style])

        return argv

    def preview(self, request: dict[str, Any]) -> dict[str, Any]:
        argv = self.validate(request)
        return {
            "status": "planned",
            "argv": argv,
            "execution_started": False,
            "network_access": False,
            "cloud_enabled": self.environ.get("MUSE_GEMINI_API_ENABLED") == "1",
        }

    def execute(
        self, request: dict[str, Any], *, approval_credential: str | None = None,
        task_id: str | None = None, task_queue_path: str | Path | None = None,
    ) -> dict[str, Any]:
        if (
            not isinstance(approval_credential, str) or not approval_credential
            or not isinstance(task_id, str) or not task_id
            or task_queue_path is None
        ):
            raise PermissionError("Gemini execution requires a single-use Commander approval credential")
        if not self._cloud_authorized():
            raise GeminiApiCliDisabled(
                "Gemini cloud execution is blocked by local cloud, paid-use, binary-verification or credential policy."
            )
        from muse.task_queue import TaskQueue
        with TaskQueue(task_queue_path) as approval_queue:
            approval_claims = approval_queue.consume_approval_credential(task_id, approval_credential)
        if not isinstance(approval_claims, dict) or approval_claims.get("ticket_id") != task_id:
            raise PermissionError("Gemini approval credential could not be verified")
        argv = self.validate(request)
        process_env = dict(self.environ)
        command = str(request.get("command"))
        requested_output = request.get("output")
        output_target = self._output_file(requested_output) if requested_output else None
        cli_file_output = bool(output_target and (command in MEDIA_OUTPUT_COMMANDS or command == "transcribe"))
        output_mode = "cli_file" if cli_file_output else ("stdout" if output_target and command in TEXT_OUTPUT_COMMANDS else None)
        staging_output = None
        if output_mode == "cli_file":
            target_path = Path(output_target)
            staging_output = str(target_path.parent / f".{target_path.name}.{uuid.uuid4().hex}.muse-tmp")
            if len(argv) < 2 or argv[-2] != "--out":
                raise RuntimeError("Gemini CLI output argument was not constructed in the expected position")
            argv[-1] = staging_output
        stdout_file = tempfile.TemporaryFile(mode="w+b")
        stderr_file = tempfile.TemporaryFile(mode="w+b")
        spawn_kwargs = no_console_window_kwargs()
        if os.name == "nt":
            spawn_kwargs["creationflags"] = spawn_kwargs.get("creationflags", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            spawn_kwargs["start_new_session"] = True
        try:
            process = self._popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=stdout_file,
                stderr=stderr_file,
                shell=False,
                env=process_env,
                **spawn_kwargs,
            )
        except Exception:
            stdout_file.close()
            stderr_file.close()
            raise
        job_id = uuid.uuid4().hex
        self._jobs[job_id] = {
            "process": process,
            "stdout_file": stdout_file,
            "stderr_file": stderr_file,
            "output": output_target,
            "output_mode": output_mode,
            "staging_output": staging_output,
            "secrets": [
                value for key, value in process_env.items()
                if key in {"GEMINI_API_KEY", "GEMINI_ACCESS_TOKEN"} and value
            ],
            "result": None,
        }
        return {"status": "running", "job_id": job_id, "execution_started": True}
    def _read_tail(self, stream: Any) -> str:
        stream.flush()
        stream.seek(0, os.SEEK_END)
        size = stream.tell()
        stream.seek(max(0, size - MAX_CAPTURE_CHARS * 4))
        return stream.read(MAX_CAPTURE_CHARS * 4).decode("utf-8", errors="replace")

    def _redact(self, value: str, job: dict[str, Any]) -> str:
        result = value or ""
        for secret in job["secrets"]:
            result = result.replace(secret, "[REDACTED]")
        return result[-MAX_CAPTURE_CHARS:]
    def collect_artifacts(self, job_id: str) -> list[str]:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        output = job.get("output")
        if not output:
            return []
        path = Path(output)
        if path.is_file() and not path.is_symlink() and path.stat().st_size > 0:
            return [str(path)]
        return []

    @staticmethod
    def _close_streams(job: dict[str, Any]) -> None:
        for name in ("stdout_file", "stderr_file"):
            stream = job.get(name)
            if stream is not None and not stream.closed:
                stream.close()

    def wait(self, job_id: str, *, timeout: float | None = None) -> dict[str, Any]:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if job.get("result") is not None:
            return dict(job["result"])
        process = job["process"]
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"status": "running", "job_id": job_id}
        stdout = self._redact(self._read_tail(job["stdout_file"]), job)
        stderr = self._redact(self._read_tail(job["stderr_file"]), job)
        publish_error = None
        staging_output = job.get("staging_output")
        if process.returncode == 0 and staging_output:
            staging = Path(staging_output)
            target = Path(job["output"])
            try:
                self._reject_reparse_components(staging)
                self._reject_reparse_components(target)
                if staging.is_symlink() or not staging.is_file() or staging.stat().st_size <= 0:
                    raise OSError("staged output is missing, empty or not a regular file")
                descriptor = os.open(
                    str(target),
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0),
                    0o600,
                )
                try:
                    with os.fdopen(descriptor, "wb") as destination, staging.open("rb") as source:
                        shutil.copyfileobj(source, destination)
                        destination.flush()
                        os.fsync(destination.fileno())
                except Exception:
                    try:
                        target.unlink()
                    except OSError:
                        pass
                    raise
            except FileExistsError:
                publish_error = "output path was created by another process; refusing to overwrite"
            except OSError as exc:
                publish_error = f"output publication failed ({type(exc).__name__})"
            finally:
                try:
                    staging.unlink(missing_ok=True)
                except OSError:
                    pass
        elif staging_output:
            try:
                Path(staging_output).unlink(missing_ok=True)
            except OSError:
                pass
        if process.returncode == 0 and job.get("output_mode") == "stdout":
            target = Path(job["output"])
            try:
                job["stdout_file"].flush()
                job["stdout_file"].seek(0)
                text_bytes = job["stdout_file"].read(MAX_TEXT_ARTIFACT_BYTES + 1)
                if len(text_bytes) > MAX_TEXT_ARTIFACT_BYTES:
                    raise OSError("text output exceeds the 1 MB artifact limit")
                for secret in job["secrets"]:
                    text_bytes = text_bytes.replace(secret.encode("utf-8"), b"[REDACTED]")
                if not text_bytes.strip():
                    raise OSError("text output is empty")
                self._reject_reparse_components(target)
                descriptor = os.open(
                    str(target),
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0),
                    0o600,
                )
                try:
                    with os.fdopen(descriptor, "wb") as destination:
                        destination.write(text_bytes)
                        destination.flush()
                        os.fsync(destination.fileno())
                except Exception:
                    try:
                        target.unlink()
                    except OSError:
                        pass
                    raise
            except FileExistsError:
                publish_error = "output path was created by another process; refusing to overwrite"
            except OSError as exc:
                publish_error = f"text artifact publication failed ({type(exc).__name__})"
        artifacts = self.collect_artifacts(job_id)
        if process.returncode != 0:
            result = {
                "status": "failed", "job_id": job_id, "exit_code": process.returncode,
                "stdout": stdout, "stderr": stderr, "artifacts": artifacts,
            }
        elif publish_error:
            result = {
                "status": "failed", "job_id": job_id, "exit_code": 0,
                "error": publish_error, "stdout": stdout, "stderr": stderr, "artifacts": [],
            }
        elif job.get("output") and not artifacts:
            result = {
                "status": "failed", "job_id": job_id, "exit_code": 0,
                "error": "Gemini CLI exited successfully but no non-empty output artifact was found.",
                "stdout": stdout, "stderr": stderr, "artifacts": [],
            }
        else:
            result = {
                "status": "completed", "job_id": job_id, "exit_code": 0,
                "stdout": stdout, "stderr": stderr, "artifacts": artifacts,
            }
        job["result"] = result
        self._close_streams(job)
        return dict(result)

    def verify(self, job_id: str, *, timeout: float | None = None) -> dict[str, Any]:
        return self.wait(job_id, timeout=timeout)

    def cancel(self, job_id: str) -> dict[str, Any]:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        process = job["process"]
        if process.poll() is not None:
            self._close_streams(job)
            return {"status": "already_finished", "job_id": job_id, "tree_terminated": True}
        tree_terminated = False
        pid = getattr(process, "pid", None)
        if os.name == "nt" and pid:
            try:
                killed = subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    check=False, timeout=15, **no_console_window_kwargs(),
                )
                tree_terminated = killed.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                tree_terminated = False
        elif os.name != "nt" and pid:
            try:
                import signal
                os.killpg(pid, signal.SIGTERM)
                tree_terminated = True
            except ProcessLookupError:
                tree_terminated = True
            except OSError:
                tree_terminated = False
        if not tree_terminated and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if os.name == "nt" and pid:
                try:
                    killed = subprocess.run(
                        ["taskkill", "/PID", str(pid), "/T", "/F"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        check=False, timeout=15, **no_console_window_kwargs(),
                    )
                    tree_terminated = tree_terminated or killed.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    pass
            elif os.name != "nt" and pid:
                try:
                    import signal
                    os.killpg(pid, signal.SIGKILL)
                    tree_terminated = True
                except ProcessLookupError:
                    tree_terminated = True
                except OSError:
                    pass
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
        if process.poll() is None:
            raise RuntimeError("Gemini process termination could not be confirmed")
        if tree_terminated and os.name != "nt" and pid:
            try:
                import signal
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except OSError:
                raise RuntimeError("Gemini process group termination could not be confirmed") from None
            group_exists = True
            for _ in range(20):
                try:
                    os.killpg(pid, 0)
                except ProcessLookupError:
                    group_exists = False
                    break
                except PermissionError:
                    raise RuntimeError("Gemini process group survival could not be checked") from None
                time.sleep(0.05)
            if group_exists:
                raise RuntimeError("Gemini process group still has surviving processes")
        if pid and not tree_terminated:
            raise RuntimeError("Gemini process tree termination could not be confirmed")
        staging = job.get("staging_output")
        if staging:
            try:
                Path(staging).unlink(missing_ok=True)
            except OSError:
                pass
        self._close_streams(job)
        return {"status": "cancelled", "job_id": job_id, "tree_terminated": tree_terminated}

def sync_gemini_api_cli_capability(registry: Any, *, executable: str | None = None) -> dict[str, Any]:
    """Register CLI discovery as approval-gated metadata; never executes the binary."""
    found = executable or shutil.which("gemini-api") or shutil.which("gemini-api.exe")
    status = "needs_approval" if found else "missing"
    return registry.register(
        capability_id=CAPABILITY_ID,
        domain="ai",
        name="Google Gemini API CLI",
        description="Official Google CLI for Gemini text/multimodal analysis and media generation; cloud execution is opt-in.",
        executable=found,
        capabilities=(
            "text_generation", "multimodal_analysis", "image_generation",
            "speech_synthesis", "music_generation", "video_generation",
            "audio_video_transcription", "model_catalog",
        ),
        requirements=(
            "gemini-api binary on PATH",
            "MUSE_GEMINI_API_ENABLED=1",
            "MUSE_GEMINI_API_ALLOW_PAID=1",
            "MUSE_GEMINI_API_CLI_BINARY_VERIFIED=1 after upstream SHA-256 verification",
            "GEMINI_API_KEY or GEMINI_ACCESS_TOKEN or explicit stored-auth opt-in",
            "per-task approval",
        ),
        trust="path_discovered_unverified",
        license="Apache-2.0",
        status=status,
        version=None,
        metadata={
            "upstream": UPSTREAM,
            "recommended_version": RECOMMENDED_VERSION,
            "cloud_enabled_by_default": False,
            "paid_fallback": "disabled unless explicitly opted in",
            "binary_identity_verified": False,
            "binary_verification_required_before_execution": True,
            "supported_commands": sorted(SUPPORTED_COMMANDS),
            "deferred_commands": ["agent", "files", "voices", "environments", "webhooks", "triggers", "credentials"],
            "discovery_executes_binary": False,
        },
    )
