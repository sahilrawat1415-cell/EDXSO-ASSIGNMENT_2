"""SQLite schema migrations for Harvey Local."""

MIGRATIONS: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS company (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL DEFAULT '',
        website TEXT NOT NULL DEFAULT '',
        about_text TEXT NOT NULL DEFAULT '',
        raw_pages_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS business_profile (
        id TEXT PRIMARY KEY,
        company_id TEXT NOT NULL UNIQUE REFERENCES company(id) ON DELETE CASCADE,
        summary TEXT NOT NULL DEFAULT '',
        value_props_json TEXT NOT NULL DEFAULT '[]',
        target_industries_json TEXT NOT NULL DEFAULT '[]',
        differentiators_json TEXT NOT NULL DEFAULT '[]',
        method TEXT NOT NULL DEFAULT 'llm',
        model TEXT NOT NULL DEFAULT '',
        log_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS product (
        id TEXT PRIMARY KEY,
        company_id TEXT NOT NULL REFERENCES company(id) ON DELETE CASCADE,
        name TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        price_band TEXT NOT NULL DEFAULT '',
        features_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS icp (
        id TEXT PRIMARY KEY,
        product_id TEXT NOT NULL UNIQUE REFERENCES product(id) ON DELETE CASCADE,
        industries_json TEXT NOT NULL DEFAULT '[]',
        company_size TEXT NOT NULL DEFAULT '',
        roles_json TEXT NOT NULL DEFAULT '[]',
        pains_json TEXT NOT NULL DEFAULT '[]',
        signals_json TEXT NOT NULL DEFAULT '[]',
        disqualifiers_json TEXT NOT NULL DEFAULT '[]',
        embedding BLOB,
        method TEXT NOT NULL DEFAULT 'llm',
        model TEXT NOT NULL DEFAULT '',
        log_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS prospect (
        id TEXT PRIMARY KEY,
        company_name TEXT NOT NULL DEFAULT '',
        domain TEXT NOT NULL UNIQUE,
        website TEXT NOT NULL DEFAULT '',
        industry TEXT NOT NULL DEFAULT '',
        size TEXT NOT NULL DEFAULT '',
        location TEXT NOT NULL DEFAULT '',
        contact_name TEXT NOT NULL DEFAULT '',
        role TEXT NOT NULL DEFAULT '',
        email TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT 'seed',
        raw_html TEXT NOT NULL DEFAULT '',
        raw_text TEXT NOT NULL DEFAULT '',
        tech_stack_json TEXT NOT NULL DEFAULT '[]',
        embedding BLOB,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS prospect_research (
        id TEXT PRIMARY KEY,
        prospect_id TEXT NOT NULL REFERENCES prospect(id) ON DELETE CASCADE,
        product_id TEXT NOT NULL REFERENCES product(id) ON DELETE CASCADE,
        summary TEXT NOT NULL DEFAULT '',
        tech_hints_json TEXT NOT NULL DEFAULT '[]',
        news_json TEXT NOT NULL DEFAULT '[]',
        pain_clues_json TEXT NOT NULL DEFAULT '[]',
        method TEXT NOT NULL DEFAULT 'llm',
        model TEXT NOT NULL DEFAULT '',
        log_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        UNIQUE(prospect_id, product_id)
    );

    CREATE TABLE IF NOT EXISTS signal (
        id TEXT PRIMARY KEY,
        prospect_id TEXT NOT NULL REFERENCES prospect(id) ON DELETE CASCADE,
        product_id TEXT NOT NULL REFERENCES product(id) ON DELETE CASCADE,
        signal_name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'absent',
        evidence TEXT NOT NULL DEFAULT '',
        confidence REAL NOT NULL DEFAULT 0.0,
        method TEXT NOT NULL DEFAULT 'llm',
        model TEXT NOT NULL DEFAULT '',
        log_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS score (
        id TEXT PRIMARY KEY,
        prospect_id TEXT NOT NULL REFERENCES prospect(id) ON DELETE CASCADE,
        product_id TEXT NOT NULL REFERENCES product(id) ON DELETE CASCADE,
        fit_score REAL NOT NULL DEFAULT 0.0,
        intent_score REAL NOT NULL DEFAULT 0.0,
        formula_score REAL NOT NULL DEFAULT 0.0,
        llm_adjustment REAL NOT NULL DEFAULT 0.0,
        total_score REAL NOT NULL DEFAULT 0.0,
        tier TEXT NOT NULL DEFAULT 'C',
        rationale TEXT NOT NULL DEFAULT '',
        method TEXT NOT NULL DEFAULT 'llm',
        model TEXT NOT NULL DEFAULT '',
        log_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        UNIQUE(prospect_id, product_id)
    );

    CREATE TABLE IF NOT EXISTS email_draft (
        id TEXT PRIMARY KEY,
        prospect_id TEXT NOT NULL REFERENCES prospect(id) ON DELETE CASCADE,
        product_id TEXT NOT NULL REFERENCES product(id) ON DELETE CASCADE,
        problem_statement TEXT NOT NULL DEFAULT '',
        subject TEXT NOT NULL DEFAULT '',
        body TEXT NOT NULL DEFAULT '',
        personalisation_points_json TEXT NOT NULL DEFAULT '[]',
        status TEXT NOT NULL DEFAULT 'draft',
        method TEXT NOT NULL DEFAULT 'llm',
        model TEXT NOT NULL DEFAULT '',
        log_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(prospect_id, product_id)
    );

    CREATE TABLE IF NOT EXISTS reply (
        id TEXT PRIMARY KEY,
        prospect_id TEXT DEFAULT '',
        prospect_name TEXT NOT NULL DEFAULT '',
        company_name TEXT NOT NULL DEFAULT '',
        sender_email TEXT NOT NULL DEFAULT '',
        text TEXT NOT NULL DEFAULT '',
        label TEXT NOT NULL DEFAULT '',
        sentiment TEXT NOT NULL DEFAULT 'neutral',
        next_action TEXT NOT NULL DEFAULT '',
        confidence REAL NOT NULL DEFAULT 0.0,
        rationale TEXT NOT NULL DEFAULT '',
        method TEXT NOT NULL DEFAULT 'llm',
        model TEXT NOT NULL DEFAULT '',
        log_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS task_queue (
        id TEXT PRIMARY KEY,
        task_type TEXT NOT NULL,
        payload_json TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'queued',
        attempts INTEGER NOT NULL DEFAULT 0,
        max_attempts INTEGER NOT NULL DEFAULT 3,
        error TEXT NOT NULL DEFAULT '',
        result_json TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS inference_log (
        id TEXT PRIMARY KEY,
        ts TEXT NOT NULL,
        task TEXT NOT NULL,
        model TEXT NOT NULL DEFAULT '',
        host TEXT NOT NULL DEFAULT '',
        transport TEXT NOT NULL DEFAULT 'ollama-http-localhost',
        prompt_tokens INTEGER NOT NULL DEFAULT 0,
        output_tokens INTEGER NOT NULL DEFAULT 0,
        latency_ms INTEGER NOT NULL DEFAULT 0,
        ok INTEGER NOT NULL DEFAULT 1,
        error TEXT NOT NULL DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_signal_pair ON signal(prospect_id, product_id);
    CREATE INDEX IF NOT EXISTS idx_score_total ON score(total_score DESC);
    CREATE INDEX IF NOT EXISTS idx_task_status ON task_queue(status, created_at);
    CREATE INDEX IF NOT EXISTS idx_log_ts ON inference_log(ts DESC);
    """
]
