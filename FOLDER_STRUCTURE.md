# J.A.R.V.I.S Folder Structure

```
.
├── .codex/
│   ├── AGENTS.md
│   └── environments/
│       └── environment.toml
├── .env
├── .git
├── .gitignore
├── .idea/
├── .venv/
├── AGENTS.md
├── ai-dev-team/
│   ├── agents/
│   ├── config/
│   │   ├── cache/
│   │   ├── custom-covers/
│   │   ├── hypercorn.toml
│   │   ├── logs/
│   │   ├── mcp-config.json
│   │   └── secret_key
│   └── scripts/
│       ├── backend-worker.sh
│       ├── start-agents.sh
│       └── tests-worker.sh
├── android/
│   ├── android/
│   │   ├── .android-user/
│   │   ├── .gradle/
│   │   ├── .gradle-user/
│   │   ├── app/
│   │   ├── build/
│   │   ├── build.gradle
│   │   ├── capacitor-cordova-android-plugins/
│   │   ├── capacitor.settings.gradle
│   │   ├── gradle/
│   │   ├── gradle.properties
│   │   ├── gradlew
│   │   ├── gradlew.bat
│   │   ├── local.properties
│   │   ├── RELEASE_SIGNING.md
│   │   ├── settings.gradle
│   │   └── variables.gradle
│   ├── ATTRIBUTIONS.md
│   ├── capacitor.config.ts
│   ├── dist/
│   ├── guidelines/
│   │   └── Guidelines.md
│   ├── index.html
│   ├── node_modules/
│   ├── package-lock.json
│   ├── package.json
│   ├── postcss.config.mjs
│   ├── README.md
│   └── src/
│       ├── app/
│       ├── imports/
│       ├── main.tsx
│       └── styles/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── models.py
│   ├── workflow_models.py
│   ├── agents/
│   │   ├── __pycache__/
│   │   ├── nodes.py
│   │   └── state.py
│   ├── connectors/
│   │   ├── __init__.py
│   │   ├── __pycache__/
│   │   ├── auth.py
│   │   ├── base.py
│   │   ├── examples/
│   │   ├── finance_connector.py
│   │   └── registry.py
│   ├── services/
│   │   ├── agent_service.py
│   │   ├── android_call_service.py
│   │   ├── android_companion_service.py
│   │   ├── automation_service.py
│   │   ├── background_check_service.py
│   │   ├── browser_agent_service.py
│   │   ├── browser_automation_service.py
│   │   ├── browser_debug_logger.py
│   │   ├── browser_service.py
│   │   ├── browser_voice_call.py
│   │   ├── chat_service.py
│   │   ├── codebase_service.py
│   │   ├── code_execution_service.py
│   │   ├── code_review_service.py
│   │   ├── context_awareness_service.py
│   │   ├── desktop_companion_service.py
│   │   ├── document_ingestion_service.py
│   │   ├── email_draft_manager.py
│   │   ├── emotional_intelligence_service.py
│   │   ├── fact_checker.py
│   │   ├── finance_service.py
│   │   ├── goal_service.py
│   │   ├── graph_service.py
│   │   ├── groq_service.py
│   │   ├── groq_stt_service.py
│   │   ├── introspection_service.py
│   │   ├── long_term_memory.py
│   │   ├── memory_service.py
│   │   ├── morning_report_service.py
│   │   ├── nim_service.py
│   │   └── ... (other services)
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── __pycache__/
│   │   ├── base.py
│   │   ├── browser_tools.py
│   │   ├── browser_tools_fixed.py
│   │   ├── core_tools.py
│   │   ├── email_tools.py
│   │   ├── finance_tools.py
│   │   ├── google_tools.py
│   │   └── utility_tools.py
│   └── utils/
│       ├── __init__.py
│       ├── __pycache__/
│       ├── retry.py
│       └── time_info.py
├── archive/
│   └── legacy/
│       └── android-jarvis-client/
├── config.py
├── database/
│   ├── android_companion/
│   │   └── sessions.json
│   ├── background_check_state.json
│   ├── browser_debug.jsonl
│   └── browser_runs/
│       ├── barun_045c491cf894/
│       ├── barun_0883173bad74/
│       ├── barun_0f4d4e457f0a/
│       ├── barun_147133f02866/
│       ├── barun_25a030ad683c/
│       ├── barun_36d8d779faa1/
│       ├── barun_3736eb359ede/
│       ├── barun_3930a4e5253a/
│       ├── barun_4192c4afa826/
│       ├── barun_51a0282d8ab6/
│       ├── barun_5ab342de89b0/
│       ├── barun_5ce4c17237d6/
│       ├── barun_6ba1fbd8ed6c/
│       ├── barun_6c139897bdc0/
│       ├── barun_6e80e599191e/
│       ├── barun_72b9f531411b/
│       ├── barun_759a29c994aa/
│       ├── barun_84118f429392/
│       ├── barun_a02f33e4c304/
│       ├── barun_a40ac33390a1/
│       ├── barun_acccf2ee5b4b/
│       └── ... (more browser runs)
├── PROJECT_STRUCTURE.md
└── FOLDER_STRUCTURE.md
```
