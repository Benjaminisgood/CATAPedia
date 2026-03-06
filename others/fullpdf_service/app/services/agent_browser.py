from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings

ANSI_ESCAPE_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")
URL_RE = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)


class AgentBrowserError(RuntimeError):
    """Base exception for agent-browser command failures."""


class AgentBrowserUnavailableError(AgentBrowserError):
    """Raised when agent-browser executable is missing."""


@dataclass(slots=True)
class CommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str


class AgentBrowserClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.base_command = shlex.split(settings.agent_browser_cmd)
        if not self.base_command:
            raise ValueError("AGENT_BROWSER_CMD 不能为空")

    def ensure_available(self) -> None:
        executable = self.base_command[0]
        if shutil.which(executable):
            return
        raise AgentBrowserUnavailableError(
            f"未找到 agent-browser 可执行命令：{executable}。"
            "请安装 agent-browser，或在 AGENT_BROWSER_CMD 中配置正确命令。"
        )

    def open_url(self, session: str, url: str) -> CommandResult:
        try:
            return self._run(session, ["open", url])
        except AgentBrowserError as exc:
            # Some navigations (especially DOI redirects) can briefly tear down the
            # execution context, while navigation actually succeeds.
            if self._is_context_destroyed_error(exc):
                self.wait_ms(session, 700)
                current = self.get_current_url(session)
                if current and current.startswith(("http://", "https://")):
                    return CommandResult(
                        command=list(self.base_command) + ["--session", session, "open", url],
                        returncode=0,
                        stdout=current,
                        stderr="",
                    )
            raise

    def wait_for_load(self, session: str, load_state: str) -> CommandResult:
        return self._run(session, ["wait", "--load", load_state], allow_failure=True)

    def wait_ms(self, session: str, milliseconds: int) -> CommandResult:
        return self._run(session, ["wait", str(max(0, milliseconds))], allow_failure=True)

    def snapshot(self, session: str) -> str:
        result = self._run(session, ["snapshot", "-i"])
        return self._strip_ansi(result.stdout)

    def click_ref(self, session: str, ref: str) -> CommandResult:
        return self._run(session, ["click", ref])

    def back(self, session: str) -> CommandResult:
        return self._run(session, ["back"], allow_failure=True)

    def save_page_pdf(self, session: str, target_path: str) -> CommandResult:
        return self._run(session, ["pdf", target_path])

    def close_session(self, session: str) -> CommandResult:
        return self._run(session, ["close"], allow_failure=True)

    def get_current_url(self, session: str) -> str | None:
        result = self._run(session, ["get", "url"], allow_failure=True)

        # 常见输出就是 URL 文本；若带杂项日志，使用正则提取。
        candidates = URL_RE.findall(result.stdout)
        if candidates:
            return candidates[-1]

        payload = self._try_parse_json(result.stdout)
        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, dict):
                url = data.get("url") or data.get("value")
                if isinstance(url, str) and url.startswith("http"):
                    return url

        return None

    def eval_script(self, session: str, script: str) -> Any:
        result = self._run(session, ["eval", script, "--json"], allow_failure=True)

        payload = self._try_parse_json(result.stdout)
        if payload is not None:
            if isinstance(payload, dict):
                data = payload.get("data")
                if isinstance(data, dict):
                    for key in ("result", "value", "output"):
                        if key in data:
                            return data[key]
                if data is not None:
                    return data
            return payload

        # 回退：无法解析 JSON 时，返回纯文本。
        return self._strip_ansi(result.stdout).strip()

    def _run(
        self,
        session: str,
        args: list[str],
        *,
        allow_failure: bool = False,
    ) -> CommandResult:
        command = list(self.base_command)
        if self.settings.agent_browser_provider:
            command.extend(["--provider", self.settings.agent_browser_provider])

        command.extend(["--session", session])

        if self.settings.agent_browser_headed:
            command.append("--headed")

        command.extend(args)

        try:
            env = os.environ.copy()
            env.setdefault("NO_COLOR", "1")
            process = subprocess.run(
                command,
                text=True,
                capture_output=True,
                timeout=self.settings.agent_browser_command_timeout_seconds,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise AgentBrowserError(
                f"agent-browser 命令超时（>{self.settings.agent_browser_command_timeout_seconds}s）："
                f" {' '.join(command)}"
            ) from exc
        except OSError as exc:
            raise AgentBrowserError(f"执行 agent-browser 失败：{exc}") from exc

        result = CommandResult(
            command=command,
            returncode=process.returncode,
            stdout=process.stdout or "",
            stderr=process.stderr or "",
        )

        if result.returncode != 0 and not allow_failure:
            message = self._build_error_message(result)
            raise AgentBrowserError(message)

        return result

    @staticmethod
    def _strip_ansi(text: str) -> str:
        return ANSI_ESCAPE_RE.sub("", text)

    @staticmethod
    def _build_error_message(result: CommandResult) -> str:
        stdout = result.stdout.strip()
        stderr = result.stderr.strip()
        details = stderr or stdout or "无错误输出"
        return (
            f"agent-browser 命令执行失败（code={result.returncode}）："
            f"{' '.join(result.command)}\n{details}"
        )

    @staticmethod
    def _is_context_destroyed_error(exc: Exception) -> bool:
        text = str(exc).lower()
        return "execution context was destroyed" in text

    @staticmethod
    def _try_parse_json(text: str) -> Any | None:
        stripped = text.strip()
        if not stripped:
            return None

        for candidate in (stripped, stripped.splitlines()[-1]):
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue

        # 尝试从混合输出中提取 JSON 对象/数组
        for pattern in (r"(\{.*\})", r"(\[.*\])"):
            matches = re.findall(pattern, stripped, flags=re.DOTALL)
            for match in reversed(matches):
                try:
                    return json.loads(match)
                except json.JSONDecodeError:
                    continue
        return None
