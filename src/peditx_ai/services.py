"""Composition root: builds every service once and wires their dependencies."""
from __future__ import annotations

from dataclasses import dataclass

from .attachments import AttachmentStore
from .config import ConfigStore
from .model_client import ModelClient
from .paths import AppPaths
from .persona import PersonaStore
from .remote_sync import RemoteSync
from .sessions import SessionStore
from .settings_service import SettingsService
from .skills import SkillLibrary
from .tools.local import FileTools, MemoryTool, SkillTools, SystemTools
from .tools.policy import PathPolicy
from .tools.runner import ToolRunner
from .tools.smb import SmbTool
from .tools.ssh import SshTool
from .workspace import WorkspaceService


@dataclass(frozen=True)
class Services:
    paths: AppPaths
    config: ConfigStore
    workspace: WorkspaceService
    settings: SettingsService
    attachments: AttachmentStore
    sessions: SessionStore
    persona: PersonaStore
    skills: SkillLibrary
    remote_sync: RemoteSync
    tools: ToolRunner
    model: ModelClient

    @classmethod
    def create(cls, paths: AppPaths | None = None) -> Services:
        paths = paths or AppPaths.discover()
        config = ConfigStore(paths)
        workspace = WorkspaceService(paths, config)
        attachments = AttachmentStore(paths)
        persona = PersonaStore(paths)
        skills = SkillLibrary(paths)
        tools = ToolRunner(
            files=FileTools(paths, PathPolicy(paths, config)),
            memory=MemoryTool(persona),
            skills=SkillTools(skills),
            system=SystemTools(),
            ssh=SshTool(),
            smb=SmbTool(workspace, config),
        )
        return cls(
            paths=paths,
            config=config,
            workspace=workspace,
            settings=SettingsService(config, workspace),
            attachments=attachments,
            sessions=SessionStore(paths, config, attachments),
            persona=persona,
            skills=skills,
            remote_sync=RemoteSync(paths, config, persona, skills),
            tools=tools,
            model=ModelClient(config, persona, skills, attachments),
        )
