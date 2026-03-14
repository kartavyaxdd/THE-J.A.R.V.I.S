# J.A.R.V.I.S Project Structure

## Architecture Overview

```mermaid
graph TD
    Root[Root Directory] --> app[app/ - Core Application]
    Root --> ai-dev-team[ai-dev-team/ - AI Dev Team]
    Root --> android[android/ - Mobile App]
    Root --> database[database/ - Data Storage]
    Root --> config.py[config.py]
    Root --> .env[.env]

    app --> app-main[main.py]
    app --> app-models[models.py, workflow_models.py]
    app --> agents[agents/]
    app --> connectors[connectors/]
    app --> services[services/ - 64 services]
    app --> tools[tools/]
    app --> utils[utils/]

    agents --> agents-nodes[nodes.py]
    agents --> agents-state[state.py]

    connectors --> auth[auth.py]
    connectors --> base[base.py]
    connectors --> finance[finance_connector.py]
    connectors --> registry[registry.py]

    services --> browser[Browser Automation]
    services --> code[Code Services]
    services --> memory[Memory Services]
    services --> emotional[Emotional Intelligence]
    services --> finance[Finance Service]
    services --> goal[Goal Service]
    services --> other[Other Services...]

    tools --> browser-tools[browser_tools.py]
    tools --> email-tools[email_tools.py]
    tools --> finance-tools[finance_tools.py]
    tools --> google-tools[google_tools.py]
    tools --> utility-tools[utility_tools.py]

    ai-dev-team --> config[config/]
    ai-dev-team --> scripts[scripts/]
    ai-dev-team --> agents[agents/]

    android --> src[src/]
    android --> node_modules[node_modules/]
    android --> build[build/]
    android --> app[app/]
    android --> capacitor.config.ts[capacitor.config.ts]
    android --> package.json[package.json]

    database --> sessions[sessions.json]
    database --> browser-runs[browser_runs/]
    database --> background-check[background_check_state.json]
```

## Service Categories

```mermaid
graph LR
    Browser[Browser Services] --> browser-agent[Browser Agent]
    Browser --> browser-auto[Browser Automation]
    Browser --> browser-debug[Browser Debug Logger]
    Browser --> browser-voice[Browser Voice Call]

    Code[Code Services] --> codebase[Codebase Service]
    Code --> code-exec[Code Execution]
    Code --> code-review[Code Review]

    Memory[Memory Services] --> long-term[Long Term Memory]
    Memory --> memory[Memory Service]
    Memory --> introspection[Introspection]

    AI[AI Services] --> groq[Groq Service]
    AI --> groq-stt[Groq STT]
    AI --> nim[Nim Service]

    Business[Business Services] --> finance[Finance]
    Business --> goal[Goal]
    Business --> email[Email Draft]
    Business --> morning[Morning Report]

    Other[Other Services] --> context[Context Awareness]
    Other --> automation[Automation]
    Other --> background[Background Check]
    Other --> android-comp[Android Companion]
    Other --> desktop-comp[Desktop Companion]
    Other --> doc-ingestion[Doc Ingestion]
```

## Data Flow

```mermaid
graph TB
    User[User Input] --> app-main[app/main.py]
    app-main --> agents[Agent System]
    agents --> connectors[Connectors]
    connectors --> auth[Auth]
    connectors --> finance[Finance API]
    connectors --> google[Google API]

    agents --> services[Services]
    services --> tools[Tools]
    tools --> browser[Browser]
    tools --> email[Email]
    tools --> google[Google]

    services --> memory[Memory System]
    services --> database[Database]

    memory --> long-term[Long Term]
    memory --> short-term[Short Term]

    database --> sessions[Sessions]
    database --> browser-runs[Browser Runs]
```
